from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import List, Optional


@dataclass(frozen=True)
class Client:
    id: int
    delegation_id: int
    name: str
    zone: int
    inactive_at: Optional[datetime] = None

    @property
    def active(self) -> bool:
        return self.inactive_at is None


@dataclass(frozen=True)
class Operator:
    id: int
    delegation_id: int
    name: str
    inactive_at: Optional[datetime] = None

    @property
    def active(self) -> bool:
        return self.inactive_at is None


@dataclass(frozen=True)
class OperatorZone:
    operator_id: int
    zone_id: int


@dataclass(frozen=True)
class Shift:
    id: int
    delegation_id: int
    operator_id: int
    day: date
    turn: int
    start1: Optional[time] = None
    end1: Optional[time] = None
    start2: Optional[time] = None
    end2: Optional[time] = None
    inactive_at: Optional[datetime] = None

    @property
    def active(self) -> bool:
        return self.inactive_at is None


@dataclass(frozen=True)
class CalendarType:
    id: int
    delegation_id: int
    category: int
    name: str
    inactive_at: Optional[datetime] = None

    @property
    def active(self) -> bool:
        return self.inactive_at is None


@dataclass(frozen=True)
class CalendarEvent:
    id: int
    delegation_id: int
    operator_id: int
    day: date
    type_id: int
    start: time


@dataclass(frozen=True)
class Point:
    code: int
    family: int
    delegation_id: int
    name: str
    relevance: int = 0
    inactive_at: Optional[datetime] = None

    @property
    def active(self) -> bool:
        return self.inactive_at is None


@dataclass(frozen=True)
class ReadEvent:
    id: int
    reader_id: int
    at: datetime
    code: int
    family: int
    delegation_id: int
    operator_id: int
    client_id: int


@dataclass(frozen=True)
class ExistingRound:
    id: int
    control_id: int
    type_control: str
    client_id: int
    operator_id: int
    start: datetime
    end: datetime


@dataclass(frozen=True)
class TimeWindow:
    operator_id: int
    start: datetime
    end: datetime

    @property
    def minutes(self) -> int:
        return max(0, int((self.end - self.start).total_seconds() // 60))


@dataclass
class PlannedPoint:
    code: int
    family: int
    name: str
    relevance: int
    expected_reads: int
    order: int
    reason: str


@dataclass
class PlannedRound:
    control_id: int
    client_id: int
    client_name: str
    operator_id: int
    operator_name: str
    start: datetime
    end: datetime
    score: float
    points: List[PlannedPoint] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)


@dataclass
class PlanWarning:
    code: str
    message: str


@dataclass
class SchedulePlan:
    start: datetime
    end: datetime
    zone_id: int
    rounds: List[PlannedRound] = field(default_factory=list)
    warnings: List[PlanWarning] = field(default_factory=list)

