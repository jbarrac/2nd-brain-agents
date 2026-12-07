# 2nd Brain Agents

## Proyecto
Agente ejecutor que lee tareas de Notion, ejecuta UNA por invocación con Claude
(Anthropic API) y escribe el resultado de vuelta en Notion. GitHub Actions como
scheduler (solo manual por ahora, sin cron).

## Arquitectura
- `brief.py` — **«Foco de la semana»**. Cada lunes elige 3 tareas del backlog
  y las pinta al principio de la Página Fija como **una propuesta de 3 casillas,
  una línea cada una** (el modelo solo reformula el título como objetivo corto,
  máx. 60 caracteres con tope en código). No toca el estado de las tareas:
  validarlas es de Javi. Hasta el 23-nov-2026 las pasaba a In Progress y añadía
  «por qué» y «primer paso» de varias líneas; Javi pidió quitarlo. Sustituye a `agent.py`
  (14-nov-2026), que ejecutaba 1 tarea/semana y dejaba el resultado en
  «Agent Result », un campo que Javi no abre. Prompt: `prompts/brief.md`.
- ~~`agent.py`~~ — **retirado a `scripts-puntuales/` el 14-nov-2026.** No se
  borra: su loop (lock con Attempts, áreas activas, proposed_tasks) es la
  referencia si algún día se quiere volver a ejecutar tareas de principio a
  fin. `prompts/executor.md` se queda por lo mismo.
- `config/areas.yaml` — misión/KPIs/constraints por área + `notion_page_id` y flag `active`
- `CONTEXT.md` — contexto del sistema inyectado como `{{CONTEXT_MD}}` en el prompt
- `brain.py` — **punto de entrada único de los modos**. No duplica lógica:
  orquesta `kpis.py` y `linter.py`, que siguen funcionando por separado igual
  que antes. Ritual del lunes: `week status` → `week fix` → `week close` →
  `week open`.
- `linter.py` — Capa 1 de grooming: informe de higiene del backlog (tareas sin
  Context/Output, sin área, huérfanas, estancadas, fallidas). Sin IA. Solo lectura,
  salvo con `--dashboard`, que refresca la sección "Salud del Sistema" en Notion.
  Absorbió el antiguo `diagnostico.py` (identidad de la integración + desglose por estado).
- `groomer.py` — Capa 2 (F1): redacta Context/Output de las tareas 🔴 Alta que los
  tengan **vacíos** y los escribe marcados `[🤖 borrador IA – revisar]`. Nunca
  sobrescribe ni toca Type/Status/relaciones; si no puede redactar con fundamento
  devuelve NEEDS_INPUT. Soporta `--dry-run`.
- `kpis.py` — KPIs de **vida** (no de salud del sistema: eso es `linter.py`).
  Sin IA. Lee Diario de Gratitud [DB] y la página
  "Sistema: Planificación Semanal"; escribe la sección gestionada
  "📈 KPIs Personales" en el dashboard. Lo invoca `linter.yml` con `--write`.

## Modos (`brain.py`)

Un solo verbo por ritual. Los modos que escriben están separados a propósito de
los que solo miran, y el destructivo es siempre manual.

| Modo | Escribe | Qué hace |
|---|---|---|
| `week status` | ❌ | Foto de la semana + preflight: qué lecturas entrarían, si ya está archivada, si falta la retro |
| `week fix` | ❌ | Checklist de huecos con enlace a Notion. **No rellena datos**: inventarlos rompería la serie |
| `week close` | ✅ | Archiva la Página Fija → registra lecturas → repinta el dashboard. Idempotente. **Solo en lunes**: otro día se niega (archivaría la página con el nombre de la semana en curso) |
| `week retry` | ✅ | Recupera las lecturas de la semana **ya cerrada** cuyo dato llegó tarde (Coaching rellenado después del cierre). Solo fuentes fechadas e inmutables; repinta solo las tarjetas |
| `week brief` | ✅ | «Foco de la semana»: propuesta de 3 objetivos (una casilla y una línea cada uno, enlazada a su tarea) al principio de la Página Fija. No cambia el estado de las tareas. `--dry-run` (solo selección, sin modelo), `--con-modelo` (preview completo), `--force` |
| `week open` | ⚠️ | Reset + renombrado desde la Plantilla. **Único destructivo.** Se niega si la semana anterior no está archivada. **Idempotente:** si la página ya es de la semana en curso, no resetea otra vez (protege de una segunda apertura el mismo día, p. ej. la tarea programada llegando tarde). `--force` salta las dos comprobaciones |
| `dash status` | ❌ | Lo que pintarían linter y kpis, sin tocar Notion |
| `dash update` | ✅ | Repinta «Salud del Sistema» + «KPIs Personales». No archiva (`kpis.py --no-archivo`) |

**Por qué `close` y `open` están separados:** archivar es no destructivo y puede
correr solo; resetear borra la Página Fija. Entre uno y otro hay una revisión
humana, y por eso el cron nunca abre semana.

**Pero cuando el cierre lo pide Javi, `open` va detrás sin preguntar**
(2026-11-02). La revisión humana ya es él pidiéndolo; dejar la semana cerrada
y sin abrir le deja sin página donde trabajar, y pasó varias semanas seguidas
(W42, W43, W44 se quedaron sin abrir y él siguió marcando checks sobre la
página de la semana anterior). Así que: cierre a petición → `week close` y
acto seguido `week open`, informando de los dos. El cron de GitHub sigue
cerrando sin abrir; la apertura automática la hace la tarea del lunes 09:30
(abajo), que tiene su propia salvaguarda.

**Automatización del ritual del lunes (1-dic-2026):** una tarea programada lo
ejecuta cada lunes siguiendo la sección **«Ritual del lunes»** (más abajo), que
es la fuente de verdad. Ver allí el reparto entre tareas y por qué el orden.

**El denominador de `checks_semanal` cambia con la Plantilla.** Cada check que
se añade a los 7 días suma 7: 85 → 92 (Comida Sana, 5-oct-2026) → 99 («Comida
Sana, sin Fritos» y «Sin Alcohol» como dos checks, 23-nov-2026, efectivo desde
W48). También baja cuando Javi borra el bloque Facephi de un día que no trabaja.
El porcentaje no es comparable entre semanas con denominadores distintos.

**Proyectos personales: DESACTIVADO desde 2026-09-28.** El KPI contaba to_do
marcados que contuvieran "proyecto personal"/"claude", pero la Plantilla no
tiene ninguno, así que solo podía dar 0 (W36-W39 registraron ceros vacíos).
Para reactivarlo: añadir el check a la Plantilla y poner
`REGISTRAR_PROYECTOS_PERSONALES = True` en `kpis.py` + `Activo` en su fila de
`Dashboard Layout [DB]`. El parseo sigue contando el dato, solo no se registra
ni se pinta.

**Por qué existe `week retry`:** el cron cierra el lunes por la mañana y Javi
rellena la autoevaluación de Coaching después, así que esas 6 lecturas se
quedaban fuera para siempre — pasó en W41 y W42, y hubo que crearlas a mano.
`week retry` solo recupera KPIs cuya fuente es fechada e inmutable (la fila de
Coaching Assessment con Date = domingo); nunca los que se calculan sobre la
Página Fija en vivo, que ya es de otra semana. Por eso repinta solo las
tarjetas (leen la serie histórica) y no el detalle «Sistema Semanal».

**Tres invariantes del «Foco de la semana» (`brief.py`) que hay que mantener:**

1. **Invisible para `checks_semanal`.** Sus casillas NO deben contar en el KPI.
   No hay filtro explícito: se sostiene en la forma del parser —
   `kpis.parse_semana_actual()` solo baja a los `heading_2` cuyo texto empieza
   por un día de la semana, así que un bloque de primer nivel (el callout del
   Foco) es invisible. **Por eso el Foco nunca debe ir DENTRO de un día.**
   Lo cubre `tests/test_brief.py`, que es lo único que cazaría la regresión.
2. **Idempotente por semana ISO.** El callout lleva la semana en el título; si
   ya existe el de la semana en curso, no se regenera ni se llama al modelo.
   Correrlo dos veces deja UNA sección, no dos.
3. **No filtra contenido en CI.** El repo es público y los logs de Actions
   también: en CI solo se imprimen recuentos e IDs, nunca títulos ni texto de
   las tareas. El detalle completo solo se ve en local. Incluye los errores:
   `_detalle_error()` imprime solo el código de estado en CI, porque el cuerpo
   de un 400 de Notion cita el payload enviado (títulos incluidos). Para
   auditar qué eligió el Foco, el dry-run en CI lista los IDs y los títulos se
   resuelven por el conector de Notion, nunca en el log.
   ⚠️ Los logs **antiguos** de `scheduler.yml` (de `agent.py`, hasta el
   9-nov-2026) sí contienen títulos de tareas: `agent.py` imprimía
   `🎯 Tarea: {título}` en cada ejecución.

El reset de `week open` borra TODOS los bloques de la Página Fija, el Foco
incluido — por eso `week_open()` lo regenera al terminar. Si esa regeneración
falla, la semana queda abierta igualmente y se avisa: abrir la semana importa
más que el Foco.

**Regla de oro de los KPIs semanales: se registran SOLO el lunes.** Incluida
Gratitud — su fuente es independiente, pero el valor es acumulado, y
escribirla cualquier otro día congela el conteo parcial de ese día para toda
la semana (bug real de 2026-08-09). `brain.py` **no** reimplementa esta regla:
el preflight llama a `kpis.valores_de_la_semana()`, que es quien decide en el
cierre. Tenerla duplicada hizo que `week status` mintiera sobre Gratitud
durante semanas (2026-10-21).

**La retro semanal (Coaching Assessment [DB]) no se automatiza.** `week status`
avisa si falta la entrada de la semana, pero no la redacta: una reflexión
escrita por una máquina no es una reflexión.

## Ritual del lunes (cierre, apertura y resumen)

**Esta sección es la fuente de verdad del ritual.** La tarea programada de las
09:30 no lleva los pasos en su prompt: solo dice que se siga esta sección. Así,
cualquier cambio se hace aquí, con historial, y la tarea lo recoge sola. Vale
igual para una sesión en la que Javi pida «cerramos y abrimos».

**Quién hace qué cada lunes.** Dos tareas programadas de la app de escritorio,
en el Mac de Javi (solo corren con la app abierta; si está cerrada, al abrirla):
- **08:00 — recordatorio, solo avisa.** Pide terminar de marcar el domingo,
  rellenar Coaching (Date = domingo) y tener a mano las horas de Instagram,
  **antes de las 09:30**.
- **09:30 — «Ritual semanal 2nd Brain (lunes)».** Ejecuta los pasos de abajo con
  aprobación automática y avisa al móvil al terminar.
- Los crones de GitHub siguen como red: llegan hacia las 16:00 UTC, encuentran
  la semana cerrada y el Foco puesto, y no hacen nada.

**Por qué el recordatorio va antes:** la apertura resetea la Página Fija, así
que lo que no esté marcado a las 09:30 se pierde. La comprobación del paso 3 no
lo detecta si el cierre lo acaba de hacer la misma ejecución, porque compara
contra ese cierre. En W48 el cron cerró antes de que Javi marcara el domingo y
hubo que corregir dos lecturas a mano; se pudo solo porque la semana aún no se
había abierto.

Todo se lanza con `gh workflow run linter.yml --repo jbarrac/2nd-brain-agents
-f modo=<modo>` y se lee con `gh run view <id> --log`.

1. **Cierre** — solo en lunes (`week close` se niega otro día). Si el cron ya
   cerró hoy, no repetir. Si no: `week-status` y, si no hay nada raro,
   `week-close`.
2. **Coaching** — fila de Coaching Assessment [DB] con Date = domingo de la
   semana cerrada:
   - existe y el cierre la omitió → `week-retry`;
   - existe sin Date y su título es de esa semana → poner Date = domingo y
     `week-retry`;
   - no existe → no inventarla; queda pendiente. Si Javi la rellena más tarde,
     `week-retry` cuando lo pida (funciona cualquier día).
3. **Antes de abrir** — `week-status`. Si la Página Fija tiene más checks que
   los que registró el cierre, **parar sin abrir** y comparar con el archivo de
   la semana: si son marcas tardías de la semana cerrada (típicamente el
   domingo), corregir `checks_semanal` y `entrenamiento_dias` en KPI Readings
   con una nota del motivo; si son de la semana nueva, avisar a Javi.
4. **Apertura** — `week-open` (se niega sin archivo; regenera el Foco).
   Verificar con `week-status`: página = semana nueva, personal 0/N.
5. **Instagram** — nunca inventarlo: pedir las horas a Javi. Con ellas, crear
   la lectura en KPI Readings (data source `579c1189-60a1-4b0a-8940-88e1fac3882f`):
   - `Registro`: `Horas de Instagram Semana - WXX-AAAA` (la semana cerrada)
   - `Fecha`: **el domingo** de esa semana (convención histórica de este KPI;
     los demás usan el lunes)
   - `Valor`: horas en decimal con 2 decimales (2 h 30 min → 2.5; 1 h 50 min → 1.83)
   - `KPI`: relación a `3af9982c113c8154809cff4c6b72da4f`

   Después, `dash-update` para que la tarjeta de Instagram lo recoja. El
   cierre repintó el dashboard antes de que llegaran las horas, y ahora el
   guard de cierre repetido repinta solo las tarjetas, sin tocar el detalle.
6. **Resumen semanal** — en cuanto Instagram esté registrado (ver abajo). Si
   Javi no da las horas, sale igual con «Instagram: pendiente».

**Nunca:** escribir la autoevaluación de Coaching, cambiar el estado de tareas,
inventar datos.

### Resumen semanal

Lo genera la sesión de Claude, en privado. **Nunca desde GitHub Actions** (sus
logs son públicos) **ni dentro del repo.** Se entrega en el informe final; no
se guarda en Notion salvo que Javi lo pida.

- **Fuente:** el dashboard repintado tras el cierre
  (`35f9982c-113c-8125-afeb-c842bef78dae`), y KPI Readings para comparar con las
  semanas anteriores.
- **Formato:** pensado para escucharse con el modo lectura (lectura en voz
  alta) de la app, en la misma conversación donde se hace el ritual. Prosa
  breve; sin tablas, símbolos, emojis ni enlaces; números escritos como se
  dicen; frases cortas; unas 150 palabras.
- **Contenido, en este orden:**
  1. Una frase de veredicto de la semana.
  2. Cada KPI con su valor, frente a la semana anterior y frente al objetivo
     cuando el dashboard lo muestre: gratitud, checks (avisando si cambió el
     denominador), entrenamientos, Instagram, tareas de prioridad alta, y
     Coaching resumido en media y dimensión más baja.
  3. La tendencia de cuatro semanas, solo donde haya un cambio claro.
  4. El Foco de la semana nueva, en tres líneas.
  5. Lo que falta.

## Workflows (presupuesto Internal: máx 3 — al límite)
- `scheduler.yml` — «🎯 Foco de la Semana» (`brain.py week brief`). Cron lunes
  04:30 UTC + `workflow_dispatch` con inputs `dry_run` y `force`. Corre **antes**
  del cierre (05:00) para que el Foco ya esté puesto cuando Javi abre la página.
  Hasta el 14-nov-2026 este workflow ejecutaba `agent.py`.
- `linter.yml` — «🗓️ Cierre Semanal & Dashboard»: ejecuta `brain.py <modo>`.
  Cron lunes 05:00 UTC → `week-close`. Los modos se eligen con el input `modo`
  en `workflow_dispatch` — así no hace falta un 4º workflow, que no cabe.
  Instala `requirements.txt` y lleva `ANTHROPIC_API_KEY` **porque `week open`
  regenera el Foco** tras el reset: sin las dos cosas, la semana se abre pero
  el Foco se queda sin poner (pasó en W47, 16-nov-2026).

**El cron de `scheduler.yml` escribe el Foco cada lunes sin revisión previa.**
Lo aprobó Javi el 23-nov-2026, tras ver la selección. Antes de eso el cron
escribió el Foco de W47 sin su OK (16-nov), porque se pusheó el commit del Foco
con el cron ya activo y sin avisar — y de paso pasó una tarea de Not Started a
In Progress (eso ya no puede pasar: desde el 23-nov el Foco no toca estados). Lección: **activar un cron que escribe en Notion es una decisión de
Javi, no un efecto secundario de un push.**
- `groomer.yml` — borradores (`groomer.py`), con input `dry_run`.

## Dónde va cada cosa

| Capa | Herramienta | Qué vive ahí | ¿Fuente de verdad? |
|---|---|---|---|
| Automatización | Este repo (`2nd-brain-agents`) | scripts, workflows, prompts, `areas.yaml` | ✅ |
| Doc del sistema | `CLAUDE.md` + `CONTEXT.md` | arquitectura, IDs, campos, quirks | ✅ |
| Ejecución | Notion → 📋 **LifeOS** | Goals, Projects, Tasks, Habits, KPIs, Weekly | ✅ |
| Conocimiento | Notion → 🧠 **2nd Brain** | principios, identidad, Mindset, aprendizajes | ✅ |
| Desarrollo | Claude Code (terminal) | editar este repo | ❌ efímero |
| Pensar / decidir | Claude Chat, Cowork | conversación | ❌ efímero |

**Regla:** si una decisión sobrevive al chat, se escribe en `CLAUDE.md` o en
Notion **en esa misma sesión**. Si no está aquí o en Notion, no existe.
Nada de documentos de handoff entre chats: caducan y desorientan.

## Stack
- **GitHub Actions** — 3 workflows con cron los lunes (ver arriba). `agent.py`
  ya no corre en ninguno desde el 14-nov-2026.
- **Python** — `anthropic` (SDK oficial) + `requests` (Notion) + `pyyaml`
- **Notion API** — base de datos de tareas
- **Anthropic API** — modelo `claude-sonnet-4-6` con structured outputs (JSON garantizado)

## Secrets en GitHub Actions
- `NOTION_TOKEN` — API key de la integración "2nd Brain Agent" en Notion
- `ANTHROPIC_API_KEY` — API key de Anthropic (workspace: Javi's Individual Org).
  La usan `scheduler.yml` (`week brief`), `linter.yml` (`week open` regenera el
  Foco) y `groomer.yml`.
- `NOTION_TASKS_DB_ID` — opcional; `linter.py` y `brief.py` tienen el ID por defecto

## Notion — inventario de IDs

Raíz: **2nd AI Brain (Life OS)** `24c9982c-113c-8080-a885-f312d1d965e6`
(bajo el teamspace "Personal Projects"). Cuelgan tres hubs: `2NB Databases`
`3ae9982c-113c-8000-8d1e-fd9978ac918e`, `🧠 2nd Brain`
`3ae9982c-113c-81c7-8f50-c36d1411daa7`, `📋 LifeOS`
`3ae9982c-113c-81ca-85a9-d38d2714ab55`.

### Bases de datos

⚠️ El **REST ID** (el que usa la API) ≠ el **Collection ID** (el que usa el
conector MCP). Los scripts usan siempre el REST ID.

| DB | REST ID | Collection ID |
|---|---|---|
| Tasks | `067cbf54-b7e7-41b0-9e05-9291a44a31c1` | `e0d47d5f-f0fd-4024-8f6a-e3bfa1bd2d71` |
| Life Areas | `9b80e585-dde0-4102-983b-092f6252bffc` | `8b0b26ab-3f9e-4624-bfe8-cc81a011fede` |
| Goals (Long Term) | `4b9b63a4-8054-48bf-834d-981934f05bec` | `550b8100-01b0-4cb0-8a27-37c0a34b6750` |
| Projects | `d387d060-f9f3-416a-ab5c-359b60ce1ce0` | `c775f9a3-d4c2-4008-b1aa-4702228e2ad2` |
| Mindset | `c94bdd1a-863a-49ed-b167-b83de03816fb` | `4a90bb7a-e3f8-4f52-ba31-e89ac6cc88bb` |
| Habits | `5f2c0fcf-148b-4ba5-9495-31f494eefe07` | `30b76421-69d3-4fb7-bbb1-6831df084820` |
| Diario de Gratitud | `c726a373-ea4e-49bf-8b85-197ae0cddebd` | `683b9872-1613-48e7-96be-35cd68b7c747` |
| Coaching Assessment (antes Weekly Self-Assessment) | `4e203fe2-bba4-4bbb-9be4-be71eb669098` | `87afaa10-aa58-43f8-8078-bac412d0e9ab` |
| KPIs | `3ae9982c-113c-8071-9d03-e543f608f4c2` | `3ae9982c-113c-8072-a998-000b520dca89` |
| KPI Readings ⚠️ sin `[DB]` en el título | `c72ead03-3113-467f-ad46-bc8dc0de71d3` | `579c1189-60a1-4b0a-8940-88e1fac3882f` |
| Dashboard Layout | `58ac5bb7-5808-49b6-9d1f-7319559ce1ad` | `1dec0a0e-a0ef-4a5e-aeee-97e040beab79` |

Las 11 cuelgan de `2NB Databases`. El subsistema de KPIs son tres tablas
acopladas: `KPIs [DB]` define (campo `Clave` = el identificador estable que usa
`kpis.py`, **no renombrar**), `KPI Readings` guarda la serie temporal, y
`Dashboard Layout [DB]` decide qué se pinta y en qué orden.

### Páginas que el código escribe o lee

| Página | ID | Quién |
|---|---|---|
| Dashboard (Main KPIs) | `35f9982c-113c-8125-afeb-c842bef78dae` | `linter.py`, `kpis.py` |
| Planificación Semanal (Current Week) | `3b19982c-113c-809e-a424-c4aa600eeb37` | `kpis.py` (lectura + reset lunes) |
| 🔧 Internal (2nB) — Life Area | `3329982c-113c-8004-9e1f-fe949345cab4` | `areas.yaml` |

### Relaciones entre DBs

En Notion una relación puede ser de **una sola dirección**: si al crearla no
activas "Show on <otra DB>", la propiedad solo existe en el origen.

| Relación | Dirección |
|---|---|
| Goals ↔ Life Areas | ✅ Bidireccional |
| Goals ↔ Projects | ✅ Bidireccional |
| **Projects ↔ Tasks** | ✅ Bidireccional (activada 2026-08) |
| Tasks → Goals | ➡️ Una dirección (deliberado: un Goal acumularía cientos de tareas) |
| Tasks → Life Areas | ⚠️ Una dirección |
| Projects → Life Areas | ⚠️ Una dirección |

⚠️ **Trampa:** `Life Areas [DB]` tiene propiedades `Tasks [DB]` y `Projects [DB]`
que *parecen* el reverso de las de arriba, pero **no están emparejadas**: son
relaciones independientes de una dirección. Rellenar una no actualiza la otra y
pueden contradecirse. La que vale para el código es siempre la del lado de
Tasks/Projects (`Life Area (Link)`, `Life Areas [DB]`).

### Campos vinculados al código
Centralizados en el diccionario `FIELDS` de `brief.py` (y en el de
`scripts-puntuales/agent.py`, si alguna vez se recupera). Si renombras un campo
en Notion, actualiza **solo** el valor correspondiente en `FIELDS`.

| Clave | Nombre en Notion | Tipo | Uso |
|---|---|---|---|
| `task` | `Task` | title | Título |
| `status` | `Status` | select | Filtro + lock + resultado |
| `type` | `Type` | select | Filtro: solo se ejecutan 🤖 Agent |
| `priority` | `Priority` | select | Ordenación (🔴 > 🟡 > 🟢, luego más antigua) |
| `context` | `Context` | text | Input NO confiable para el prompt |
| `output` | `Output (Expected)` | text | Output esperado |
| `result` | `Agent Result ` | text | Resultado (**tiene espacio al final**) |
| `area` | `Life Area (Link)` | relation | Mapea a `config/areas.yaml` vía `notion_page_id` |
| `attempts` | `Attempts` | number | Reintentos; a los 3 → Blocked |
| `last_attempt` | `Last Attempt` | date | Lock anti-duplicados |

### Valores de selects
- **Status:** Not Started, In Progress, Done, Blocked, **Parked** (añadido el
  11-nov-2026 = «ahora no»; `brief.py` nunca lo elige para el Foco)
- **Type:** 🤖 Agent, ⚙️ Semi, 👤 Manual
- **Priority:** 🔴 Alta, 🟡 Media, 🟢 Baja

## Flujo del agente retirado (`scripts-puntuales/agent.py`)
**Histórico — no corre desde el 14-nov-2026.** Se conserva como referencia por
si algún día se vuelve a ejecutar tareas de principio a fin.

1. Query: Status=Not Started, Type=🤖 Agent, Attempts < 3 (o vacío)
2. Ordena por Priority y antigüedad; coge la top 1
3. Lock: Status=In Progress + Last Attempt=now
4. Resuelve el área desde `Life Area (Link)`; si no hay área o está inactiva → Blocked + nota
5. Renderiza `prompts/executor.md` (CONTEXT.md + config del área + campos de la tarea)
6. Llama a la API con structured outputs → JSON `{status, result, proposed_tasks}`
7. DONE → Status=Done; NEEDS_INPUT / BLOCKED → Status=Blocked. Resultado en "Agent Result "
8. Crea `proposed_tasks` (verifica por título que no existan; nunca crea Type=🤖)
9. En excepción: Attempts += 1, Status=Not Started; al 3er fallo → Blocked + error

## Quirks conocidos
- El campo `Agent Result ` tiene un **espacio al final** (así lo creó Notion)
- Collection IDs ≠ REST DB IDs
- Límite de un bloque rich_text: 2000 caracteres (se trunca con header incluido)
- **`kpis.py` duplica a mano los objetivos de `config/areas.yaml`**
  (`META_GRATITUD`, `META_CLAUDE`, `META_CHECKS`). Si cambias un KPI en
  `areas.yaml`, cámbialo también ahí. Deuda conocida y aceptada.
- `Tasks [DB]` tiene campos que el código **no** usa: `Link` y `Projects [DB]`.
  `Goals (Long Term) [DB]` **sí** se usa desde el 14-nov-2026: `brief.py` lo lee
  para priorizar las tareas que cuelgan de un Goal en curso. El campo `Section`
  ya no existe.
- Las vistas de Notion filtradas por relación son solo UI: la API no las ve.
- En `create_pages` las relaciones no se setean; hay que hacer un `update` aparte.

## Modelo de IA
`claude-sonnet-4-6` (el anterior `claude-sonnet-4-20250514` se retira el
15 de junio de 2026). Para reducir costes se puede cambiar a `claude-haiku-4-5`.
