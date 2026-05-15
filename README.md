# Planificador de rondas Vigilant

Implementación para el hackathon: genera propuestas automáticas de rondas de vigilancia a partir del volcado de datos incluido en la carpeta.

## Capturas

Las capturas muestran la aplicación funcionando con los datos reales del reto.

### Planificación automática

![Vista general real del planificador](docs/screenshots/vista-general-real.png)

La pantalla principal resume rondas, puntos, avisos, validación y la línea temporal por operario.

### Detalle operativo

![Detalle real de ronda y validación](docs/screenshots/detalle-validacion-real.png)

Cada ronda incluye cliente, operario, horario, puntos ordenados, relevancia, lecturas esperadas y validación automática.

### Asistente IA

![Resumen del asistente IA](docs/screenshots/ai-resumen.png)

El asistente IA revisa el plan ya validado y genera fortalezas, riesgos, mejoras y preguntas operativas sin modificar el SQL.

### SQL revisable

![SQL generado](docs/screenshots/sql-generado.png)

El resultado incluye sentencias `INSERT` listas para revisar antes de registrar las rondas.

Ver el flujo completo en [`PRESENTACION.md`](PRESENTACION.md).

## Qué Hace

Dado:

- fecha/hora de inicio,
- fecha/hora de fin,
- ID de zona,

el planificador:

- selecciona clientes activos de la zona,
- selecciona operarios activos asignados a la zona,
- calcula disponibilidad desde `cuadrante`,
- excluye ausencias de día completo usando `calendario` y `calendario_tipos`,
- evita solapes con rondas ya existentes en `rondas_calendario`,
- analiza `eventos_lec` para inferir puntos habituales, orden, afinidad operario-cliente y duración,
- prioriza `puntos.RELEVANCIA`,
- genera rondas propuestas,
- emite SQL para `rondas_calendario` y `puntos_x_ronda_dia`,
- devuelve JSON con explicación, avisos y validación automática,
- muestra una línea temporal visual por operario,
- opcionalmente pide a un LLM un análisis ejecutivo del plan ya validado.

## Ejecutar Pruebas

```bash
python3 -m unittest discover -s tests -v
```

La suite cubre:

- parseo del volcado SQL,
- filtrado por zona y registros activos,
- exclusión por ausencia,
- prevención de solapes,
- selección de puntos por relevancia,
- generación de SQL,
- comportamiento básico de CLI,
- validación automática del plan,
- contrato de la UI en castellano.

## Ejecutar Por CLI

```bash
python3 -m vigilant_planner plan \
  --archive vria.7z \
  --start "2026-06-01 08:00:00" \
  --end "2026-06-01 18:00:00" \
  --zone 2 \
  --format todos
```

Formatos de salida:

- `--format visual`: línea temporal compacta por operario.
- `--format json`: plan estructurado, avisos, explicación y validación.
- `--format sql`: solo sentencias SQL.
- `--format todos`: visual, JSON y SQL.

El lector del archivo usa `tar` porque en esta máquina `tar -xOf vria.7z vria.sql` puede leer el `.7z`.

## UI De Demostración En Castellano

Arranca el servidor local:

```bash
python3 -m vigilant_planner.webapp \
  --archive vria.7z \
  --port 8788
```

Abre:

```text
http://127.0.0.1:8788
```

La UI incluye:

- controles para fecha/hora de inicio, fecha/hora de fin y zona,
- resumen de rondas, puntos, avisos y validación,
- lista de rondas propuestas,
- línea temporal por operario con colores por prioridad,
- mapa visual de puntos de la ronda seleccionada,
- detalle tabular con orden, relevancia, lecturas esperadas y motivo,
- lectura ejecutiva para demo,
- panel de asistente IA para detectar riesgos y mejoras operativas,
- panel de validación automática,
- SQL generado listo para revisar.

Con los datos reales y el ejemplo del PDF (`2026-06-01 08:00:00` a `18:00:00`, zona `2`) se generan 11 rondas, 121 puntos, 0 avisos y 0 incidencias de validación.

## Asistente IA Opcional

La integración IA no sustituye al motor de planificación. El flujo es:

1. el motor determinista genera el plan,
2. el validador comprueba rangos, solapes y puntos,
3. el LLM recibe un resumen compacto sin SQL ni volcado completo,
4. la UI muestra fortalezas, riesgos, mejoras y preguntas operativas.

### Opción A: Usar Claude / Anthropic API

Configura la clave antes de arrancar el servidor:

```bash
export VIGILANT_LLM_PROVIDER="anthropic"
export ANTHROPIC_API_KEY="tu_api_key"
python3 -m vigilant_planner.webapp \
  --archive vria.7z \
  --port 8788
```

Si quieres forzar un modelo concreto de Claude:

```bash
export VIGILANT_ANTHROPIC_MODEL="claude-opus-4-7"
```

El modelo por defecto es `claude-sonnet-4-6`. Si el análisis tarda en responder, puedes subir el tiempo máximo de espera:

```bash
export VIGILANT_ANTHROPIC_TIMEOUT="180"
```

Con `VIGILANT_LLM_PROVIDER="auto"`, si existe `ANTHROPIC_API_KEY` en el entorno se usa Claude con prioridad sobre las demás opciones.

### Opción B: Usar Codex CLI Con Tu Suscripción

Si tienes Codex autenticado con tu plan de ChatGPT, puedes usarlo sin pegar una API key en esta app:

```bash
codex login
export VIGILANT_LLM_PROVIDER="codex"
python3 -m vigilant_planner.webapp \
  --archive vria.7z \
  --port 8788
```

La app ejecuta `codex exec` localmente en modo no interactivo, efímero y de solo lectura. Por defecto elimina `OPENAI_API_KEY` del entorno de ese subproceso para evitar que Codex use facturación API por accidente. Si quieres permitirlo explícitamente:

```bash
export VIGILANT_CODEX_ALLOW_API_KEY="1"
```

Si quieres forzar un modelo concreto dentro de Codex:

```bash
export VIGILANT_CODEX_MODEL="gpt-5.3-codex-spark"
```

Si Codex tarda en arrancar o el plan es grande, puedes subir el tiempo máximo:

```bash
export VIGILANT_CODEX_TIMEOUT="300"
```

### Opción C: Usar OpenAI API

Configura la clave antes de arrancar el servidor:

```bash
export VIGILANT_LLM_PROVIDER="openai"
export VIGILANT_LLM_API_KEY="tu_api_key"
export VIGILANT_LLM_MODEL="gpt-5.4-nano"
python3 -m vigilant_planner.webapp \
  --archive vria.7z \
  --port 8788
```

También se acepta `OPENAI_API_KEY`. Si usas un endpoint compatible distinto:

```bash
export VIGILANT_LLM_BASE_URL="https://api.openai.com/v1/chat/completions"
```

Con `VIGILANT_LLM_PROVIDER="auto"`, la app prueba en orden: `ANTHROPIC_API_KEY` → `VIGILANT_LLM_API_KEY` / `OPENAI_API_KEY` → `codex` si está instalado.

La IA no genera SQL alternativo ni aplica cambios automáticamente; cualquier mejora propuesta debe volver a pasar por el motor y la validación.

## Estructura

- `vigilant_planner/models.py`: modelos de dominio.
- `vigilant_planner/dump_loader.py`: carga del volcado MariaDB y del archivo `vria.7z`.
- `vigilant_planner/availability.py`: ventanas laborales, ausencias y solapes.
- `vigilant_planner/history.py`: análisis de lecturas históricas y plantillas de puntos.
- `vigilant_planner/planner.py`: motor de puntuación y planificación.
- `vigilant_planner/sqlgen.py`: salida visual, JSON y SQL.
- `vigilant_planner/validator.py`: comprobaciones automáticas del resultado.
- `vigilant_planner/llm_assistant.py`: análisis IA opcional sobre el plan validado.
- `vigilant_planner/webapp.py`: servidor local de demo y API JSON.
- `ui/`: interfaz web en castellano.
- `tests/`: pruebas automatizadas.

## Heurística Actual

La planificación puntúa candidatos usando:

- relevancia total de los puntos seleccionados,
- afinidad histórica entre operario y cliente,
- encaje dentro de la ventana disponible,
- existencia de histórico útil.

Cuando el tiempo es limitado, se priorizan los puntos de mayor relevancia. Los puntos críticos pueden recibir más lecturas esperadas.

## Límites Conocidos

- `eventos_lec` no marca explícitamente los límites de cada ronda, así que duración y orden se infieren.
- Si un cliente no tiene histórico, se usan puntos activos como alternativa ordenada por relevancia.
- La solución emite SQL; no escribe directamente en la base de datos.
