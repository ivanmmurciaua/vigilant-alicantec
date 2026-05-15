from dataclasses import dataclass
from typing import List

from .models import SchedulePlan


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str


def validate_plan(plan: SchedulePlan) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    issues.extend(_validate_round_bounds(plan))
    issues.extend(_validate_control_ids(plan))
    issues.extend(_validate_operator_overlaps(plan))
    issues.extend(_validate_points(plan))
    return issues


def _validate_round_bounds(plan: SchedulePlan) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    for round_ in plan.rounds:
        if round_.start >= round_.end:
            issues.append(ValidationIssue("ventana_ronda_invalida", f"La ronda {round_.control_id} no tiene una duración positiva."))
        if round_.start < plan.start or round_.end > plan.end:
            issues.append(ValidationIssue("fuera_del_intervalo", f"La ronda {round_.control_id} está fuera del intervalo solicitado."))
    return issues


def _validate_control_ids(plan: SchedulePlan) -> List[ValidationIssue]:
    ids = [round_.control_id for round_ in plan.rounds]
    duplicates = sorted({control_id for control_id in ids if ids.count(control_id) > 1})
    return [ValidationIssue("control_id_duplicado", f"El CONTROL_ID {control_id} aparece más de una vez.") for control_id in duplicates]


def _validate_operator_overlaps(plan: SchedulePlan) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    by_operator = {}
    for round_ in plan.rounds:
        by_operator.setdefault(round_.operator_id, []).append(round_)

    for operator_id, rounds in by_operator.items():
        ordered = sorted(rounds, key=lambda item: item.start)
        for previous, current in zip(ordered, ordered[1:]):
            if previous.end > current.start:
                issues.append(
                    ValidationIssue(
                        "solape_operario",
                        f"El operario {operator_id} tiene solapadas las rondas {previous.control_id} y {current.control_id}.",
                    )
                )
    return issues


def _validate_points(plan: SchedulePlan) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    for round_ in plan.rounds:
        if not round_.points:
            issues.append(ValidationIssue("ronda_sin_puntos", f"La ronda {round_.control_id} no tiene puntos de control."))
            continue
        orders = [point.order for point in round_.points]
        if any(order < 0 for order in orders):
            issues.append(ValidationIssue("orden_punto_invalido", f"La ronda {round_.control_id} tiene un orden de punto negativo."))
        positive_orders = [order for order in orders if order > 0]
        if len(positive_orders) != len(set(positive_orders)):
            issues.append(ValidationIssue("orden_punto_duplicado", f"La ronda {round_.control_id} tiene valores de orden duplicados."))
        for point in round_.points:
            if point.expected_reads <= 0:
                issues.append(ValidationIssue("lecturas_esperadas_invalidas", f"El punto {point.code}/{point.family} de la ronda {round_.control_id} no tiene lecturas esperadas."))
    return issues
