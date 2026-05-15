import argparse
import json
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from typing import Sequence
from urllib.parse import parse_qs, urlparse

from .dump_loader import load_archive, load_sql_file
from .llm_assistant import analyze_plan_with_llm
from .models import CalendarEvent, CalendarType, Client, ExistingRound, Operator, OperatorZone, Point, ReadEvent, Shift
from .planner import PatrolPlanner, PlannerInput
from .sqlgen import build_insert_sql, build_visual, plan_to_dict
from .validator import validate_plan


ROOT = Path(__file__).resolve().parents[1]
UI_DIR = ROOT / "ui"


def create_plan_payload(
    clients: Sequence[Client],
    operators: Sequence[Operator],
    operator_zones: Sequence[OperatorZone],
    shifts: Sequence[Shift],
    points: Sequence[Point],
    reads: Sequence[ReadEvent],
    start: str,
    end: str,
    zone: int,
    calendar_types: Sequence[CalendarType] = (),
    calendar_events: Sequence[CalendarEvent] = (),
    existing_rounds: Sequence[ExistingRound] = (),
) -> dict:
    planner = PatrolPlanner(
        clients=clients,
        operators=operators,
        operator_zones=operator_zones,
        shifts=shifts,
        points=points,
        reads=reads,
        calendar_types=calendar_types,
        calendar_events=calendar_events,
        existing_rounds=existing_rounds,
    )
    plan = planner.plan(
        PlannerInput(
            start=_parse_datetime(start),
            end=_parse_datetime(end),
            zone_id=zone,
        )
    )
    issues = validate_plan(plan)
    return {
        "estado": "ok" if not issues else "revision",
        "resumen": {
            "rondas": len(plan.rounds),
            "avisos": len(plan.warnings),
            "validaciones": len(issues),
            "puntos": sum(len(round_.points) for round_ in plan.rounds),
        },
        "plan": plan_to_dict(plan),
        "sql": build_insert_sql(plan),
        "visualizacion": build_visual(plan),
    }


def create_ai_payload(
    clients: Sequence[Client],
    operators: Sequence[Operator],
    operator_zones: Sequence[OperatorZone],
    shifts: Sequence[Shift],
    points: Sequence[Point],
    reads: Sequence[ReadEvent],
    start: str,
    end: str,
    zone: int,
    calendar_types: Sequence[CalendarType] = (),
    calendar_events: Sequence[CalendarEvent] = (),
    existing_rounds: Sequence[ExistingRound] = (),
    llm_analyzer=analyze_plan_with_llm,
) -> dict:
    plan_payload = create_plan_payload(
        clients=clients,
        operators=operators,
        operator_zones=operator_zones,
        shifts=shifts,
        points=points,
        reads=reads,
        start=start,
        end=end,
        zone=zone,
        calendar_types=calendar_types,
        calendar_events=calendar_events,
        existing_rounds=existing_rounds,
    )
    return {
        "estado": plan_payload["estado"],
        "resumen": plan_payload["resumen"],
        "ia": llm_analyzer(plan_payload),
    }


class LazyDataSource:
    def __init__(self, loader):
        self.loader = loader
        self.value = None
        self.lock = Lock()

    def get(self):
        if self.value is not None:
            return self.value
        with self.lock:
            if self.value is None:
                self.value = self.loader()
        return self.value


def run_server(data_source: LazyDataSource, host: str, port: int) -> None:
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(UI_DIR), **kwargs)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == "/api/plan":
                self._handle_plan(parsed.query)
                return
            if parsed.path == "/api/ia":
                self._handle_ai(parsed.query)
                return
            if parsed.path == "/health":
                self._json({"estado": "ok"})
                return
            super().do_GET()

        def _handle_plan(self, query: str) -> None:
            params = parse_qs(query)
            try:
                data = data_source.get()
                payload = create_plan_payload(
                    clients=data.clients,
                    operators=data.operators,
                    operator_zones=data.operator_zones,
                    shifts=data.shifts,
                    points=data.points,
                    reads=data.reads,
                    calendar_types=data.calendar_types,
                    calendar_events=data.calendar_events,
                    existing_rounds=data.existing_rounds,
                    start=_one(params, "start"),
                    end=_one(params, "end"),
                    zone=_parse_zone(_one(params, "zone")),
                )
            except Exception as exc:
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"estado": "error", "mensaje": str(exc)}, ensure_ascii=False).encode("utf-8"))
                return
            self._json(payload)

        def _handle_ai(self, query: str) -> None:
            params = parse_qs(query)
            try:
                data = data_source.get()
                payload = create_ai_payload(
                    clients=data.clients,
                    operators=data.operators,
                    operator_zones=data.operator_zones,
                    shifts=data.shifts,
                    points=data.points,
                    reads=data.reads,
                    calendar_types=data.calendar_types,
                    calendar_events=data.calendar_events,
                    existing_rounds=data.existing_rounds,
                    start=_one(params, "start"),
                    end=_one(params, "end"),
                    zone=_parse_zone(_one(params, "zone")),
                )
            except Exception as exc:
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"estado": "error", "mensaje": str(exc)}, ensure_ascii=False).encode("utf-8"))
                return
            self._json(payload)

        def _json(self, payload: dict) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"UI disponible en http://{host}:{port}")
    httpd.serve_forever()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="vigilant-planner-ui")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive", help="Ruta al archivo que contiene vria.sql")
    source.add_argument("--sql", help="Ruta al volcado SQL extraído")
    parser.add_argument("--member", default="vria.sql", help="Nombre del miembro dentro del archivo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)

    data_source = LazyDataSource(lambda: load_archive(args.archive, args.member) if args.archive else load_sql_file(args.sql))
    run_server(data_source, args.host, args.port)
    return 0


def _one(params, key: str) -> str:
    value = params.get(key, [""])[0]
    if not value:
        raise ValueError(f"Falta el parámetro '{key}'.")
    return value


def _parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace(" ", "T"))


def _parse_zone(value: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError("La zona debe ser un número entero.") from exc


if __name__ == "__main__":
    raise SystemExit(main())
