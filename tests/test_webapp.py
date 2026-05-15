import unittest
from datetime import date, time
from pathlib import Path

from vigilant_planner.models import Client, Operator, OperatorZone, Point, ReadEvent, Shift
from vigilant_planner.webapp import create_ai_payload, create_plan_payload


def dt(value):
    from datetime import datetime

    return datetime.fromisoformat(value)


class WebAppTests(unittest.TestCase):
    def test_create_plan_payload_includes_spanish_sections(self):
        payload = create_plan_payload(
            clients=[Client(id=10, delegation_id=1, name="Cliente A", zone=2)],
            operators=[Operator(id=20, delegation_id=1, name="Operario A")],
            operator_zones=[OperatorZone(operator_id=20, zone_id=2)],
            shifts=[Shift(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12))],
            points=[Point(code=100, family=10, delegation_id=1, name="Puerta principal", relevance=3)],
            reads=[ReadEvent(id=1, reader_id=1, at=dt("2026-05-01 09:00:00"), code=100, family=10, delegation_id=1, operator_id=20, client_id=10)],
            start="2026-06-01 08:00:00",
            end="2026-06-01 12:00:00",
            zone=2,
        )

        self.assertEqual(payload["resumen"]["rondas"], 1)
        self.assertEqual(payload["estado"], "ok")
        self.assertIn("sql", payload)
        self.assertIn("visualizacion", payload)
        self.assertEqual(payload["plan"]["rondas"][0]["cliente"]["nombre"], "Cliente A")

    def test_spanish_ui_contains_expected_demo_labels(self):
        html = Path("ui/index.html").read_text(encoding="utf-8")
        js = Path("ui/app.js").read_text(encoding="utf-8")

        self.assertIn("Planificador de rondas", html)
        self.assertIn("Fecha y hora de inicio", html)
        self.assertIn("Generar planificación", html)
        self.assertIn("Validación automática", js)
        self.assertIn("function normalizarPayload", js)
        self.assertIn("plan.rounds", js)

    def test_create_ai_payload_uses_injected_analyzer(self):
        def fake_analyzer(plan_payload):
            self.assertEqual(plan_payload["resumen"]["rondas"], 1)
            return {
                "estado": "ok",
                "modelo": "fake",
                "mensaje": "Análisis simulado.",
                "analisis": {"mejoras": [{"titulo": "Mejora", "impacto": "medio", "accion_sugerida": "Revisar.", "requiere_revalidacion": True}]},
            }

        payload = create_ai_payload(
            clients=[Client(id=10, delegation_id=1, name="Cliente A", zone=2)],
            operators=[Operator(id=20, delegation_id=1, name="Operario A")],
            operator_zones=[OperatorZone(operator_id=20, zone_id=2)],
            shifts=[Shift(id=1, delegation_id=1, operator_id=20, day=date(2026, 6, 1), turn=1, start1=time(8), end1=time(12))],
            points=[Point(code=100, family=10, delegation_id=1, name="Puerta principal", relevance=3)],
            reads=[ReadEvent(id=1, reader_id=1, at=dt("2026-05-01 09:00:00"), code=100, family=10, delegation_id=1, operator_id=20, client_id=10)],
            start="2026-06-01 08:00:00",
            end="2026-06-01 12:00:00",
            zone=2,
            llm_analyzer=fake_analyzer,
        )

        self.assertEqual(payload["estado"], "ok")
        self.assertEqual(payload["ia"]["modelo"], "fake")
        self.assertEqual(payload["ia"]["analisis"]["mejoras"][0]["titulo"], "Mejora")


if __name__ == "__main__":
    unittest.main()
