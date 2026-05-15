from datetime import date, datetime, time, timedelta
from typing import Dict, Iterable, List, Sequence, Set, Tuple

from .models import CalendarEvent, CalendarType, ExistingRound, PlanWarning, Shift, TimeWindow


def each_day(start: datetime, end: datetime) -> Iterable[date]:
    current = start.date()
    last = end.date()
    while current <= last:
        yield current
        current += timedelta(days=1)


def intersect(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> Tuple[datetime, datetime]:
    return max(start_a, start_b), min(end_a, end_b)


def build_availability(
    operator_ids: Set[int],
    shifts: Sequence[Shift],
    calendar_types: Sequence[CalendarType],
    calendar_events: Sequence[CalendarEvent],
    existing_rounds: Sequence[ExistingRound],
    start: datetime,
    end: datetime,
) -> Tuple[List[TimeWindow], List[PlanWarning]]:
    warnings: List[PlanWarning] = []
    full_day_type_ids = {item.id for item in calendar_types if item.active and item.category == 0}
    requested_days = set(each_day(start, end))
    absent_pairs = {
        (event.operator_id, event.day)
        for event in calendar_events
        if event.operator_id in operator_ids and event.day in requested_days and event.type_id in full_day_type_ids
    }

    for operator_id, absent_day in sorted(absent_pairs):
        warnings.append(
            PlanWarning(
                code="ausencia_operario",
                message=f"Operario {operator_id} excluido el {absent_day.isoformat()} por ausencia de día completo.",
            )
        )

    windows: List[TimeWindow] = []
    for shift in shifts:
        if not shift.active or shift.operator_id not in operator_ids:
            continue
        if (shift.operator_id, shift.day) in absent_pairs:
            continue
        for shift_start, shift_end in _shift_segments(shift):
            window_start, window_end = intersect(shift_start, shift_end, start, end)
            if window_start < window_end:
                windows.append(TimeWindow(operator_id=shift.operator_id, start=window_start, end=window_end))

    windows.sort(key=lambda window: (window.operator_id, window.start, window.end))
    return subtract_existing_rounds(windows, existing_rounds, start, end), warnings


def _shift_segments(shift: Shift) -> Iterable[Tuple[datetime, datetime]]:
    for shift_start, shift_end in ((shift.start1, shift.end1), (shift.start2, shift.end2)):
        if shift_start is None or shift_end is None:
            continue
        start_dt = datetime.combine(shift.day, shift_start)
        end_dt = datetime.combine(shift.day, shift_end)
        if end_dt <= start_dt:
            end_dt += timedelta(days=1)
        yield start_dt, end_dt


def subtract_existing_rounds(
    windows: Sequence[TimeWindow],
    existing_rounds: Sequence[ExistingRound],
    requested_start: datetime,
    requested_end: datetime,
) -> List[TimeWindow]:
    by_operator: Dict[int, List[ExistingRound]] = {}
    for round_ in existing_rounds:
        if round_.type_control != "R":
            continue
        if round_.end <= requested_start or round_.start >= requested_end:
            continue
        by_operator.setdefault(round_.operator_id, []).append(round_)

    available: List[TimeWindow] = []
    for window in windows:
        fragments = [(window.start, window.end)]
        for existing in sorted(by_operator.get(window.operator_id, []), key=lambda item: item.start):
            next_fragments = []
            for fragment_start, fragment_end in fragments:
                overlap_start, overlap_end = intersect(fragment_start, fragment_end, existing.start, existing.end)
                if overlap_start >= overlap_end:
                    next_fragments.append((fragment_start, fragment_end))
                    continue
                if fragment_start < overlap_start:
                    next_fragments.append((fragment_start, overlap_start))
                if overlap_end < fragment_end:
                    next_fragments.append((overlap_end, fragment_end))
            fragments = next_fragments
        for fragment_start, fragment_end in fragments:
            if fragment_start < fragment_end:
                available.append(TimeWindow(operator_id=window.operator_id, start=fragment_start, end=fragment_end))
    return sorted(available, key=lambda window: (window.start, window.operator_id, window.end))
