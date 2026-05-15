import unittest
from datetime import datetime, date, time

from vigilant_planner.models import (
    CalendarEvent,
    CalendarType,
    Client,
    ExistingRound,
    Operator,
    OperatorZone,
    Point,
    ReadEvent,
    Shift,
)
from vigilant_planner.planner import PlannerInput, PatrolPlanner
from vigilant_planner.sqlgen import build_insert_sql


def dt(value):
    return datetime.fromisoformat(value)


class PlannerTests(unittest.TestCase):
    def test_filters_candidates_by_zone_and_active_records(self):
        planner = PatrolPlanner(
            clients=[
                Client(id=10, delegation_id=1, name="Cliente zona 2", zone=2),
                Client(id=11, delegation_id=1, name="Cliente zona 3", zone=3),
                Client(id=12, delegation_id=1, name="Cliente inactivo", zone=2, inactive_at=dt("2026-01-01 00:00:00")),
            ],
            operators=[
                Operator(id=20, delegation_id=1, name="Operario zona 2"),
                Operator(id=21, delegation_id=1, name="Operario zona 3"),
                Operator(id=22, delegation_id=1, name="Operario inactivo", inactive_at=dt("2026-01-01 00:00:00")),
            ],
            operator_zones=[
                OperatorZone(operator_id=20, zone_id=2),
                OperatorZone(operator_id=21, zone_id=3),
                OperatorZone(operator_id=22, zone_id=2),
            ],
            shifts=[
                Shift(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12)),
                Shift(id=2, delegation_id=1, operator_id=21, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12)),
            ],
            points=[Point(code=100, family=10, delegation_id=1, name="Puerta", relevance=2)],
            reads=[ReadEvent(id=1, reader_id=1, at=dt("2026-05-01 09:00:00"), code=100, family=10, delegation_id=1, operator_id=20, client_id=10)],
        )

        plan = planner.plan(PlannerInput(start=dt("2026-06-01 08:00:00"), end=dt("2026-06-01 12:00:00"), zone_id=2))

        self.assertEqual([round_.client_id for round_ in plan.rounds], [10])
        self.assertEqual([round_.operator_id for round_ in plan.rounds], [20])

    def test_full_day_absence_removes_operator(self):
        planner = PatrolPlanner(
            clients=[Client(id=10, delegation_id=1, name="Cliente", zone=2)],
            operators=[
                Operator(id=20, delegation_id=1, name="Ausente"),
                Operator(id=21, delegation_id=1, name="Disponible"),
            ],
            operator_zones=[OperatorZone(operator_id=20, zone_id=2), OperatorZone(operator_id=21, zone_id=2)],
            shifts=[
                Shift(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12)),
                Shift(id=2, delegation_id=1, operator_id=21, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12)),
            ],
            calendar_types=[CalendarType(id=1, delegation_id=1, category=0, name="Holiday")],
            calendar_events=[CalendarEvent(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), type_id=1, start=time(0))],
            points=[Point(code=100, family=10, delegation_id=1, name="Puerta", relevance=2)],
            reads=[ReadEvent(id=1, reader_id=1, at=dt("2026-05-01 09:00:00"), code=100, family=10, delegation_id=1, operator_id=21, client_id=10)],
        )

        plan = planner.plan(PlannerInput(start=dt("2026-06-01 08:00:00"), end=dt("2026-06-01 12:00:00"), zone_id=2))

        self.assertEqual(len(plan.rounds), 1)
        self.assertEqual(plan.rounds[0].operator_id, 21)
        self.assertTrue(any("ausencia" in warning.message.lower() for warning in plan.warnings))

    def test_existing_rounds_prevent_overlaps(self):
        planner = PatrolPlanner(
            clients=[Client(id=10, delegation_id=1, name="Cliente", zone=2)],
            operators=[Operator(id=20, delegation_id=1, name="Operario")],
            operator_zones=[OperatorZone(operator_id=20, zone_id=2)],
            shifts=[Shift(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12))],
            points=[Point(code=100, family=10, delegation_id=1, name="Puerta", relevance=2)],
            reads=[ReadEvent(id=1, reader_id=1, at=dt("2026-05-01 09:00:00"), code=100, family=10, delegation_id=1, operator_id=20, client_id=10)],
            existing_rounds=[
                ExistingRound(id=1, control_id=99, type_control="R", client_id=10, operator_id=20, start=dt("2026-06-01 08:00:00"), end=dt("2026-06-01 09:00:00"))
            ],
        )

        plan = planner.plan(PlannerInput(start=dt("2026-06-01 08:00:00"), end=dt("2026-06-01 12:00:00"), zone_id=2))

        self.assertEqual(len(plan.rounds), 1)
        self.assertGreaterEqual(plan.rounds[0].start, dt("2026-06-01 09:00:00"))

    def test_relevance_prioritizes_points_when_round_capacity_is_limited(self):
        reads = [
            ReadEvent(id=1, reader_id=1, at=dt("2026-05-01 09:00:00"), code=100, family=10, delegation_id=1, operator_id=20, client_id=10),
            ReadEvent(id=2, reader_id=1, at=dt("2026-05-01 09:01:00"), code=101, family=10, delegation_id=1, operator_id=20, client_id=10),
            ReadEvent(id=3, reader_id=1, at=dt("2026-05-01 09:02:00"), code=102, family=10, delegation_id=1, operator_id=20, client_id=10),
        ]
        planner = PatrolPlanner(
            clients=[Client(id=10, delegation_id=1, name="Cliente", zone=2)],
            operators=[Operator(id=20, delegation_id=1, name="Operario")],
            operator_zones=[OperatorZone(operator_id=20, zone_id=2)],
            shifts=[Shift(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(9))],
            points=[
                Point(code=100, family=10, delegation_id=1, name="Baja", relevance=0),
                Point(code=101, family=10, delegation_id=1, name="Crítica", relevance=3),
                Point(code=102, family=10, delegation_id=1, name="Media", relevance=1),
            ],
            reads=reads,
            minutes_per_point=20,
        )

        plan = planner.plan(PlannerInput(start=dt("2026-06-01 08:00:00"), end=dt("2026-06-01 09:00:00"), zone_id=2))

        self.assertEqual([(point.code, point.relevance) for point in plan.rounds[0].points], [(101, 3), (102, 1), (100, 0)])
        self.assertTrue(any(point.expected_reads > 1 for point in plan.rounds[0].points if point.code == 101))

    def test_generates_sql_for_rounds_and_points(self):
        planner = PatrolPlanner(
            clients=[Client(id=10, delegation_id=1, name="Cliente", zone=2)],
            operators=[Operator(id=20, delegation_id=1, name="Operario")],
            operator_zones=[OperatorZone(operator_id=20, zone_id=2)],
            shifts=[Shift(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12))],
            points=[Point(code=100, family=10, delegation_id=1, name="Puerta", relevance=2)],
            reads=[ReadEvent(id=1, reader_id=1, at=dt("2026-05-01 09:00:00"), code=100, family=10, delegation_id=1, operator_id=20, client_id=10)],
            existing_rounds=[ExistingRound(id=1, control_id=10000, type_control="R", client_id=99, operator_id=99, start=dt("2026-01-01 09:00:00"), end=dt("2026-01-01 10:00:00"))],
        )

        plan = planner.plan(PlannerInput(start=dt("2026-06-01 08:00:00"), end=dt("2026-06-01 12:00:00"), zone_id=2))
        sql = build_insert_sql(plan)

        self.assertIn("INSERT INTO rondas_calendario", sql)
        self.assertIn("10001", sql)
        self.assertIn("'R'", sql)
        self.assertIn("INSERT INTO puntos_x_ronda_dia", sql)
        self.assertIn("'2026-06-01", sql)


if __name__ == "__main__":
    unittest.main()
