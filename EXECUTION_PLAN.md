# Hackathon Execution Plan

## Challenge Summary

Build a solution that generates a reasoned proposal for security patrol rounds. The user provides:

- Start datetime.
- End datetime.
- Zone ID.

The system must return:

- Planned rounds by operator, client, start time, and end time.
- Control points included in each round.
- Expected read count per point.
- Read order when applicable.
- SQL `INSERT` statements for `rondas_calendario` and `puntos_x_ronda_dia`.
- A visual representation, preferably a Gantt/table by operator.
- A short explanation of why the assignment was proposed.

## Local Assets Reviewed

- `Doc explicativo - RETO IA.pdf`: 10-page challenge brief.
- `Diagrama E-R base de datos.png`: entity-relationship diagram image.
- `vria.7z`: archive containing `vria.sql`, a MariaDB dump for `vria_m2m_db`.

Core tables in the dump:

- `clientes`: work centers, linked to `zonas` by `clientes.ZONA = zonas.ID`.
- `operarios`: workers.
- `operarios_zonas`: worker-zone assignment.
- `cuadrante`: operator working hours, with `HE1/HS1` and `HE2/HS2`.
- `calendario` and `calendario_tipos`: full-day absence/events.
- `puntos`: control points with `RELEVANCIA` from 0 to 3.
- `eventos_lec`: historical reads by operator/client/point/date.
- `rondas_calendario`: generated or historical planned rounds.
- `puntos_x_ronda_dia`: points assigned to each planned round.

## Product Target

A small planning application or CLI that can run against the provided SQL data and produce a reviewable plan for a selected interval and zone.

Minimum hackathon-ready scope:

- One command or form input: `start`, `end`, `zone`.
- Deterministic scheduling heuristic.
- JSON result plus SQL output.
- Simple visual timeline by operator.
- Explanation fields for selected clients, operators, points, and relevance choices.

## Execution Phases

### Phase 1: Data Setup

- Extract/load `vria.sql` into MariaDB, or convert it into SQLite for local demo speed.
- Create data access queries for active records where `FH_BAJA IS NULL`.
- Verify example input from the PDF: `2026-06-01 08:00:00`, `2026-06-01 18:00:00`, zone `2`.

Deliverable: reproducible local data load and basic table counts.

### Phase 2: Candidate Selection

- Select active clients for the requested zone.
- Select active operators assigned to the same zone through `operarios_zonas`.
- Build candidate pairs of `operator x client`.
- Exclude clients/operators outside the requested zone.

Deliverable: candidate list with exclusion reasons.

### Phase 3: Availability Engine

- Expand `cuadrante` rows into concrete working windows for each operator.
- Intersect working windows with requested start/end.
- Remove operators with full-day absence in `calendario` joined to `calendario_tipos.CATEGORIA = 0`.
- Track proposed rounds per operator to prevent overlaps.

Deliverable: available time windows per operator.

### Phase 4: Historical Pattern Mining

- Use `eventos_lec` to infer likely route templates per client:
  - frequent operators per client,
  - frequent points per client,
  - point read frequency,
  - typical point order by timestamp,
  - approximate round duration from historical reads.
- Join points through `CODIGO + FAMILIA` to get `RELEVANCIA`.
- If history is thin, fall back to all active points observed for the client or globally relevant points.

Deliverable: ranked candidate round templates per client.

### Phase 5: Scheduling Heuristic

- Score each possible round using:
  - point relevance coverage,
  - operator history with client,
  - fit inside available window,
  - no overlap with existing proposal,
  - historical frequency and recency.
- Prefer higher `RELEVANCIA` points when the window is too short.
- Derive `CANT_VECES` from historical frequency and relevance.
- Derive `ORDEN` from historical read sequence; use `0` if no reliable ordering exists.

Deliverable: selected rounds with scores and explanations.

### Phase 6: Output Generation

- Generate stable new `CONTROL_ID` values greater than the current max.
- Emit `INSERT INTO rondas_calendario`.
- Emit `INSERT INTO puntos_x_ronda_dia`.
- Return a structured response:
  - `rounds`,
  - `points`,
  - `sql`,
  - `warnings`,
  - `explanations`.

Deliverable: copyable SQL plus machine-readable JSON.

### Phase 7: Visual Review

- Build a simple Gantt/table view grouped by operator.
- Show round blocks with client, time, score, and key point count.
- Add detail panel/table for point order and expected reads.
- Highlight warnings: no available operator, insufficient historical data, dropped low-relevance points.

Deliverable: visual plan that can be reviewed before inserting SQL.

### Phase 8: Validation And Demo

- Validate constraints:
  - no rounds outside operator working windows,
  - no operator overlaps,
  - no full-day absence conflicts,
  - all clients/operators belong to the requested zone,
  - generated SQL columns match target tables.
- Prepare demo scenario using the PDF example input.
- Prepare pitch: "not random, operationally reasoned, explainable, and SQL-ready."

Deliverable: working demo path and validation checklist.

## Suggested Architecture

- `data/`: SQL dump or extracted database.
- `planner/queries`: candidate and historical data queries.
- `planner/availability`: shift/absence/window logic.
- `planner/scoring`: relevance, historical affinity, and fit scoring.
- `planner/scheduler`: assignment loop and overlap checks.
- `planner/output`: JSON and SQL generation.
- `ui/`: visual timeline, if building a web demo.

## First Implementation Slice

1. Load or convert the dump.
2. Implement a CLI:
   - `plan --start "2026-06-01 08:00:00" --end "2026-06-01 18:00:00" --zone 2`
3. Return only:
   - candidates,
   - availability windows,
   - one scheduled round per eligible client where possible,
   - SQL inserts,
   - JSON explanations.
4. Add visual timeline after the planner works.

## Open Questions

- Should the demo write to a real MariaDB instance, or should it stay read-only and only emit SQL?
- Should `CONTROL_ID` be generated from `MAX(CONTROL_ID) + 1`, or from a separate configured sequence/range?
- Should points be inferred only from historical `eventos_lec`, or can all active `puntos` be considered when history is absent?
- What is the expected default duration for a round when history cannot estimate it?
- Is travel time between different clients required for the hackathon demo, or can we focus on intra-client point timing?

## Risks

- The historical data may not cover every client/zone combination.
- `eventos_lec` does not explicitly mark round boundaries, so route templates must be inferred.
- Full optimization is unnecessary for the hackathon; a transparent heuristic is safer and easier to explain.
- Insert SQL must avoid clashing with existing `CONTROL_ID` values.
