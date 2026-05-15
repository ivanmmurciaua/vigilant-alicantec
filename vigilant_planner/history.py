from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from statistics import median
from typing import Dict, Iterable, List, Sequence, Tuple

from .models import Point, ReadEvent


PointKey = Tuple[int, int]


@dataclass
class PointTemplate:
    code: int
    family: int
    name: str
    relevance: int
    frequency: int
    first_seen_rank: int


@dataclass
class ClientHistory:
    client_id: int
    operator_counts: Counter = field(default_factory=Counter)
    point_templates: List[PointTemplate] = field(default_factory=list)
    estimated_duration_minutes: int = 30
    has_history: bool = False

    def operator_affinity(self, operator_id: int) -> int:
        return self.operator_counts.get(operator_id, 0)


def build_client_histories(
    client_ids: Iterable[int],
    points: Sequence[Point],
    reads: Sequence[ReadEvent],
    default_duration_minutes: int,
    minutes_per_point: int,
) -> Dict[int, ClientHistory]:
    point_by_key: Dict[PointKey, Point] = {(point.code, point.family): point for point in points if point.active}
    selected_client_ids = set(client_ids)
    by_client: Dict[int, List[ReadEvent]] = defaultdict(list)
    for read in reads:
        if read.client_id in selected_client_ids:
            by_client[read.client_id].append(read)

    histories: Dict[int, ClientHistory] = {}
    global_fallback = _global_point_templates(point_by_key.values())

    for client_id in selected_client_ids:
        client_reads = sorted(by_client.get(client_id, []), key=lambda item: item.at)
        history = ClientHistory(client_id=client_id, estimated_duration_minutes=default_duration_minutes)
        history.has_history = bool(client_reads)
        history.operator_counts.update(read.operator_id for read in client_reads)

        point_counts: Counter = Counter((read.code, read.family) for read in client_reads)
        first_seen = {}
        for read in client_reads:
            first_seen.setdefault((read.code, read.family), len(first_seen) + 1)

        templates: List[PointTemplate] = []
        for key, frequency in point_counts.items():
            point = point_by_key.get(key)
            if point is None:
                continue
            templates.append(
                PointTemplate(
                    code=point.code,
                    family=point.family,
                    name=point.name,
                    relevance=point.relevance,
                    frequency=frequency,
                    first_seen_rank=first_seen.get(key, 10_000),
                )
            )

        if not templates:
            templates = global_fallback

        templates.sort(key=lambda item: (-item.relevance, -item.frequency, item.first_seen_rank, item.code, item.family))
        history.point_templates = templates
        history.estimated_duration_minutes = _estimate_duration(client_reads, default_duration_minutes, minutes_per_point)
        histories[client_id] = history

    return histories


def select_points_for_duration(
    templates: Sequence[PointTemplate],
    duration_minutes: int,
    minutes_per_point: int,
) -> List[PointTemplate]:
    if not templates:
        return []
    capacity = max(1, duration_minutes // max(1, minutes_per_point))
    return list(templates[:capacity])


def _global_point_templates(points: Iterable[Point]) -> List[PointTemplate]:
    templates = [
        PointTemplate(
            code=point.code,
            family=point.family,
            name=point.name,
            relevance=point.relevance,
            frequency=0,
            first_seen_rank=10_000,
        )
        for point in points
    ]
    templates.sort(key=lambda item: (-item.relevance, item.code, item.family))
    return templates


def _estimate_duration(reads: Sequence[ReadEvent], default_duration_minutes: int, minutes_per_point: int) -> int:
    if not reads:
        return default_duration_minutes

    grouped = defaultdict(list)
    for read in reads:
        grouped[(read.client_id, read.operator_id, read.at.date())].append(read.at)

    durations = []
    for timestamps in grouped.values():
        if len(timestamps) < 2:
            continue
        span = max(timestamps) - min(timestamps)
        minutes = int(span.total_seconds() // 60) + minutes_per_point
        if minutes > 0:
            durations.append(minutes)

    if not durations:
        point_count = len({(read.code, read.family) for read in reads})
        return max(default_duration_minutes, point_count * minutes_per_point)

    estimated = int(median(durations))
    return max(minutes_per_point, min(estimated, 180))
