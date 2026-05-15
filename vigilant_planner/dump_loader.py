import re
import subprocess
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .models import (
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


@dataclass
class LoadedData:
    clients: List[Client] = field(default_factory=list)
    operators: List[Operator] = field(default_factory=list)
    operator_zones: List[OperatorZone] = field(default_factory=list)
    shifts: List[Shift] = field(default_factory=list)
    points: List[Point] = field(default_factory=list)
    reads: List[ReadEvent] = field(default_factory=list)
    calendar_types: List[CalendarType] = field(default_factory=list)
    calendar_events: List[CalendarEvent] = field(default_factory=list)
    existing_rounds: List[ExistingRound] = field(default_factory=list)


def load_sql_file(path: str) -> LoadedData:
    return load_sql_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def load_archive(path: str, member: str = "vria.sql") -> LoadedData:
    sql = extract_archive_member(path, member)
    return load_sql_text(sql)


def extract_archive_member(path: str, member: str = "vria.sql") -> str:
    try:
        import py7zr
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with py7zr.SevenZipFile(path, mode="r") as archive:
                archive.extract(targets=[member], path=tmp)
            return (Path(tmp) / member).read_text(encoding="utf-8", errors="replace")
    except ImportError:
        pass
    result = subprocess.run(
        ["tar", "-xOf", path, member],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return result.stdout.decode("utf-8", errors="replace")


def load_sql_text(sql: str) -> LoadedData:
    data = LoadedData()
    for table, columns, rows in iter_insert_blocks(sql):
        for row in rows:
            values = dict(zip(columns, row))
            _append_row(data, table, values)
    return data


def iter_insert_blocks(sql: str) -> Iterable[Tuple[str, List[str], List[List[object]]]]:
    pattern = re.compile(r"INSERT INTO `([^`]+)`\s*\((.*?)\)\s*VALUES\s*(.*?);", re.S)
    for match in pattern.finditer(sql):
        table = match.group(1)
        columns = [column.strip().strip("`") for column in match.group(2).split(",")]
        yield table, columns, parse_values(match.group(3))


def parse_values(values_sql: str) -> List[List[object]]:
    rows: List[List[object]] = []
    index = 0
    length = len(values_sql)
    while index < length:
        if values_sql[index] != "(":
            index += 1
            continue
        index += 1
        row = []
        token = []
        in_string = False
        while index < length:
            char = values_sql[index]
            if in_string:
                if char == "\\" and index + 1 < length:
                    token.append(values_sql[index + 1])
                    index += 2
                    continue
                if char == "'":
                    if index + 1 < length and values_sql[index + 1] == "'":
                        token.append("'")
                        index += 2
                        continue
                    in_string = False
                    index += 1
                    continue
                token.append(char)
                index += 1
                continue

            if char == "'":
                in_string = True
                index += 1
                continue
            if char == ",":
                row.append(_parse_scalar("".join(token).strip()))
                token = []
                index += 1
                continue
            if char == ")":
                row.append(_parse_scalar("".join(token).strip()))
                rows.append(row)
                index += 1
                break
            token.append(char)
            index += 1
    return rows


def _append_row(data: LoadedData, table: str, values: Dict[str, object]) -> None:
    if table == "clientes":
        data.clients.append(
            Client(
                id=_int(values["ID"]),
                delegation_id=_int(values["DELEGACION_ID"]),
                name=_str(values["NOMBRE"]),
                inactive_at=_datetime_or_none(values.get("FH_BAJA")),
                zone=_int(values["ZONA"]),
            )
        )
    elif table == "operarios":
        data.operators.append(
            Operator(
                id=_int(values["ID"]),
                delegation_id=_int(values["DELEGACION_ID"]),
                name=_str(values["NOMBRE"]),
                inactive_at=_datetime_or_none(values.get("FH_BAJA")),
            )
        )
    elif table == "operarios_zonas":
        data.operator_zones.append(OperatorZone(operator_id=_int(values["OPERARIO_ID"]), zone_id=_int(values["ZONA_ID"])))
    elif table == "cuadrante":
        data.shifts.append(
            Shift(
                id=_int(values["ID"]),
                delegation_id=_int(values["DELEGACION_ID"]),
                operator_id=_int(values["OPERARIO"]),
                day=_date(values["FECHA"]),
                turn=_int(values["TURNO"]),
                start1=_time_or_none(values.get("HE1")),
                end1=_time_or_none(values.get("HS1")),
                start2=_time_or_none(values.get("HE2")),
                end2=_time_or_none(values.get("HS2")),
                inactive_at=_datetime_or_none(values.get("FH_BAJA")),
            )
        )
    elif table == "calendario_tipos":
        data.calendar_types.append(
            CalendarType(
                id=_int(values["ID"]),
                delegation_id=_int(values["DELEGACION_ID"]),
                category=_int(values["CATEGORIA"]),
                name=_str(values["NOMBRE"]),
                inactive_at=_datetime_or_none(values.get("FH_BAJA")),
            )
        )
    elif table == "calendario":
        data.calendar_events.append(
            CalendarEvent(
                id=_int(values["ID"]),
                delegation_id=_int(values["DELEGACION_ID"]),
                operator_id=_int(values["OPERARIO"]),
                day=_date(values["FECHA"]),
                type_id=_int(values["TIPO"]),
                start=_time_or_none(values.get("HINI")) or time(0),
            )
        )
    elif table == "puntos":
        data.points.append(
            Point(
                code=_int(values["CODIGO"]),
                family=_int(values["FAMILIA"]),
                name=_str(values["NOMBRE"]),
                delegation_id=_int(values["DELEGACION_ID"]),
                inactive_at=_datetime_or_none(values.get("FH_BAJA")),
                relevance=_int(values.get("RELEVANCIA", 0)),
            )
        )
    elif table == "eventos_lec":
        data.reads.append(
            ReadEvent(
                id=_int(values["ID"]),
                reader_id=_int(values["LECTOR_ID"]),
                at=_datetime(values["FECHA"]),
                code=_int(values["CODIGO"]),
                family=_int(values["FAMILIA"]),
                delegation_id=_int(values["DELEGACION_ID"]),
                operator_id=_int(values["OPERARIO"]),
                client_id=_int(values["CLIENTE"]),
            )
        )
    elif table == "rondas_calendario":
        data.existing_rounds.append(
            ExistingRound(
                id=_int(values["ID"]),
                control_id=_int(values["CONTROL_ID"]),
                type_control=_str(values["TIPO_CONTROL"]),
                client_id=_int(values["CLIENTE"]),
                operator_id=_int(values["OPERARIO"]),
                start=_datetime(values["INICIO"]),
                end=_datetime(values["FIN"]),
            )
        )


def _parse_scalar(value: str):
    if value.upper() == "NULL" or value == "":
        return None
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    return value


def _int(value) -> int:
    if value is None:
        return 0
    return int(value)


def _str(value) -> str:
    return "" if value is None else str(value)


def _datetime(value) -> datetime:
    if isinstance(value, datetime):
        return value
    text = _str(value)
    if len(text) == 10:
        return datetime.combine(date.fromisoformat(text), time(0))
    return datetime.fromisoformat(text.replace(" ", "T"))


def _datetime_or_none(value) -> Optional[datetime]:
    if value is None:
        return None
    return _datetime(value)


def _date(value) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(_str(value)[:10])


def _time_or_none(value) -> Optional[time]:
    if value is None:
        return None
    return time.fromisoformat(_str(value))
