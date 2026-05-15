from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .availability import build_availability
from .history import build_client_histories, select_points_for_duration
from .models import (
    CalendarEvent,
    CalendarType,
    Client,
    ExistingRound,
    Operator,
    OperatorZone,
    PlanWarning,
    PlannedPoint,
    PlannedRound,
    Point,
    ReadEvent,
    SchedulePlan,
    Shift,
    TimeWindow,
)


@dataclass(frozen=True)
class PlannerInput:
    start: datetime
    end: datetime
    zone_id: int


class PatrolPlanner:
    def __init__(
        self,
        clients: Sequence[Client],
        operators: Sequence[Operator],
        operator_zones: Sequence[OperatorZone],
        shifts: Sequence[Shift],
        points: Sequence[Point],
        reads: Sequence[ReadEvent],
        calendar_types: Sequence[CalendarType] = (),
        calendar_events: Sequence[CalendarEvent] = (),
        existing_rounds: Sequence[ExistingRound] = (),
        default_duration_minutes: int = 45,
        minutes_per_point: int = 12,
    ):
        self.clients = list(clients)
        self.operators = list(operators)
        self.operator_zones = list(operator_zones)
        self.shifts = list(shifts)
        self.points = list(points)
        self.reads = list(reads)
        self.calendar_types = list(calendar_types)
        self.calendar_events = list(calendar_events)
        self.existing_rounds = list(existing_rounds)
        self.default_duration_minutes = default_duration_minutes
        self.minutes_per_point = minutes_per_point

    def plan(self, request: PlannerInput) -> SchedulePlan:
        if request.start >= request.end:
            raise ValueError("La fecha/hora de inicio debe ser anterior a la fecha/hora de fin.")

        plan = SchedulePlan(start=request.start, end=request.end, zone_id=request.zone_id)
        candidate_clients = [client for client in self.clients if client.active and client.zone == request.zone_id]
        candidate_operator_ids = self._candidate_operator_ids(request.zone_id)
        candidate_operators = [operator for operator in self.operators if operator.active and operator.id in candidate_operator_ids]

        if not candidate_clients:
            plan.warnings.append(PlanWarning(code="sin_clientes", message=f"No se han encontrado clientes activos para la zona {request.zone_id}."))
            return plan
        if not candidate_operators:
            plan.warnings.append(PlanWarning(code="sin_operarios", message=f"No se han encontrado operarios activos para la zona {request.zone_id}."))
            return plan

        operator_by_id = {operator.id: operator for operator in candidate_operators}
        windows, availability_warnings = build_availability(
            operator_ids=set(operator_by_id),
            shifts=self.shifts,
            calendar_types=self.calendar_types,
            calendar_events=self.calendar_events,
            existing_rounds=self.existing_rounds,
            start=request.start,
            end=request.end,
        )
        plan.warnings.extend(availability_warnings)

        if not windows:
            plan.warnings.append(PlanWarning(code="sin_disponibilidad", message="Ningún operario tiene una ventana laboral disponible en el intervalo solicitado."))
            return plan

        histories = build_client_histories(
            client_ids=[client.id for client in candidate_clients],
            points=self.points,
            reads=self.reads,
            default_duration_minutes=self.default_duration_minutes,
            minutes_per_point=self.minutes_per_point,
        )

        next_control_id = self._next_control_id()
        client_order = sorted(
            candidate_clients,
            key=lambda client: (-sum(point.relevance for point in histories[client.id].point_templates[:5]), client.id),
        )
        mutable_windows = list(windows)

        for client in client_order:
            scheduled, mutable_windows = self._schedule_client(
                client=client,
                operators=operator_by_id,
                histories=histories,
                windows=mutable_windows,
                control_id=next_control_id,
            )
            if scheduled is None:
                plan.warnings.append(PlanWarning(code="cliente_sin_planificar", message=f"No se ha podido planificar el cliente {client.id} dentro de las ventanas disponibles."))
                continue
            next_control_id += 1
            plan.rounds.append(scheduled)

        plan.rounds.sort(key=lambda round_: (round_.start, round_.operator_id, round_.client_id))
        return plan

    def _candidate_operator_ids(self, zone_id: int) -> Set[int]:
        active_operator_ids = {operator.id for operator in self.operators if operator.active}
        return {
            relation.operator_id
            for relation in self.operator_zones
            if relation.zone_id == zone_id and relation.operator_id in active_operator_ids
        }

    def _schedule_client(
        self,
        client: Client,
        operators: Dict[int, Operator],
        histories,
        windows: Sequence[TimeWindow],
        control_id: int,
    ) -> Tuple[Optional[PlannedRound], List[TimeWindow]]:
        history = histories[client.id]
        candidates = []
        for window in windows:
            if window.operator_id not in operators:
                continue
            point_fit_duration = min(window.minutes, len(history.point_templates) * self.minutes_per_point)
            duration = min(max(history.estimated_duration_minutes, point_fit_duration), window.minutes)
            if duration < self.minutes_per_point:
                continue
            selected_templates = select_points_for_duration(history.point_templates, duration, self.minutes_per_point)
            if not selected_templates:
                continue
            score = self._score(window, history, selected_templates)
            candidates.append((score, window.start, window.operator_id, duration, selected_templates, window))

        if not candidates:
            return None, list(windows)

        score, start, operator_id, duration, templates, selected_window = sorted(
            candidates,
            key=lambda item: (-item[0], item[1], item[2]),
        )[0]
        end = start + timedelta(minutes=duration)
        operator = operators[operator_id]
        planned_points = [
            PlannedPoint(
                code=template.code,
                family=template.family,
                name=template.name,
                relevance=template.relevance,
                expected_reads=self._expected_reads(template.relevance, template.frequency),
                order=index,
                reason=self._point_reason(template.relevance, template.frequency, history.has_history),
            )
            for index, template in enumerate(templates, start=1)
        ]
        reasons = [
            f"El cliente pertenece a la zona solicitada {client.zone}.",
            f"El operario está activo, vinculado a la zona y disponible de {start.isoformat(sep=' ')} a {end.isoformat(sep=' ')}.",
            f"La puntuación {score:.2f} combina relevancia de puntos, afinidad histórica del operario y encaje en el turno.",
        ]
        if history.has_history:
            reasons.append("Se han usado lecturas históricas para seleccionar puntos y estimar la duración de la ronda.")
        else:
            reasons.append("No había histórico del cliente; se han seleccionado puntos activos por relevancia como alternativa.")

        round_ = PlannedRound(
            control_id=control_id,
            client_id=client.id,
            client_name=client.name,
            operator_id=operator.id,
            operator_name=operator.name,
            start=start,
            end=end,
            score=score,
            points=planned_points,
            reasons=reasons,
        )
        return round_, _consume_window(windows, selected_window, end)

    def _score(self, window, history, templates) -> float:
        relevance_score = sum(template.relevance + 1 for template in templates) * 10
        affinity_score = min(history.operator_affinity(window.operator_id), 20) * 2
        utilization = len(templates) * self.minutes_per_point / max(1, window.minutes)
        fit_score = max(0.0, 10 - abs(0.7 - utilization) * 10)
        history_bonus = 5 if history.has_history else 0
        return relevance_score + affinity_score + fit_score + history_bonus

    def _expected_reads(self, relevance: int, frequency: int) -> int:
        if relevance >= 3:
            return 2 if frequency <= 1 else 3
        if relevance == 2 and frequency >= 3:
            return 2
        return 1

    def _point_reason(self, relevance: int, frequency: int, has_history: bool) -> str:
        if relevance >= 3:
            return "Punto de relevancia crítica priorizado."
        if has_history and frequency > 0:
            return f"Leído históricamente {frequency} vez/veces para este cliente."
        return "Seleccionado como punto activo alternativo."

    def _next_control_id(self) -> int:
        if not self.existing_rounds:
            return 10001
        return max(round_.control_id for round_ in self.existing_rounds) + 1


def _consume_window(windows: Sequence[TimeWindow], selected: TimeWindow, used_until: datetime) -> List[TimeWindow]:
    updated: List[TimeWindow] = []
    for window in windows:
        if window != selected:
            updated.append(window)
            continue
        if used_until < window.end:
            updated.append(TimeWindow(operator_id=window.operator_id, start=used_until, end=window.end))
    return sorted(updated, key=lambda item: (item.start, item.operator_id, item.end))
