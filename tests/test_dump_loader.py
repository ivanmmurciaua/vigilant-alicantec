import unittest

from vigilant_planner.dump_loader import load_sql_text


class DumpLoaderTests(unittest.TestCase):
    def test_loads_core_tables_from_mariadb_inserts(self):
        sql = """
CREATE TABLE IF NOT EXISTS `clientes` (`ID` int);
INSERT INTO `clientes` (`ID`, `DELEGACION_ID`, `NOMBRE`, `FH_BAJA`, `ZONA`) VALUES
  (10, 1, 'Cliente A', NULL, 2),
  (11, 1, 'Cliente B', '2026-01-01 00:00:00', 2);
INSERT INTO `operarios` (`ID`, `DELEGACION_ID`, `NOMBRE`, `FH_BAJA`) VALUES
  (20, 1, 'Operario A', NULL);
INSERT INTO `operarios_zonas` (`OPERARIO_ID`, `ZONA_ID`) VALUES
  (20, 2);
INSERT INTO `cuadrante` (`ID`, `DELEGACION_ID`, `OPERARIO`, `FECHA`, `TURNO`, `HE1`, `HS1`, `HE2`, `HS2`, `FH_BAJA`) VALUES
  (1, 1, 20, '2026-06-01', 1, '08:00:00', '12:00:00', NULL, NULL, NULL);
INSERT INTO `calendario_tipos` (`ID`, `DELEGACION_ID`, `CATEGORIA`, `NOMBRE`, `FH_BAJA`) VALUES
  (1, 1, 0, 'Absence', NULL);
INSERT INTO `calendario` (`ID`, `DELEGACION_ID`, `OPERARIO`, `FECHA`, `TIPO`, `HINI`) VALUES
  (1, 1, 20, '2026-06-02', 1, '00:00:00');
INSERT INTO `puntos` (`CODIGO`, `FAMILIA`, `NOMBRE`, `DELEGACION_ID`, `FH_BAJA`, `RELEVANCIA`) VALUES
  (100, 10, 'Main Door', 1, NULL, 3);
INSERT INTO `eventos_lec` (`ID`, `LECTOR_ID`, `FECHA`, `CODIGO`, `FAMILIA`, `DELEGACION_ID`, `OPERARIO`, `CLIENTE`) VALUES
  (1, 500, '2026-05-01 09:00:00', 100, 10, 1, 20, 10);
INSERT INTO `rondas_calendario` (`ID`, `CONTROL_ID`, `TIPO_CONTROL`, `CLIENTE`, `INICIO`, `FIN`, `OPERARIO`) VALUES
  (1, 10000, 'R', 10, '2026-05-01 09:00:00', '2026-05-01 09:30:00', 20);
"""

        data = load_sql_text(sql)

        self.assertEqual(len(data.clients), 2)
        self.assertEqual(data.clients[0].name, "Cliente A")
        self.assertEqual(data.clients[1].inactive_at.year, 2026)
        self.assertEqual(data.operators[0].id, 20)
        self.assertEqual(data.shifts[0].start1.hour, 8)
        self.assertEqual(data.calendar_types[0].category, 0)
        self.assertEqual(data.calendar_events[0].day.isoformat(), "2026-06-02")
        self.assertEqual(data.points[0].relevance, 3)
        self.assertEqual(data.reads[0].client_id, 10)
        self.assertEqual(data.existing_rounds[0].control_id, 10000)


if __name__ == "__main__":
    unittest.main()
