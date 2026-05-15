import json
from typing import Dict, List

from .models import PlannedRound, SchedulePlan
from .validator import validate_plan


def build_insert_sql(plan: SchedulePlan) -> str:
    statements: List[str] = []
    for round_ in plan.rounds:
        statements.append(_round_insert(round_))
        for point in round_.points:
            statements.append(_point_insert(round_, point))
    return "\n\n".join(statements)


def build_json(plan: SchedulePlan) -> str:
    return json.dumps(plan_to_dict(plan), ensure_ascii=False, indent=2, default=str)


def build_visual(plan: SchedulePlan) -> str:
    if not plan.rounds:
        return "No se han generado rondas."

    lines = ["Línea temporal por operario", "============================"]
    for round_ in sorted(plan.rounds, key=lambda item: (item.operator_name, item.start)):
        lines.append(
            f"{round_.operator_name} ({round_.operator_id}) | "
            f"{round_.start.strftime('%Y-%m-%d %H:%M')} - {round_.end.strftime('%H:%M')} | "
            f"{round_.client_name} ({round_.client_id}) | "
            f"{len(round_.points)} punto(s) | puntuación {round_.score:.1f}"
        )
    return "\n".join(lines)


def _round_insert(round_: PlannedRound) -> str:
    return (
        "INSERT INTO rondas_calendario\n"
        "(\n"
        "  CONTROL_ID,\n"
        "  TIPO_CONTROL,\n"
        "  CLIENTE,\n"
        "  OPERARIO,\n"
        "  INICIO,\n"
        "  FIN\n"
        ")\n"
        "VALUES\n"
        "(\n"
        f"  {round_.control_id},\n"
        "  'R',\n"
        f"  {round_.client_id},\n"
        f"  {round_.operator_id},\n"
        f"  '{_format_dt(round_.start)}',\n"
        f"  '{_format_dt(round_.end)}'\n"
        ");"
    )


def _point_insert(round_: PlannedRound, point) -> str:
    return (
        "INSERT INTO puntos_x_ronda_dia\n"
        "(\n"
        "  RONDA_ID,\n"
        "  CODIGO,\n"
        "  FAMILIA,\n"
        "  FECHA_INICIO,\n"
        "  CANT_VECES,\n"
        "  ORDEN\n"
        ")\n"
        "VALUES\n"
        "(\n"
        f"  {round_.control_id},\n"
        f"  {point.code},\n"
        f"  {point.family},\n"
        f"  '{_format_dt(round_.start)}',\n"
        f"  {point.expected_reads},\n"
        f"  {point.order}\n"
        ");"
    )


def plan_to_dict(plan: SchedulePlan) -> Dict:
    return {
        "entrada": {
            "inicio": _format_dt(plan.start),
            "fin": _format_dt(plan.end),
            "zona_id": plan.zone_id,
        },
        "rondas": [
            {
                "control_id": round_.control_id,
                "cliente": {"id": round_.client_id, "nombre": round_.client_name},
                "operario": {"id": round_.operator_id, "nombre": round_.operator_name},
                "inicio": _format_dt(round_.start),
                "fin": _format_dt(round_.end),
                "puntuacion": round(round_.score, 2),
                "puntos": [
                    {
                        "codigo": point.code,
                        "familia": point.family,
                        "nombre": point.name,
                        "relevancia": point.relevance,
                        "lecturas_esperadas": point.expected_reads,
                        "orden": point.order,
                        "motivo": point.reason,
                    }
                    for point in round_.points
                ],
                "motivos": round_.reasons,
            }
            for round_ in plan.rounds
        ],
        "avisos": [{"codigo": warning.code, "mensaje": warning.message} for warning in plan.warnings],
        "validacion": [{"codigo": issue.code, "mensaje": issue.message} for issue in validate_plan(plan)],
    }


def _format_dt(value) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")
