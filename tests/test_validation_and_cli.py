import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime, date, time
from pathlib import Path
from tempfile import TemporaryDirectory

from vigilant_planner.cli import main
from vigilant_planner.models import Client, Operator, OperatorZone, PlannedRound, SchedulePlan, Shift
from vigilant_planner.validator import validate_plan


def dt(value):
    return datetime.fromisoformat(value)


class ValidationAndCliTests(unittest.TestCase):
    def test_validator_detects_operator_overlap_and_empty_points(self):
        plan = SchedulePlan(start=dt("2026-06-01 08:00:00"), end=dt("2026-06-01 12:00:00"), zone_id=2)
        plan.rounds = [
            PlannedRound(
                control_id=1,
                client_id=10,
                client_name="Cliente",
                operator_id=20,
                operator_name="Operario",
                start=dt("2026-06-01 08:00:00"),
                end=dt("2026-06-01 09:00:00"),
                score=1,
                points=[],
            ),
            PlannedRound(
                control_id=2,
                client_id=11,
                client_name="Cliente 2",
                operator_id=20,
                operator_name="Operario",
                start=dt("2026-06-01 08:30:00"),
                end=dt("2026-06-01 09:30:00"),
                score=1,
                points=[],
            ),
        ]

        issues = validate_plan(plan)

        self.assertTrue(any(issue.code == "solape_operario" for issue in issues))
        self.assertTrue(any(issue.code == "ronda_sin_puntos" for issue in issues))

    def test_cli_generates_json_from_sql_fixture(self):
        sql = """
INSERT INTO `clientes` (`ID`, `DELEGACION_ID`, `NOMBRE`, `FH_BAJA`, `ZONA`) VALUES
  (10, 1, 'Cliente A', NULL, 2);
INSERT INTO `operarios` (`ID`, `DELEGACION_ID`, `NOMBRE`, `FH_BAJA`) VALUES
  (20, 1, 'Operario A', NULL);
INSERT INTO `operarios_zonas` (`OPERARIO_ID`, `ZONA_ID`) VALUES
  (20, 2);
INSERT INTO `cuadrante` (`ID`, `DELEGACION_ID`, `OPERARIO`, `FECHA`, `TURNO`, `HE1`, `HS1`, `HE2`, `HS2`, `FH_BAJA`) VALUES
  (1, 1, 20, '2026-06-01', 1, '08:00:00', '12:00:00', NULL, NULL, NULL);
INSERT INTO `puntos` (`CODIGO`, `FAMILIA`, `NOMBRE`, `DELEGACION_ID`, `FH_BAJA`, `RELEVANCIA`) VALUES
  (100, 10, 'Main Door', 1, NULL, 3);
INSERT INTO `eventos_lec` (`ID`, `LECTOR_ID`, `FECHA`, `CODIGO`, `FAMILIA`, `DELEGACION_ID`, `OPERARIO`, `CLIENTE`) VALUES
  (1, 500, '2026-05-01 09:00:00', 100, 10, 1, 20, 10);
"""
        with TemporaryDirectory() as temp_dir:
            sql_path = Path(temp_dir) / "fixture.sql"
            sql_path.write_text(sql, encoding="utf-8")
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                exit_code = main(
                    [
                        "plan",
                        "--sql",
                        str(sql_path),
                        "--start",
                        "2026-06-01 08:00:00",
                        "--end",
                        "2026-06-01 12:00:00",
                        "--zone",
                        "2",
                        "--format",
                        "json",
                    ]
                )

        self.assertEqual(exit_code, 0)
        output = stdout.getvalue()
        self.assertIn('"rondas"', output)
        self.assertIn('"validacion"', output)
        self.assertIn("Cliente A", output)


if __name__ == "__main__":
    unittest.main()
