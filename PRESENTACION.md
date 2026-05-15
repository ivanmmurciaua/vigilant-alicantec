# Presentación — Planificador de rondas Vigilant

Formato pensado para usarse como guion de demo. Cada bloque es una diapositiva con el mismo patrón: título, mensaje, apoyo visual y notas de exposición.

---

## Diapositiva 1 — Portada

**Mensaje en pantalla**

Planificador automático de rondas de vigilancia con validación, SQL revisable y asistente IA.

![Vista general real del planificador](docs/screenshots/vista-general-real.png)

**Notas de exposición**

- Partimos de datos reales del reto.
- El sistema genera una propuesta operativa, no una simulación aleatoria.
- La IA se usa para revisar y explicar, no para saltarse reglas.

---

## Diapositiva 2 — Problema operativo

**Mensaje en pantalla**

Planificar rondas manualmente es lento, difícil de auditar y propenso a solapes o asignaciones inviables.

| Dolor operativo | Impacto |
| --- | --- |
| Muchos clientes y puntos | Cuesta priorizar qué cubrir |
| Turnos y ausencias | Riesgo de asignar operarios no disponibles |
| Histórico disperso | Difícil saber qué puntos se suelen leer |
| SQL manual | Riesgo de errores al registrar rondas |

**Notas de exposición**

- El reto no es solo pintar un calendario: hay que respetar restricciones reales.
- La solución debe ser explicable para que un coordinador pueda revisarla.
- La salida debe poder convertirse en registros de base de datos.

---

## Diapositiva 3 — Solución propuesta

**Mensaje en pantalla**

Un flujo determinista que transforma el volcado `vria.7z` en planificación validada, UI visual, SQL y revisión IA.

| Entrada | Motor | Salida |
| --- | --- | --- |
| Fechas, zona y volcado SQL | Disponibilidad, histórico, relevancia y validación | Rondas, puntos, SQL, avisos e IA |

```text
Datos reales → Motor de planificación → Validación → UI / SQL / Asistente IA
```

**Notas de exposición**

- La planificación se calcula con reglas del dominio.
- La validación automática es la barrera de seguridad.
- La IA añade análisis ejecutivo y preguntas operativas.

---

## Diapositiva 4 — Parámetros de planificación

**Mensaje en pantalla**

La demo se genera con intervalo, zona y datos reales del reto.

![Vista superior y métricas](docs/screenshots/dashboard.png)

**Datos de demo**

| Parámetro | Valor |
| --- | --- |
| Inicio | `2026-06-01 08:00:00` |
| Fin | `2026-06-01 18:00:00` |
| Zona | `2` |
| Resultado | `11` rondas, `121` puntos, `0` avisos, `0` incidencias |

**Notas de exposición**

- La pantalla superior permite reproducir rápidamente el caso del PDF.
- Las métricas resumen si el plan es presentable antes de entrar al detalle.

---

## Diapositiva 5 — Línea temporal por operario

**Mensaje en pantalla**

La planificación se entiende de un vistazo por operario, horario y prioridad.

![Vista general real del planificador](docs/screenshots/vista-general-real.png)

**Qué demuestra**

- Rondas distribuidas por trabajador.
- Tramos horarios claros.
- Priorización visual por relevancia.
- Detección rápida de huecos o concentración.

**Notas de exposición**

- Esta vista convierte la salida algorítmica en una herramienta de coordinación.
- El objetivo es que no haga falta revisar SQL para entender el plan.

---

## Diapositiva 6 — Detalle de una ronda

**Mensaje en pantalla**

Cada ronda explica cliente, operario, horario, puntos y motivo de selección.

![Detalle real de ronda y validación](docs/screenshots/detalle-validacion-real.png)

**Qué demuestra**

- Cliente y operario asignados.
- Puntuación de la ronda.
- Puntos ordenados.
- Relevancia y lecturas esperadas.
- Validación automática visible junto al detalle.

**Notas de exposición**

- La trazabilidad es clave: cada punto tiene motivo.
- Esto permite revisar una ronda concreta sin salir de la UI.

---

## Diapositiva 7 — Tabla de puntos

**Mensaje en pantalla**

La ruta queda lista para auditar antes de insertarse en base de datos.

![Tabla real de puntos](docs/screenshots/tabla-puntos-real.png)

**Campos relevantes**

| Campo | Uso |
| --- | --- |
| `ORDEN` | Secuencia de visita |
| `CODIGO/FAMILIA` | Identificación del punto |
| `RELEVANCIA` | Prioridad operativa |
| `Lecturas` | `CANT_VECES` esperado |
| `Motivo` | Justificación de inclusión |

**Notas de exposición**

- Esta tabla conecta la decisión visual con `puntos_x_ronda_dia`.
- La relevancia se usa para priorizar puntos críticos.

---

## Diapositiva 8 — Validación automática

**Mensaje en pantalla**

El sistema detecta incompatibilidades antes de que el plan se use operativamente.

![Avisos operativos reales](docs/screenshots/avisos-operativos-real.png)

**Validaciones**

- Rondas dentro del intervalo solicitado.
- Sin solapes por operario.
- Sin rondas vacías.
- `CONTROL_ID` único.
- Orden de puntos coherente.
- Lecturas esperadas positivas.
- Avisos por ausencias de día completo.

**Notas de exposición**

- La validación evita depender de pruebas visuales manuales.
- Los avisos no rompen necesariamente el plan: indican restricciones aplicadas.

---

## Diapositiva 9 — Lectura ejecutiva

**Mensaje en pantalla**

Resumen ejecutivo para explicar el plan sin entrar en tablas internas.

![Lectura ejecutiva real](docs/screenshots/lectura-ejecutiva-real.png)

**Qué aporta**

- Operarios asignados sin solapes.
- Puntos críticos priorizados.
- Estado de validación.
- Motivos principales de la ronda.

**Notas de exposición**

- Es la vista más útil para cerrar la explicación con negocio.
- Permite responder rápido: “¿por qué este plan es defendible?”.

---

## Diapositiva 10 — SQL generado

**Mensaje en pantalla**

El resultado no se aplica a ciegas: se entrega como SQL revisable.

![SQL generado](docs/screenshots/sql-generado.png)

**Tablas cubiertas**

| Tabla | Contenido |
| --- | --- |
| `rondas_calendario` | Ronda, cliente, operario, inicio y fin |
| `puntos_x_ronda_dia` | Puntos, lecturas esperadas y orden |

**Notas de exposición**

- El sistema genera `INSERT`, no escribe directamente en producción.
- El coordinador o equipo técnico puede revisar antes de aplicar.

---

## Diapositiva 11 — Asistente IA: resumen

**Mensaje en pantalla**

La IA revisa el plan validado y lo convierte en una explicación operativa.

![Resumen del asistente IA](docs/screenshots/ai-resumen.png)

**Reglas de seguridad**

- No inventa datos.
- No modifica SQL.
- No ignora disponibilidad.
- No aplica cambios automáticamente.

**Notas de exposición**

- La IA está acotada: analiza un resumen compacto del plan.
- La fuente de verdad sigue siendo el motor determinista y el validador.

---

## Diapositiva 12 — Asistente IA: riesgos

**Mensaje en pantalla**

La IA ayuda a detectar puntos débiles que conviene revisar.

![Riesgos detectados por IA](docs/screenshots/ai-riesgos.png)

**Riesgos que puede señalar**

- Puntos críticos omitidos.
- Rondas consecutivas con poco margen.
- Clientes con poco histórico.
- Rondas con baja puntuación.
- Posibles incoherencias de cobertura.

**Notas de exposición**

- No aprueba ni rechaza: prioriza la revisión humana.
- Es útil para una demo porque convierte datos técnicos en conversación operativa.

---

## Diapositiva 13 — Asistente IA: mejoras

**Mensaje en pantalla**

Las sugerencias IA se presentan como acciones revisables, no como cambios automáticos.

![Mejoras propuestas por IA](docs/screenshots/ai-mejoras.png)

**Ejemplos de mejora**

- Revisar puntos omitidos críticos.
- Añadir margen mínimo entre rondas.
- Auditar coherencia de totales.
- Marcar rondas de un solo punto.
- Mejorar explicación cuando no hay histórico.

**Notas de exposición**

- Cada mejora debería volver a pasar por planificación y validación.
- Este enfoque reduce riesgo de alucinaciones o decisiones no verificadas.

---

## Diapositiva 14 — Asistente IA: preguntas

**Mensaje en pantalla**

La IA también ayuda a cerrar requisitos con el equipo operativo.

![Preguntas operativas de IA](docs/screenshots/ai-preguntas.png)

**Preguntas útiles**

- ¿Qué puntos críticos no deben omitirse nunca?
- ¿Hay margen mínimo obligatorio entre rondas?
- ¿Cómo penalizar clientes sin histórico?
- ¿Son válidas las rondas de un solo punto?
- ¿Cuándo debe elevarse un aviso a bloqueo?

**Notas de exposición**

- Esta parte muestra que la herramienta no solo calcula: ayuda a mejorar el proceso.
- Sirve para abrir conversación con stakeholders.

---

## Diapositiva 15 — Cobertura técnica

**Mensaje en pantalla**

El proyecto está respaldado por pruebas automatizadas.

| Área | Cobertura |
| --- | --- |
| Datos | Parser del volcado SQL |
| Reglas | Zona, activos, ausencias y solapes |
| Planificación | Relevancia, puntos y SQL |
| UI | Contrato en castellano |
| IA | Integración simulada sin llamadas externas |

```bash
python3 -m pytest -q
```

```text
16 passed
```

**Notas de exposición**

- La demo no depende de testeo manual de UX.
- El flujo crítico tiene tests reproducibles.

---

## Diapositiva 16 — Cierre

**Mensaje en pantalla**

Una propuesta completa: útil, coherente, explicable, validada y lista para revisar.

**Entregables**

- Motor de planificación operativo.
- UI visual en castellano.
- SQL revisable.
- Validación automática.
- Asistente IA opcional vía API o Codex CLI.
- README y capturas reales para presentación.

**Notas de exposición**

- Cumple el objetivo del reto porque usa los datos reales y genera una planificación defendible.
- La siguiente mejora natural sería optimizar tiempos punto-a-punto y múltiples rondas por cliente.

---

## Anexo — Captura real en navegador

**Mensaje en pantalla**

Evidencia adicional de la aplicación ejecutándose en navegador.

![Detalle en navegador real](docs/screenshots/detalle-navegador-real.png)

**Notas de exposición**

- Esta captura conserva contexto de ejecución real.
- Puede usarse si se quiere demostrar que no son mockups.
