import argparse
from datetime import datetime

from .dump_loader import load_archive, load_sql_file
from .planner import PatrolPlanner, PlannerInput
from .sqlgen import build_insert_sql, build_json, build_visual


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="vigilant-planner", description="Genera una propuesta de rondas de vigilancia.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    plan_parser = subparsers.add_parser("plan", help="Genera una propuesta de rondas")
    source = plan_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sql", help="Ruta al volcado SQL extraído")
    source.add_argument("--archive", help="Ruta al archivo que contiene vria.sql")
    plan_parser.add_argument("--member", default="vria.sql", help="Nombre del miembro dentro del archivo")
    plan_parser.add_argument("--start", required=True, help="Fecha/hora de inicio, por ejemplo 2026-06-01 08:00:00")
    plan_parser.add_argument("--end", required=True, help="Fecha/hora de fin, por ejemplo 2026-06-01 18:00:00")
    plan_parser.add_argument("--zone", required=True, type=int, help="ID de zona")
    plan_parser.add_argument("--format", choices=["todos", "json", "sql", "visual", "all"], default="todos", help="Formato de salida")

    args = parser.parse_args(argv)
    if args.command == "plan":
        data = load_archive(args.archive, args.member) if args.archive else load_sql_file(args.sql)
        planner = PatrolPlanner(
            clients=data.clients,
            operators=data.operators,
            operator_zones=data.operator_zones,
            shifts=data.shifts,
            points=data.points,
            reads=data.reads,
            calendar_types=data.calendar_types,
            calendar_events=data.calendar_events,
            existing_rounds=data.existing_rounds,
        )
        plan = planner.plan(
            PlannerInput(
                start=_parse_datetime(args.start),
                end=_parse_datetime(args.end),
                zone_id=args.zone,
            )
        )
        _print_plan(plan, args.format)
        return 0
    return 1


def _parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace(" ", "T"))


def _print_plan(plan, output_format: str) -> None:
    if output_format == "all":
        output_format = "todos"
    if output_format in {"todos", "visual"}:
        print(build_visual(plan))
    if output_format in {"todos", "json"}:
        if output_format == "todos":
            print("\nJSON")
            print("====")
        print(build_json(plan))
    if output_format in {"todos", "sql"}:
        if output_format == "todos":
            print("\nSQL")
            print("===")
        print(build_insert_sql(plan))
