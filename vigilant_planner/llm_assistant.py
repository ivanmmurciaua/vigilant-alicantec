import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Dict, Optional
from urllib import request
from urllib.error import HTTPError, URLError


DEFAULT_BASE_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_MODEL = "gpt-5.4-nano"
DEFAULT_PROVIDER = "auto"
DEFAULT_CODEX_TIMEOUT = 180
MAX_ROUNDS_FOR_CONTEXT = 18
MAX_POINTS_PER_ROUND = 12

ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_VERSION = "2023-06-01"
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-4-6"
DEFAULT_ANTHROPIC_TIMEOUT = 120


SYSTEM_PROMPT = """Eres un asistente experto en planificación operativa de rondas de vigilancia.
Analiza planes ya generados por un motor determinista. No inventes datos, no propongas saltarte turnos,
zonas, ausencias ni validaciones. Tu trabajo es detectar riesgos, explicar fortalezas y proponer mejoras
revisables por un coordinador humano. Responde siempre en castellano y únicamente con JSON válido."""


USER_INSTRUCTIONS = {
    "tarea": "Evalúa la planificación de rondas y propón mejoras operativas realistas.",
    "restricciones": [
        "No des por válido ningún cambio que viole disponibilidad, zona, solapes o puntos sin validación posterior.",
        "Si falta información para una mejora, decláralo explícitamente.",
        "Prioriza sugerencias accionables para una demo de hackathon.",
        "No generes SQL alternativo.",
    ],
    "formato_json": {
        "resumen_ejecutivo": "texto breve",
        "veredicto": "texto breve",
        "fortalezas": ["texto"],
        "riesgos": [{"titulo": "texto", "detalle": "texto", "severidad": "baja|media|alta"}],
        "mejoras": [{"titulo": "texto", "impacto": "bajo|medio|alto", "accion_sugerida": "texto", "requiere_revalidacion": True}],
        "preguntas_operativas": ["texto"],
    },
}


def analyze_plan_with_llm(
    plan_payload: Dict,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    timeout: int = 30,
    opener: Optional[Callable] = None,
    provider: Optional[str] = None,
    codex_path: Optional[str] = None,
    codex_runner: Optional[Callable] = None,
) -> Dict:
    if api_key is None:
        api_key = os.environ.get("VIGILANT_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if model is None:
        model = os.environ.get("VIGILANT_LLM_MODEL") or DEFAULT_MODEL
    if base_url is None:
        base_url = os.environ.get("VIGILANT_LLM_BASE_URL") or DEFAULT_BASE_URL
    if provider is None:
        provider = os.environ.get("VIGILANT_LLM_PROVIDER") or DEFAULT_PROVIDER

    provider = provider.lower().strip()
    if provider not in {"auto", "openai", "codex", "anthropic"}:
        return _error_response(model, "VIGILANT_LLM_PROVIDER debe ser 'auto', 'openai', 'anthropic' o 'codex'.")

    if provider == "anthropic":
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY") or api_key
        if not anthropic_key:
            return {
                "estado": "sin_configurar",
                "modelo": DEFAULT_ANTHROPIC_MODEL,
                "mensaje": "Configura ANTHROPIC_API_KEY para activar el análisis con Claude.",
                "analisis": _empty_analysis(),
            }
        anthropic_model = os.environ.get("VIGILANT_ANTHROPIC_MODEL") or DEFAULT_ANTHROPIC_MODEL
        return _analyze_with_anthropic(plan_payload, anthropic_key, anthropic_model, _anthropic_timeout(timeout), opener or request.urlopen)

    if provider == "auto":
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        if anthropic_key:
            anthropic_model = os.environ.get("VIGILANT_ANTHROPIC_MODEL") or DEFAULT_ANTHROPIC_MODEL
            return _analyze_with_anthropic(plan_payload, anthropic_key, anthropic_model, _anthropic_timeout(timeout), opener or request.urlopen)

    if provider == "codex" or (provider == "auto" and not api_key and _find_codex(codex_path)):
        return _analyze_with_codex(
            plan_payload=plan_payload,
            timeout=timeout,
            codex_path=codex_path,
            runner=codex_runner or subprocess.run,
        )

    if provider == "openai" and not api_key:
        return {
            "estado": "sin_configurar",
            "modelo": model,
            "mensaje": "Configura VIGILANT_LLM_API_KEY u OPENAI_API_KEY para activar el análisis IA.",
            "analisis": _empty_analysis(),
        }
    if provider == "auto" and not api_key:
        return {
            "estado": "sin_configurar",
            "modelo": model,
            "mensaje": "Configura ANTHROPIC_API_KEY (Claude), OPENAI_API_KEY o inicia sesión en Codex CLI con 'codex login'.",
            "analisis": _empty_analysis(),
        }

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "instrucciones": USER_INSTRUCTIONS,
                        "planificacion": compact_plan_for_llm(plan_payload),
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }

    try:
        response_payload = _post_json(base_url, api_key, body, timeout, opener or request.urlopen)
        content = _extract_chat_content(response_payload)
        analysis = sanitize_analysis(json.loads(content))
    except json.JSONDecodeError as exc:
        return _error_response(model, f"El modelo no devolvió JSON válido: {exc}")
    except (HTTPError, URLError, TimeoutError, OSError, KeyError, IndexError, TypeError) as exc:
        return _error_response(model, f"No se pudo completar el análisis IA: {exc}")

    return {
        "estado": "ok",
        "modelo": model,
        "proveedor": "openai",
        "mensaje": "Análisis IA generado sobre el plan validado por el motor.",
        "analisis": analysis,
    }


def compact_plan_for_llm(plan_payload: Dict) -> Dict:
    plan = plan_payload.get("plan", {})
    rounds = plan.get("rondas", [])
    return {
        "entrada": plan.get("entrada", {}),
        "resumen": plan_payload.get("resumen", {}),
        "avisos": plan.get("avisos", []),
        "validacion": plan.get("validacion", []),
        "rondas": [_compact_round(round_) for round_ in rounds[:MAX_ROUNDS_FOR_CONTEXT]],
        "rondas_omitidas": max(0, len(rounds) - MAX_ROUNDS_FOR_CONTEXT),
    }


def sanitize_analysis(value: Dict) -> Dict:
    if not isinstance(value, dict):
        return _empty_analysis()
    return {
        "resumen_ejecutivo": _text(value.get("resumen_ejecutivo")),
        "veredicto": _text(value.get("veredicto")),
        "fortalezas": [_text(item) for item in _list(value.get("fortalezas"))],
        "riesgos": [_risk(item) for item in _list(value.get("riesgos"))],
        "mejoras": [_improvement(item) for item in _list(value.get("mejoras"))],
        "preguntas_operativas": [_text(item) for item in _list(value.get("preguntas_operativas"))],
    }


def _analyze_with_anthropic(
    plan_payload: Dict,
    api_key: str,
    model: str,
    timeout: int,
    opener: Callable,
) -> Dict:
    body = {
        "model": model,
        "max_tokens": 8192,
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "instrucciones": USER_INSTRUCTIONS,
                        "planificacion": compact_plan_for_llm(plan_payload),
                    },
                    ensure_ascii=False,
                ),
            }
        ],
    }

    encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = request.Request(
        ANTHROPIC_BASE_URL,
        data=encoded,
        method="POST",
        headers={
            "x-api-key": api_key,
            "anthropic-version": ANTHROPIC_API_VERSION,
            "Content-Type": "application/json",
        },
    )

    try:
        with opener(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        content = payload["content"][0]["text"]
        analysis = sanitize_analysis(_parse_json_content(content))
    except json.JSONDecodeError as exc:
        return _error_response(model, f"Claude no devolvió JSON válido: {exc}")
    except (HTTPError, URLError, TimeoutError, OSError, KeyError, IndexError, TypeError) as exc:
        return _error_response(model, f"No se pudo completar el análisis con Claude: {exc}")

    return {
        "estado": "ok",
        "modelo": model,
        "proveedor": "anthropic",
        "mensaje": "Análisis IA generado por Claude sobre el plan validado por el motor.",
        "analisis": analysis,
    }


def _analyze_with_codex(plan_payload: Dict, timeout: int, codex_path: Optional[str], runner: Callable) -> Dict:
    executable = _find_codex(codex_path)
    if not executable:
        return {
            "estado": "sin_configurar",
            "modelo": "codex",
            "proveedor": "codex",
            "mensaje": "No se ha encontrado Codex CLI. Instálalo o usa VIGILANT_LLM_PROVIDER=openai con API key.",
            "analisis": _empty_analysis(),
        }

    schema_path = _write_temp_json(_analysis_schema())
    output_path = _write_temp_text("")
    command = [
        executable,
        "exec",
        "--skip-git-repo-check",
        "--ephemeral",
        "--ignore-rules",
        "--sandbox",
        "read-only",
        "--output-schema",
        schema_path,
        "--output-last-message",
        output_path,
    ]
    codex_model = os.environ.get("VIGILANT_CODEX_MODEL")
    if codex_model:
        command.extend(["--model", codex_model])
    command.append("-")

    env = os.environ.copy()
    if not _truthy(os.environ.get("VIGILANT_CODEX_ALLOW_API_KEY")):
        env.pop("OPENAI_API_KEY", None)
        env.pop("VIGILANT_LLM_API_KEY", None)

    try:
        completed = runner(
            command,
            input=_codex_prompt(plan_payload),
            text=True,
            capture_output=True,
            timeout=_codex_timeout(timeout),
            env=env,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            return _error_response("codex", f"Codex CLI no pudo generar el análisis: {detail}")
        content = Path(output_path).read_text(encoding="utf-8")
        analysis = sanitize_analysis(_parse_json_content(content))
    except json.JSONDecodeError as exc:
        return _error_response("codex", f"Codex CLI no devolvió JSON válido: {exc}")
    except subprocess.TimeoutExpired as exc:
        return _error_response("codex", f"Codex CLI ha superado el tiempo máximo de espera ({exc.timeout}s). Puedes subirlo con VIGILANT_CODEX_TIMEOUT.")
    except OSError as exc:
        return _error_response("codex", f"No se pudo ejecutar Codex CLI: {exc}")
    finally:
        _safe_unlink(schema_path)
        _safe_unlink(output_path)

    return {
        "estado": "ok",
        "modelo": codex_model or "codex-cli",
        "proveedor": "codex",
        "mensaje": "Análisis IA generado con Codex CLI autenticado localmente.",
        "analisis": analysis,
    }


def _compact_round(round_: Dict) -> Dict:
    points = round_.get("puntos", [])
    return {
        "control_id": round_.get("control_id"),
        "cliente": round_.get("cliente", {}),
        "operario": round_.get("operario", {}),
        "inicio": round_.get("inicio"),
        "fin": round_.get("fin"),
        "puntuacion": round_.get("puntuacion"),
        "numero_puntos": len(points),
        "puntos_criticos": sum(1 for point in points if point.get("relevancia", 0) >= 3),
        "puntos": [
            {
                "codigo": point.get("codigo"),
                "familia": point.get("familia"),
                "relevancia": point.get("relevancia"),
                "lecturas_esperadas": point.get("lecturas_esperadas"),
                "orden": point.get("orden"),
            }
            for point in points[:MAX_POINTS_PER_ROUND]
        ],
        "puntos_omitidos": max(0, len(points) - MAX_POINTS_PER_ROUND),
        "motivos": round_.get("motivos", []),
    }


def _codex_prompt(plan_payload: Dict) -> str:
    return "\n\n".join(
        [
            SYSTEM_PROMPT,
            "Instrucciones y formato esperado:",
            json.dumps(USER_INSTRUCTIONS, ensure_ascii=False, indent=2),
            "Planificación validada por el motor:",
            json.dumps(compact_plan_for_llm(plan_payload), ensure_ascii=False, indent=2),
            "Devuelve únicamente un objeto JSON válido compatible con el esquema indicado. No uses Markdown.",
        ]
    )


def _analysis_schema() -> Dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "resumen_ejecutivo": {"type": "string"},
            "veredicto": {"type": "string"},
            "fortalezas": {"type": "array", "items": {"type": "string"}},
            "riesgos": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "titulo": {"type": "string"},
                        "detalle": {"type": "string"},
                        "severidad": {"type": "string", "enum": ["baja", "media", "alta"]},
                    },
                    "required": ["titulo", "detalle", "severidad"],
                },
            },
            "mejoras": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "titulo": {"type": "string"},
                        "impacto": {"type": "string", "enum": ["bajo", "medio", "alto"]},
                        "accion_sugerida": {"type": "string"},
                        "requiere_revalidacion": {"type": "boolean"},
                    },
                    "required": ["titulo", "impacto", "accion_sugerida", "requiere_revalidacion"],
                },
            },
            "preguntas_operativas": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["resumen_ejecutivo", "veredicto", "fortalezas", "riesgos", "mejoras", "preguntas_operativas"],
    }


def _find_codex(codex_path: Optional[str]) -> Optional[str]:
    if codex_path is not None:
        return codex_path if codex_path else None
    configured = os.environ.get("VIGILANT_CODEX_BIN")
    if configured:
        return configured
    return shutil.which("codex")


def _write_temp_json(payload: Dict) -> str:
    return _write_temp_text(json.dumps(payload, ensure_ascii=False))


def _write_temp_text(content: str) -> str:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, suffix=".json") as file:
        file.write(content)
        return file.name


def _parse_json_content(content: str) -> Dict:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return json.loads(text)


def _safe_unlink(path: str) -> None:
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def _truthy(value: Optional[str]) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "si", "sí"}


def _anthropic_timeout(requested_timeout: int) -> int:
    configured = os.environ.get("VIGILANT_ANTHROPIC_TIMEOUT")
    if configured:
        try:
            return max(1, int(configured))
        except ValueError:
            return DEFAULT_ANTHROPIC_TIMEOUT
    return max(requested_timeout, DEFAULT_ANTHROPIC_TIMEOUT)


def _codex_timeout(requested_timeout: int) -> int:
    configured = os.environ.get("VIGILANT_CODEX_TIMEOUT")
    if configured:
        try:
            return max(1, int(configured))
        except ValueError:
            return DEFAULT_CODEX_TIMEOUT
    return max(requested_timeout, DEFAULT_CODEX_TIMEOUT)


def _post_json(base_url: str, api_key: str, body: Dict, timeout: int, opener: Callable) -> Dict:
    encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = request.Request(
        base_url,
        data=encoded,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    with opener(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _extract_chat_content(payload: Dict) -> str:
    return payload["choices"][0]["message"]["content"]


def _empty_analysis() -> Dict:
    return {
        "resumen_ejecutivo": "",
        "veredicto": "",
        "fortalezas": [],
        "riesgos": [],
        "mejoras": [],
        "preguntas_operativas": [],
    }


def _error_response(model: str, message: str) -> Dict:
    return {
        "estado": "error",
        "modelo": model,
        "mensaje": message,
        "analisis": _empty_analysis(),
    }


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _text(value) -> str:
    return str(value or "").strip()


def _risk(value) -> Dict:
    if not isinstance(value, dict):
        return {"titulo": _text(value), "detalle": "", "severidad": "media"}
    severity = _text(value.get("severidad")).lower()
    if severity not in {"baja", "media", "alta"}:
        severity = "media"
    return {
        "titulo": _text(value.get("titulo")),
        "detalle": _text(value.get("detalle")),
        "severidad": severity,
    }


def _improvement(value) -> Dict:
    if not isinstance(value, dict):
        return {"titulo": _text(value), "impacto": "medio", "accion_sugerida": "", "requiere_revalidacion": True}
    impact = _text(value.get("impacto")).lower()
    if impact not in {"bajo", "medio", "alto"}:
        impact = "medio"
    return {
        "titulo": _text(value.get("titulo")),
        "impacto": impact,
        "accion_sugerida": _text(value.get("accion_sugerida")),
        "requiere_revalidacion": bool(value.get("requiere_revalidacion", True)),
    }
