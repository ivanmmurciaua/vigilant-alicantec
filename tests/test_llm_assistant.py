import json
import subprocess
import unittest

from vigilant_planner.llm_assistant import analyze_plan_with_llm, compact_plan_for_llm, sanitize_analysis


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class LlmAssistantTests(unittest.TestCase):
    def test_without_api_key_returns_spanish_configuration_message(self):
        result = analyze_plan_with_llm({"plan": {"rondas": []}}, api_key="", provider="openai")

        self.assertEqual(result["estado"], "sin_configurar")
        self.assertIn("Configura", result["mensaje"])
        self.assertEqual(result["analisis"]["mejoras"], [])

    def test_compacts_plan_without_sql_for_model_context(self):
        compact = compact_plan_for_llm(
            {
                "resumen": {"rondas": 1},
                "sql": "INSERT INTO rondas_calendario ...",
                "plan": {
                    "entrada": {"zona_id": 2},
                    "rondas": [
                        {
                            "control_id": 10,
                            "cliente": {"id": 1, "nombre": "Cliente"},
                            "operario": {"id": 2, "nombre": "Operario"},
                            "puntos": [{"codigo": 100, "familia": 10, "relevancia": 3, "lecturas_esperadas": 2, "orden": 1}],
                            "motivos": ["Motivo"],
                        }
                    ],
                },
            }
        )

        self.assertNotIn("sql", compact)
        self.assertEqual(compact["rondas"][0]["puntos_criticos"], 1)

    def test_parses_chat_completion_json_response(self):
        def opener(req, timeout):
            body = json.loads(req.data.decode("utf-8"))
            self.assertEqual(body["response_format"], {"type": "json_object"})
            self.assertIn("Authorization", req.headers)
            return FakeResponse(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "resumen_ejecutivo": "Plan sólido.",
                                        "veredicto": "Apto para demo.",
                                        "fortalezas": ["Sin solapes."],
                                        "riesgos": [{"titulo": "Cobertura", "detalle": "Revisar huecos.", "severidad": "media"}],
                                        "mejoras": [
                                            {
                                                "titulo": "Revisar cliente crítico",
                                                "impacto": "alto",
                                                "accion_sugerida": "Simular una segunda ronda.",
                                                "requiere_revalidacion": True,
                                            }
                                        ],
                                        "preguntas_operativas": ["¿Hay SLA por cliente?"],
                                    }
                                )
                            }
                        }
                    ]
                }
            )

        result = analyze_plan_with_llm({"plan": {"rondas": []}}, api_key="test", opener=opener)

        self.assertEqual(result["estado"], "ok")
        self.assertEqual(result["proveedor"], "openai")
        self.assertEqual(result["analisis"]["mejoras"][0]["impacto"], "alto")

    def test_can_use_codex_provider_without_api_key(self):
        def runner(command, input, text, capture_output, timeout, env):
            output_path = command[command.index("--output-last-message") + 1]
            self.assertIn("codex", command[0])
            self.assertGreaterEqual(timeout, 180)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertIn("Planificación validada", input)
            with open(output_path, "w", encoding="utf-8") as file:
                json.dump(
                    {
                        "resumen_ejecutivo": "Plan correcto.",
                        "veredicto": "Apto.",
                        "fortalezas": ["Usa histórico."],
                        "riesgos": [],
                        "mejoras": [],
                        "preguntas_operativas": [],
                    },
                    file,
                )
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        result = analyze_plan_with_llm(
            {"plan": {"rondas": []}},
            api_key="",
            provider="codex",
            codex_path="/usr/local/bin/codex",
            codex_runner=runner,
        )

        self.assertEqual(result["estado"], "ok")
        self.assertEqual(result["proveedor"], "codex")
        self.assertEqual(result["analisis"]["veredicto"], "Apto.")

    def test_anthropic_provider_calls_messages_endpoint(self):
        def opener(req, timeout):
            body = json.loads(req.data.decode("utf-8"))
            self.assertEqual(req.full_url, "https://api.anthropic.com/v1/messages")
            self.assertIn("X-api-key", req.headers)
            self.assertIn("Anthropic-version", req.headers)
            self.assertIn("system", body)
            self.assertNotIn("response_format", body)
            messages = body["messages"]
            self.assertEqual(messages[0]["role"], "user")
            return FakeResponse(
                {
                    "content": [
                        {
                            "text": json.dumps(
                                {
                                    "resumen_ejecutivo": "Plan evaluado por Claude.",
                                    "veredicto": "Apto.",
                                    "fortalezas": ["Cobertura completa."],
                                    "riesgos": [],
                                    "mejoras": [],
                                    "preguntas_operativas": [],
                                }
                            )
                        }
                    ]
                }
            )

        result = analyze_plan_with_llm(
            {"plan": {"rondas": []}},
            api_key="sk-ant-test",
            provider="anthropic",
            opener=opener,
        )

        self.assertEqual(result["estado"], "ok")
        self.assertEqual(result["proveedor"], "anthropic")
        self.assertIn("claude", result["modelo"])
        self.assertEqual(result["analisis"]["resumen_ejecutivo"], "Plan evaluado por Claude.")

    def test_auto_provider_prefers_anthropic_key(self):
        called_urls = []

        def opener(req, timeout):
            called_urls.append(req.full_url)
            return FakeResponse(
                {
                    "content": [
                        {
                            "text": json.dumps(
                                {
                                    "resumen_ejecutivo": "Auto Claude.",
                                    "veredicto": "OK.",
                                    "fortalezas": [],
                                    "riesgos": [],
                                    "mejoras": [],
                                    "preguntas_operativas": [],
                                }
                            )
                        }
                    ]
                }
            )

        import os
        original = os.environ.get("ANTHROPIC_API_KEY")
        try:
            os.environ["ANTHROPIC_API_KEY"] = "sk-ant-auto-test"
            result = analyze_plan_with_llm(
                {"plan": {"rondas": []}},
                provider="auto",
                opener=opener,
            )
        finally:
            if original is None:
                os.environ.pop("ANTHROPIC_API_KEY", None)
            else:
                os.environ["ANTHROPIC_API_KEY"] = original

        self.assertEqual(result["estado"], "ok")
        self.assertEqual(result["proveedor"], "anthropic")
        self.assertIn("api.anthropic.com", called_urls[0])

    def test_sanitize_analysis_normalizes_unknown_values(self):
        analysis = sanitize_analysis({"riesgos": [{"titulo": "R", "severidad": "urgente"}], "mejoras": [{"titulo": "M", "impacto": "enorme"}]})

        self.assertEqual(analysis["riesgos"][0]["severidad"], "media")
        self.assertEqual(analysis["mejoras"][0]["impacto"], "medio")


if __name__ == "__main__":
    unittest.main()
