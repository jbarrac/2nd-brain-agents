"""
2nd Brain — KPIs Personales (sin IA)

Computa los KPIs de VIDA (no de salud del sistema: eso es linter.py) y los
escribe como sección gestionada "📈 KPIs Personales" en el dashboard de Notion.

Fuentes:
  - Gratitud      → Diario de Gratitud [DB] (días con entrada en la semana)
  - Claude        → checkbox diario en la página de Planificación Semanal
  - Checks        → to_do de la Planificación Semanal, bloque personal vs Facephi
  - Entrenamientos → checkbox diario "Deporte / Ejercicio" en la Planificación Semanal
  - Tareas        → Tasks [DB] (snapshot SEMANAL desde 2026-09-07, igual que el resto —
                     antes era diario, Javi lo alineó con Gratitud/Checks/Proyectos)
  - Coaching      → Coaching Assessment [DB] (6 KPIs, uno por dimensión — Financial/
                     Health/Mental/Professional/Social/Time —, fila que Javi ya rellena
                     él mismo cada semana; kpis.py solo la copia a KPI Readings)

Instagram (Clave `instagram_horas`) YA NO se auto-detecta: el campo del que
salía ("Instagram (h)" en Weekly Self-Assessment) desapareció al renombrar esa
DB a Coaching Assessment [DB] (2026-08-09). Javi decidió que a partir de ahora
sea 100% manual, como Peso o Rentabilidad — una lectura suelta en
KPI Readings [DB] cuando toque. El renderizado (tarjeta + detalle) ya es
genérico vía Dashboard Layout [DB], así que no hace falta código para eso.

Solo lee (salvo KPI Readings y su propio bloque del dashboard). Coste: 0 tokens de IA.
"""

import os
import sys
from datetime import date, datetime, timedelta

import requests

# ── Configuración ──────────────────────────────────────────────────────────────

NOTION_TOKEN      = os.environ["NOTION_TOKEN"]
GRATITUD_DB_ID    = "c726a373ea4e49bf8b85197ae0cddebd"   # Diario de Gratitud [DB]
PLANNING_PAGE_ID  = "3b19982c113c809ea424c4aa600eeb37"   # Planificación Semanal (Current Week)
SISTEMA_PAGE_ID   = "2ed9982c113c809a9186eca7c1f79385"   # Sistema: Planificación Semanal — cuelga # Histórico
TEMPLATE_PAGE_ID  = "3809982c113c80bd8e57c188737cafd9"   # _ DDMMM2026 Template Planificación Semanal
TASKS_DB_ID       = "067cbf54b7e741b09e059291a44a31c1"   # Tasks [DB] (Roadmap & Tasks)
DASHBOARD_PAGE_ID = "35f9982c113c8125afebc842bef78dae"   # 📊 Dashboard (Main KPIs)
KPIS_DB_ID        = "3ae9982c113c80719d03e543f608f4c2"   # KPIs [DB] — definiciones
READINGS_DB_ID    = "c72ead033113467fad46bc8dc0de71d3"   # KPI Readings [DB] — serie temporal
LAYOUT_DB_ID      = "58ac5bb7580849b69d1f7319559ce1ad"   # Dashboard Layout [DB] — qué se pinta y cómo
COACHING_DB_ID    = "4e203fe2bba44bbb9be4be71eb669098"   # Coaching Assessment [DB] — autoevaluación semanal

SENTINEL   = "📈 KPIs Personales"          # título del bloque gestionado (editable por Javi)
FIRMA      = "por kpis.py"                 # marca en el contenido: ancla real, no la toca nadie

# Ancla = columna `Clave` de KPIs [DB], no el nombre. El nombre es de Javi y lo
# retoca; la Clave es el contrato con este script y no se renombra nunca.
CLAVE_GRATITUD      = "gratitud_dias"
CLAVE_CLAUDE        = "proyectos_personales"
CLAVE_CHECKS        = "checks_semanal"    # Javi fusionó personal + Facephi en un KPI
CLAVE_TAREAS        = "tareas_pendientes"
CLAVE_ENTRENAMIENTO = "entrenamiento_dias"

# Proyectos personales: DESACTIVADO 2026-09-28. El KPI cuenta to_do marcados
# cuyo texto contenga CLAUDE_MARKERS, pero la Plantilla semanal no tiene
# ninguno, así que por construcción solo podía salir 0 — cuatro semanas
# seguidas (W36-W39) registrando un cero que no significaba nada. Javi lo
# aparca hasta hacerlo operativo (añadir el check a la Plantilla, o medirlo
# desde otra fuente). Mientras esté en False no se registra la lectura ni se
# pinta en el dashboard; el parseo sigue contando `claude_dias`, así que
# volver a True lo reactiva entero sin más cambios.
REGISTRAR_PROYECTOS_PERSONALES = False

# Claves derivadas de la plantilla semanal que se registran al cerrar. Tupla
# única para que activar/desactivar un KPI no haya que recordarlo en los
# cuatro sitios que la recorren.
CLAVES_PLANTILLA = ((CLAVE_CHECKS, CLAVE_ENTRENAMIENTO) if not REGISTRAR_PROYECTOS_PERSONALES
                    else (CLAVE_CHECKS, CLAVE_CLAUDE, CLAVE_ENTRENAMIENTO))

# Coaching: 6 KPIs, uno por dimensión de Coaching Assessment [DB] — Javi decidió
# 2026-09-18 que fueran 6 KPIs separados y no un agregado, porque cada dimensión
# se lee y se actúa por separado. El hábito de rellenar la autoevaluación cada
# semana ya vive en otro checklist; esto solo sincroniza la puntuación, si existe.
CLAVES_COACHING = (
    ("coaching_financial",    "Financial"),
    ("coaching_health",       "Health"),
    ("coaching_mental",       "Mental"),
    ("coaching_professional", "Professional"),
    ("coaching_social",       "Social"),
    ("coaching_time",         "Time"),
)

# Objetivos (espejo de config/areas.yaml — si cambian allí, cambian aquí)
META_GRATITUD = 3   # días/semana con entrada
META_CLAUDE   = 4   # días/semana con trabajo en proyectos personales
META_CHECKS   = 5   # días/semana con el bloque personal completo

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES_ABBR = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL",
              "AGO", "SEP", "OCT", "NOV", "DIC"]

# Umbral de "dato viejo" para tarjetas manuales (Instagram, Sueño...). No
# distingue por Frecuencia del KPI todavía — hoy todos los manuales del panel
# son semanales, así que un umbral único vale; revisar si se añade uno diario
# o mensual.
UMBRAL_OBSOLETO_DIAS = 10
# Un to_do cuyo texto contenga esto cuenta como "día usando Claude".
CLAUDE_MARKERS = ("proyecto personal", "claude")
# Igual, para "día con ejercicio" — coincide con el ítem fijo de la Plantilla
# ("Deporte / Ejercicio [Gym, Paddle, Andar, Nadar] + Creatina"), marcado
# siempre que Javi haga cualquiera de esas actividades.
ENTRENAMIENTO_MARKERS = ("deporte",)

NOTION_HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28",
}

# ── Notion: lectura ─────────────────────────────────────────────────────────────

def query_db(db_id):
    rows, cursor = [], None
    while True:
        payload = {"page_size": 100}
        if cursor:
            payload["start_cursor"] = cursor
        r = requests.post(f"https://api.notion.com/v1/databases/{db_id}/query",
                          headers=NOTION_HEADERS, json=payload)
        if not r.ok:
            print(f"❌ Notion error {r.status_code}: {r.text}")
        r.raise_for_status()
        data = r.json()
        rows.extend(data.get("results", []))
        if not data.get("has_more"):
            return rows
        cursor = data.get("next_cursor")


def list_block_children(block_id):
    children, cursor = [], None
    while True:
        params = {"page_size": 100}
        if cursor:
            params["start_cursor"] = cursor
        r = requests.get(f"https://api.notion.com/v1/blocks/{block_id}/children",
                         headers=NOTION_HEADERS, params=params)
        r.raise_for_status()
        data = r.json()
        children.extend(data.get("results", []))
        if not data.get("has_more"):
            return children
        cursor = data.get("next_cursor")


def plain(block, kind):
    return "".join(i["plain_text"] for i in block.get(kind, {}).get("rich_text", [])).strip()

# ── Semana de referencia ────────────────────────────────────────────────────────

def semana_referencia(today=None):
    """Lunes y domingo de la semana a reportar.

    El cron corre el lunes de madrugada: ese día lo interesante es la semana
    que acaba de cerrar, no la que empieza vacía. El resto de días, la actual.
    """
    today = today or date.today()
    ref = today - timedelta(days=3) if today.weekday() == 0 else today
    lunes = ref - timedelta(days=ref.weekday())
    return lunes, lunes + timedelta(days=6)

# ── KPI: Tareas pendientes (snapshot diario, no semanal) ────────────────────────

def contar_tareas_pendientes():
    """(total, abiertas, alta_prioridad_abiertas) de Tasks [DB].

    Réplica ligera de lo que linter.py ya calcula para su propio informe —
    aceptamos el escaneo duplicado de Tasks [DB] a cambio de que kpis.py no
    dependa de linter.py ni comparta estado entre scripts.
    """
    total = abiertas = alta = 0
    for row in query_db(TASKS_DB_ID):
        props = row["properties"]
        status = (props.get("Status", {}).get("select") or {}).get("name")
        priority = (props.get("Priority", {}).get("select") or {}).get("name")
        total += 1
        if status in ("Not Started", "In Progress"):
            abiertas += 1
            if priority == "🔴 Alta":
                alta += 1
    return total, abiertas, alta

# ── KPI: Coaching (6 dimensiones) ───────────────────────────────────────────────

def obtener_coaching_semana(domingo):
    """Fila de Coaching Assessment [DB] cuya Date coincide con el domingo de
    cierre de la semana — Javi la rellena él mismo con esa fecha al terminar
    la semana. None si todavía no la ha rellenado: no hay nada que inventar,
    igual que con Gratitud/Checks cuando falta el dato de origen."""
    for row in query_db(COACHING_DB_ID):
        fecha = (row["properties"].get("Date", {}).get("date") or {}).get("start")
        if fecha and fecha[:10] == domingo.isoformat():
            props = row["properties"]
            return {campo: props.get(campo, {}).get("number") for _, campo in CLAVES_COACHING}
    return None

# ── KPI 2: Gratitud ─────────────────────────────────────────────────────────────

def kpi_gratitud(lunes, domingo):
    """Días distintos con entrada dentro de la semana de referencia."""
    dias = set()
    total = 0
    for row in query_db(GRATITUD_DB_ID):
        fecha = (row["properties"].get("Fecha", {}).get("date") or {}).get("start")
        if not fecha:
            continue
        d = datetime.fromisoformat(fecha[:10]).date()
        total += 1
        if lunes <= d <= domingo:
            dias.add(d)
    return {"dias": len(dias), "total_historico": total}

# ── KPIs 3 y 4: plantilla semanal ───────────────────────────────────────────────

def parse_semana_actual():
    """Lee la página fija de la semana en curso.

    A diferencia del diseño anterior (una página histórica que crecía cada
    semana y Javi podaba a mano, con el riesgo de perder días antes de que
    corriera el cron), esta página es SIEMPRE la misma: el esqueleto de los
    7 días está presente desde el lunes. El reset (ver
    resetear_semana_desde_plantilla()) ya NO es automático — solo archivar()
    corre solo cada lunes; el reset es una acción explícita, para darle
    margen a Javi de corregir el cierre antes de que se borre nada.

    Cada día es un heading_2 con toggle=true ("## Lunes... {toggle=true}"),
    y sus to_do viven ANIDADOS dentro (hijos del heading, no hermanos) — hay
    que bajar un nivel más que en el diseño anterior. El divider `---` sigue
    separando bloque personal / bloque Facephi dentro de cada día.
    """
    bloques = list_block_children(PLANNING_PAGE_ID)
    titulo = next((plain(b, "heading_3") for b in bloques if b["type"] == "heading_3"),
                  "Semana actual")

    dias, claude_dias, entrenamiento_dias = {}, 0, 0

    for b in bloques:
        if b["type"] != "heading_2" or not b.get("has_children"):
            continue
        texto = plain(b, "heading_2")
        dia = next((d for d in DIAS if texto.lower().startswith(d.lower())), None)
        if not dia:
            continue

        dias[dia] = {"personal": [0, 0], "facephi": [0, 0]}
        seccion = "personal"
        for hijo in list_block_children(b["id"]):
            if hijo["type"] == "divider":
                seccion = "facephi"
                continue
            if hijo["type"] == "to_do":
                checked = hijo["to_do"].get("checked", False)
                texto_item = plain(hijo, "to_do").lower()
                dias[dia][seccion][1] += 1
                if checked:
                    dias[dia][seccion][0] += 1
                    if any(m in texto_item for m in CLAUDE_MARKERS):
                        claude_dias += 1
                    if any(m in texto_item for m in ENTRENAMIENTO_MARKERS):
                        entrenamiento_dias += 1

    if not dias:
        return None
    return {"titulo": titulo, "dias": dias, "claude_dias": claude_dias,
            "entrenamiento_dias": entrenamiento_dias}


def _titulo_semana(lunes):
    """'17AGO' a partir del lunes de referencia — mismo formato que ya usa Javi
    en los títulos de página ('Current Week 17AGO', 'Week 10AGO')."""
    return f"{lunes.day}{MESES_ABBR[lunes.month - 1]}"


def _semana_iso(lunes):
    """'W36-2026' — número de semana ISO con año, para no confundir la W36
    de un año con la de otro. Añadido junto a _titulo_semana (no en su
    lugar) en los títulos de página, a petición de Javi."""
    anio, semana, _ = lunes.isocalendar()
    return f"W{semana}-{anio}"


def _sin_nulos(valor):
    """Notion devuelve `null` en campos opcionales al LEER (icon, href, link...)
    pero rechaza ese mismo `null` explícito al CREAR — quiere la clave ausente,
    no en None. Limpieza recursiva porque el null puede estar anidado (p. ej.
    dentro de cada item de un rich_text, no solo a nivel de bloque)."""
    if isinstance(valor, dict):
        return {k: _sin_nulos(v) for k, v in valor.items() if v is not None}
    if isinstance(valor, list):
        return [_sin_nulos(v) for v in valor]
    return valor


def clonar_bloque(block):
    """Reconstruye un bloque LEÍDO en la forma que espera la API para crear
    uno nuevo — Notion usa (casi) la misma forma para leer y escribir estas
    propiedades (rich_text, checked, color, is_toggleable...), así que una
    copia superficial de block[tipo] basta (tras quitar los null). Recursivo:
    clona también los hijos, así que un toggle con to_do anidados (los días)
    se copia entero de una vez.
    """
    tipo = block["type"]
    contenido = _sin_nulos(dict(block.get(tipo) or {}))
    nuevo = {"object": "block", "type": tipo, tipo: contenido}
    if block.get("has_children"):
        contenido["children"] = [clonar_bloque(h) for h in list_block_children(block["id"])]
    return nuevo


def _titulo_archivo(lunes):
    return f"Planificación Semanal (Week {_titulo_semana(lunes)} · {_semana_iso(lunes)})"


def existe_archivo(nombre):
    """Evita duplicar el archivo si el cron corre dos veces el mismo lunes."""
    for b in list_block_children(SISTEMA_PAGE_ID):
        if b["type"] == "child_page" and b["child_page"].get("title") == nombre:
            return True
    return False


def archivar_semana(lunes):
    """Duplica el contenido ACTUAL de la Página Fija a una página nueva bajo
    # Histórico en la página Sistema — mismo naming que Javi ya usa a mano
    ('Week 10AGO', 'Week 3AGO'), con el número de semana ISO añadido. No
    destructivo: solo crea, nunca borra ni toca la Página Fija. Se llama
    todos los lunes, incondicionalmente — es la red de seguridad antes de
    cualquier corrección o reseteo posterior.
    """
    nombre = _titulo_archivo(lunes)
    if existe_archivo(nombre):
        print(f"⏭️  Archivo «{nombre}» ya existe — no se duplica.")
        return

    bloques = [clonar_bloque(b) for b in list_block_children(PLANNING_PAGE_ID)]
    payload = {
        "parent": {"page_id": SISTEMA_PAGE_ID},
        "properties": {"title": {"title": [{"text": {"content": nombre}}]}},
        "children": bloques,
    }
    r = requests.post("https://api.notion.com/v1/pages", headers=NOTION_HEADERS, json=payload)
    if not r.ok:
        print(f"❌ Error archivando «{nombre}»: {r.status_code} {r.text}")
    r.raise_for_status()
    print(f"🗄️  «{nombre}» archivada bajo # Histórico ({len(bloques)} bloques de nivel superior).")


def _lunes_actual(today=None):
    """Lunes de la semana EN CURSO (no la que se acaba de cerrar) — para
    titular la Página Fija tras un reset. Distinto de semana_referencia(),
    que mira hacia atrás para reportar la semana ya cerrada."""
    today = today or date.today()
    return today - timedelta(days=today.weekday())


def _heading_semana(lunes):
    """'Semana 14SEP2026 · W38-2026' — el heading_3 interno de la Página Fija.
    Lleva la semana ISO porque parse_semana_actual() lo devuelve como `titulo`
    y build_blocks() lo compara contra la semana reportada para detectar que
    la página ya avanzó (guard de re-parseo ciego)."""
    return f"Semana {_titulo_semana(lunes)}{lunes.year} · {_semana_iso(lunes)}"


def _renombrar_heading_semana(bloques, lunes):
    """Tras pegar la Plantilla, su heading_3 dice «Semana DDMMM2026 (Plantilla)»
    — el reset renombraba la PÁGINA pero no este heading, así que la semana en
    curso se reportaba con título de plantilla (visto en W37, 2026-09-14).
    `bloques` es la respuesta del PATCH children: trae los ids recién creados."""
    for b in bloques:
        if b.get("type") == "heading_3":
            nuevo = _heading_semana(lunes)
            r = requests.patch(f"https://api.notion.com/v1/blocks/{b['id']}", headers=NOTION_HEADERS,
                               json={"heading_3": {"rich_text": [{"text": {"content": nuevo}}]}})
            if not r.ok:
                print(f"❌ Error renombrando el heading de la semana: {r.status_code} {r.text}")
            r.raise_for_status()
            print(f"🏷️  Heading interno renombrado a «{nuevo}».")
            return
    print("⚠️  La Plantilla no tiene heading_3 — no se renombra el heading interno.")


def resetear_semana_desde_plantilla():
    """Sustituye TODO el contenido de la Página Fija por el de la Plantilla
    (checks, texto y Focus Semanal incluidos — réplica exacta, sin
    excepciones) y renombra la página a la semana en curso, p. ej.
    «Planificación Semanal (Current Week 24AGO · W35-2026)».

    NO se llama automáticamente desde el cron — es una acción explícita
    (--reset-semana) para no borrar nada antes de que Javi haya podido
    revisar/corregir el cierre de la semana. Asume que la semana ya se
    archivó (archivar_semana()) antes de llamar a esto.
    """
    plantilla = list_block_children(TEMPLATE_PAGE_ID)
    if not plantilla:
        print("❌ La Plantilla no tiene contenido — abortando, no se toca nada.")
        return

    actuales = list_block_children(PLANNING_PAGE_ID)
    for b in actuales:
        r = requests.delete(f"https://api.notion.com/v1/blocks/{b['id']}", headers=NOTION_HEADERS)
        if not r.ok:
            print(f"❌ Error borrando bloque: {r.status_code} {r.text}")
        r.raise_for_status()

    nuevos = [clonar_bloque(b) for b in plantilla]
    r = requests.patch(f"https://api.notion.com/v1/blocks/{PLANNING_PAGE_ID}/children",
                       headers=NOTION_HEADERS, json={"children": nuevos})
    if not r.ok:
        print(f"❌ Error escribiendo el contenido de la Plantilla: {r.status_code} {r.text}")
    r.raise_for_status()
    creados = r.json().get("results", [])

    lunes_actual = _lunes_actual()
    _renombrar_heading_semana(creados, lunes_actual)
    nuevo_titulo = (f"Planificación Semanal (Current Week {_titulo_semana(lunes_actual)}"
                     f" · {_semana_iso(lunes_actual)})")
    r = requests.patch(f"https://api.notion.com/v1/pages/{PLANNING_PAGE_ID}",
                       headers=NOTION_HEADERS,
                       json={"properties": {"title": {"title": [{"text": {"content": nuevo_titulo}}]}}})
    if not r.ok:
        print(f"❌ Error renombrando la página: {r.status_code} {r.text}")
    r.raise_for_status()

    print(f"🧹 Semana reseteada desde la Plantilla — {len(actuales)} bloques sustituidos por "
          f"{len(nuevos)} nuevos. Página renombrada a «{nuevo_titulo}».")

# ── KPI Readings: escritura de la serie temporal ────────────────────────────────

def kpi_index():
    """{clave: {'id', 'nombre', 'frecuencia'}} de las filas de KPIs [DB] que
    tienen Clave.

    Solo entran las filas con `Clave` rellena: es la señal explícita de que el
    dashboard gestiona ese KPI. Sin Clave, el script lo ignora. `frecuencia`
    se usa solo para decidir el formato del título de la lectura (semanal →
    "Nombre - WXX-AAAA"), no para nada de cálculo.
    """
    idx = {}
    for row in query_db(KPIS_DB_ID):
        props = row["properties"]
        clave = "".join(i["plain_text"] for i in
                        props.get("Clave", {}).get("rich_text", [])).strip()
        nombre = "".join(i["plain_text"] for i in
                         props.get("Nombre", {}).get("title", [])).strip()
        frecuencia = (props.get("Frecuencia", {}).get("select") or {}).get("name")
        if clave:
            idx[clave] = {"id": row["id"], "nombre": nombre, "frecuencia": frecuencia}
    return idx


def layout_rows(seccion="KPIs Personales"):
    """Filas de Dashboard Layout [DB]: qué KPI se pinta, cómo y en qué orden.

    Decoupled a propósito: esta DB no sabe nada de Clave (eso es el ancla de
    ESCRITURA de sincronizar_readings, sin relación con esto). Aquí solo
    importa la relación KPI → página, para poder mostrar cualquier fila de
    KPIs [DB] con lecturas, tenga Clave o no (p. ej. un KPI manual como
    Rentabilidad Mensual podría añadirse aquí como 'Valor fijo' sin que
    kpis.py sepa calcularlo).
    """
    filas = []
    for row in query_db(LAYOUT_DB_ID):
        props = row["properties"]
        if not props.get("Activo", {}).get("checkbox"):
            continue
        if (props.get("Sección", {}).get("select") or {}).get("name") != seccion:
            continue
        kpi_rel = props.get("KPI", {}).get("relation", [])
        if not kpi_rel:
            continue
        etiqueta = "".join(i["plain_text"] for i in
                           props.get("Etiqueta", {}).get("title", [])).strip()
        icono = "".join(i["plain_text"] for i in
                        props.get("Icono", {}).get("rich_text", [])).strip()
        # Sin .strip(): un espacio inicial en "Sufijo" (" h", " abiertas") es
        # intencional — sufijos tipo "/7" o "%" no lo llevan. Strip se comía
        # el espacio y dejaba "4abiertas", "6.8h" pegados al valor.
        sufijo = "".join(i["plain_text"] for i in
                         props.get("Sufijo", {}).get("rich_text", []))
        # Grupo: opcional. En blanco = tarjeta suelta, en el flujo general.
        # Relleno = se agrupa con las demás filas del mismo Grupo en su propio
        # bloque de filas, con un encabezado, en vez de mezclarse por Orden
        # con tarjetas de otra familia (ver construir_tarjetas).
        grupo = "".join(i["plain_text"] for i in
                        props.get("Grupo", {}).get("rich_text", [])).strip()
        filas.append({
            "kpi_id":        kpi_rel[0]["id"].replace("-", ""),
            "etiqueta":      etiqueta,
            "icono":         icono or "📊",
            "sufijo":        sufijo,
            "tipo":          (props.get("Tipo", {}).get("select") or {}).get("name", "Tarjeta"),
            "orden":         props.get("Orden", {}).get("number") or 0,
            "menor_es_mejor": bool(props.get("Menor es mejor", {}).get("checkbox")),
            "meta":          props.get("Meta", {}).get("number"),
            "grupo":         grupo,
        })
    filas.sort(key=lambda f: f["orden"])
    return filas


def readings_de_fecha(fecha):
    """ids de KPI que YA tienen lectura en esa fecha (para no duplicar)."""
    ya = set()
    for row in query_db(READINGS_DB_ID):
        props = row["properties"]
        f = (props.get("Fecha", {}).get("date") or {}).get("start")
        if f and f[:10] == fecha.isoformat():
            for rel in props.get("KPI", {}).get("relation", []):
                ya.add(rel["id"].replace("-", ""))
    return ya


def crear_reading(kpi_id, nombre, fecha, valor, nota=None, frecuencia=None):
    """`frecuencia` (de KPIs [DB], no cálculo) decide el título: los KPIs
    Semanales se titulan "Nombre - WXX-AAAA" (a petición de Javi, para poder
    escanear la serie por número de semana); el resto conserva la fecha
    completa, porque WXX repetido varias veces en la misma semana (p. ej. un
    snapshot Diario) sería ambiguo — la fecha sigue viva en la propiedad
    `Fecha` de Notion en cualquier caso, esto es solo el título visible."""
    if frecuencia == "Semanal":
        titulo = f"{nombre} - {_semana_iso(fecha)}"
    else:
        titulo = f"{nombre} · {fecha.isoformat()}"
    props = {
        "Registro": {"title": [{"text": {"content": titulo[:2000]}}]},
        "Fecha":    {"date": {"start": fecha.isoformat()}},
        "KPI":      {"relation": [{"id": kpi_id}]},
        "Valor":    {"number": valor},
    }
    if nota:
        props["Notas"] = {"rich_text": [{"text": {"content": nota[:2000]}}]}
    r = requests.post("https://api.notion.com/v1/pages", headers=NOTION_HEADERS,
                      json={"parent": {"database_id": READINGS_DB_ID}, "properties": props})
    if not r.ok:
        print(f"❌ Error creando lectura '{nombre}': {r.status_code} {r.text}")
    r.raise_for_status()


def valores_de_la_semana(grat, semana, es_lunes, domingo):
    """Qué se puede medir esta semana y qué no.

    Los 2 KPIs que salen de la plantilla semanal (checks, proyectos personales)
    solo se registran el LUNES: es el único día en que la página fija refleja
    una semana ya cerrada. Cualquier otro día, la página está a medias (los
    días futuros existen pero vacíos) — escribirlo sería un dato falso, no
    incompleto. Preferimos un hueco en la serie.

    Instagram no aparece aquí: pasó a ser 100% manual (ver docstring del
    módulo), no hay nada que este script pueda calcular.
    """
    escribir, omitir = [], []

    # Gratitud: fuente independiente (su propia DB), pero el VALOR es acumulado
    # a lo largo de la semana — igual que checks/proyectos, solo se cierra el
    # lunes. Escribirlo cualquier día "congelaba" para siempre el conteo del
    # primer día que corriera el script (bug real, detectado 2026-08-09: una
    # corrida de prueba en martes dejó Gratitud en 1/7 toda la semana, cuando
    # el cierre real fue 7/7).
    if es_lunes:
        escribir.append((CLAVE_GRATITUD, float(grat["dias"]), None))
    else:
        omitir.append((CLAVE_GRATITUD, "solo se registra el lunes, al cerrar la semana"))

    # Coaching: fuente independiente (Coaching Assessment [DB]), desacoplada
    # de la plantilla semanal igual que Gratitud — se cierra el lunes buscando
    # la fila que Javi ya rellenó con Date = domingo de la semana que se cierra.
    if not es_lunes:
        for clave, _ in CLAVES_COACHING:
            omitir.append((clave, "solo se registra el lunes, al cerrar la semana"))
    else:
        fila = obtener_coaching_semana(domingo)
        if fila is None:
            for clave, _ in CLAVES_COACHING:
                omitir.append((clave, "no se rellenó la autoevaluación de Coaching esa semana"))
        else:
            for clave, campo in CLAVES_COACHING:
                valor = fila.get(campo)
                if valor is None:
                    omitir.append((clave, f"dimensión «{campo}» sin puntuar esa semana"))
                else:
                    escribir.append((clave, float(valor), None))

    if not semana:
        for k in CLAVES_PLANTILLA:
            omitir.append((k, "no se encontró la página de la semana"))
        return escribir, omitir

    if not es_lunes:
        for k in CLAVES_PLANTILLA:
            omitir.append((k, "solo se registra el lunes, al cerrar la semana"))
        return escribir, omitir

    # KPI fusionado: % sobre TODOS los checks de la semana (personal + Facephi).
    dias = semana["dias"]
    ok  = sum(v["personal"][0] + v["facephi"][0] for v in dias.values())
    tot = sum(v["personal"][1] + v["facephi"][1] for v in dias.values())
    escribir.append((CLAVE_CHECKS, round(100 * ok / tot, 1) if tot else 0.0,
                     f"{ok}/{tot} checks (personal + Facephi)"))
    if REGISTRAR_PROYECTOS_PERSONALES:
        escribir.append((CLAVE_CLAUDE, float(semana["claude_dias"]), None))
    escribir.append((CLAVE_ENTRENAMIENTO, float(semana["entrenamiento_dias"]), None))
    return escribir, omitir


def sincronizar_readings(lunes, domingo, grat, semana, es_lunes):
    """Escribe las lecturas de la semana. Idempotente: no duplica si ya existen."""
    idx = kpi_index()
    ya  = readings_de_fecha(lunes)
    escribir, omitir = valores_de_la_semana(grat, semana, es_lunes, domingo)

    creadas, saltadas, sin_kpi = [], [], []
    for clave, valor, nota in escribir:
        kpi = idx.get(clave)
        if not kpi:
            sin_kpi.append(clave)
            continue
        if kpi["id"].replace("-", "") in ya:
            saltadas.append((clave, kpi["nombre"]))
            continue
        crear_reading(kpi["id"], kpi["nombre"], lunes, valor, nota, kpi["frecuencia"])
        creadas.append((clave, valor))
    return {"creadas": creadas, "saltadas": saltadas, "omitidas": omitir, "sin_kpi": sin_kpi}


def sincronizar_tareas_pendientes(lunes, es_lunes):
    """Semanal, igual que Gratitud/Checks/Proyectos/Entrenamientos — antes era
    snapshot DIARIO (dedup por hoy), pero Javi lo quiso alineado con el resto
    (2026-09-07): solo se calcula en el cierre del lunes, dedup por lunes."""
    idx = kpi_index()
    kpi = idx.get(CLAVE_TAREAS)
    if not kpi:
        return {"estado": "sin_kpi"}
    if not es_lunes:
        return {"estado": "no_lunes"}

    ya = readings_de_fecha(lunes)
    if kpi["id"].replace("-", "") in ya:
        return {"estado": "saltada"}

    total, abiertas, alta = contar_tareas_pendientes()
    nota = f"{abiertas} abiertas de {total} totales"
    crear_reading(kpi["id"], kpi["nombre"], lunes, float(alta), nota, kpi["frecuencia"])
    return {"estado": "creada", "total": total, "abiertas": abiertas, "alta": alta}


def series_por_kpi():
    """{kpi_id: [(fecha, valor), …] desc}. Una sola pasada por la DB."""
    series = {}
    for row in query_db(READINGS_DB_ID):
        props = row["properties"]
        f = (props.get("Fecha", {}).get("date") or {}).get("start")
        v = props.get("Valor", {}).get("number")
        if not f or v is None:
            continue
        for rel in props.get("KPI", {}).get("relation", []):
            series.setdefault(rel["id"].replace("-", ""), []).append(
                (datetime.fromisoformat(f[:10]).date(), v))
    for k in series:
        series[k].sort(reverse=True)
    return series

# ── Bloques Notion ──────────────────────────────────────────────────────────────

def _rt(content, bold=False):
    return {"type": "text", "text": {"content": content[:2000]},
            "annotations": {"bold": bold}}

def _h2(text):
    return {"object": "block", "type": "heading_2", "heading_2": {"rich_text": [_rt(text)]}}

def _h3(text):
    return {"object": "block", "type": "heading_3", "heading_3": {"rich_text": [_rt(text)]}}

def _p(text, bold=False):
    return {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [_rt(text, bold)]}}

def _bullet(text):
    return {"object": "block", "type": "bulleted_list_item",
            "bulleted_list_item": {"rich_text": [_rt(text)]}}

def _callout(text, emoji):
    return {"object": "block", "type": "callout",
            "callout": {"rich_text": [_rt(text)], "icon": {"type": "emoji", "emoji": emoji}}}


def bloques_serie(sync, series):
    """Estado actual de la serie temporal de cada KPI gestionado.

    Reporta el ESTADO (última lectura y tendencia), no solo lo que hizo esta
    ejecución: si la lectura ya existía, los números deben verse igualmente.
    Itera Dashboard Layout [DB], no un tuple hardcodeado: cualquier fila
    Activo aparece aquí, en su orden.
    """
    b = [_h2("🗂️ Serie temporal · KPI Readings")]

    # sincronizar_readings() trabaja por Clave (ancla de escritura); aquí solo
    # se usa kpi_index() para traducir ese resultado a kpi_id y dar nombres
    # legibles en los avisos — no para decidir qué se pinta (eso es Layout).
    idx = kpi_index()
    nuevas_ids = {idx[c]["id"].replace("-", "") for c, _ in sync["creadas"] if c in idx}

    filas = layout_rows()
    if not filas:
        b.append(_bullet("Sin filas activas en Dashboard Layout [DB]."))
    for fila in filas:
        nombre = fila["etiqueta"]
        serie = series.get(fila["kpi_id"], [])
        marca = "  ✳️ nueva" if fila["kpi_id"] in nuevas_ids else ""
        if not serie:
            b.append(_bullet(f"{nombre}: sin lecturas todavía"))
            continue
        if (date.today() - serie[0][0]).days > UMBRAL_OBSOLETO_DIAS:
            dias = (date.today() - serie[0][0]).days
            b.append(_bullet(f"{nombre}: sin dato esta semana  ·  última lectura "
                             f"{serie[0][1]:g} el {serie[0][0]:%d/%m} (hace {dias}d)"))
            continue
        fecha, valor = serie[0]
        n_hist = 16 if fila["tipo"] == "Gráfica completa" else 8
        chispa = sparkline([v for _, v in reversed(serie[-n_hist:])])
        if len(serie) > 1:
            d = valor - serie[1][1]
            flecha = "▲" if d > 0 else ("▼" if d < 0 else "=")
            b.append(_bullet(
                f"{nombre}: {chispa}  {valor:g} ({fecha:%d/%m})  ·  {flecha} {abs(d):g} vs "
                f"{serie[1][0]:%d/%m}  ·  {len(serie)} lecturas{marca}"))
        else:
            b.append(_bullet(f"{nombre}: {valor:g} ({fecha:%d/%m})  ·  primera lectura{marca}"))

    if sync["omitidas"]:
        legible = lambda c: idx[c]["nombre"] if c in idx else c
        b.append(_callout(
            "No medibles esta semana — se deja hueco en la serie en vez de un dato falso:\n"
            + "\n".join(f"• {legible(c)} — {motivo}" for c, motivo in sync["omitidas"]), "⚠️"))
    if sync["sin_kpi"]:
        b.append(_callout("Sin fila en KPIs [DB] (no se puede registrar): "
                          + ", ".join(sync["sin_kpi"]), "🔴"))
    return b


# Claves derivadas de la plantilla semanal (parse_semana_actual) que "Sistema
# Semanal" necesita mostrar cuando la Página Fija ya no es la de la semana
# reportada — ver _bloques_sistema_semanal_desde_series().
CLAVES_SISTEMA_SEMANAL = tuple(
    (clave, etiqueta) for clave, etiqueta in (
        (CLAVE_CHECKS,        "Checks (personal + Facephi)"),
        (CLAVE_CLAUDE,        "Proyectos personales"),
        (CLAVE_ENTRENAMIENTO, "Ejercicio (Días)"),
    ) if clave in CLAVES_PLANTILLA
)


def _bloques_sistema_semanal_desde_series(series):
    """Fallback de "Sistema Semanal" cuando la Página Fija YA NO corresponde
    a la semana que se está reportando (ver guard en build_blocks).

    En vez de re-parsear en vivo una página que ya es de otra semana —lo que
    pintaría las estadísticas en blanco de la semana nueva bajo la cabecera
    de la vieja—, usa la ÚLTIMA lectura que YA se persistió en KPI Readings
    para cada clave derivada de la plantilla. Es el mismo dato que
    sincronizar_readings() escribió al cerrar de verdad esa semana, así que
    pantalla y fuente de verdad quedan alineadas. kpi_index() solo traduce
    Clave → kpi_id/nombre, igual que en bloques_serie().
    """
    idx = kpi_index()
    b = []
    for clave, etiqueta in CLAVES_SISTEMA_SEMANAL:
        kpi = idx.get(clave)
        serie = series.get(kpi["id"].replace("-", ""), []) if kpi else []
        if not serie:
            b.append(_bullet(f"{etiqueta}: sin lectura registrada todavía"))
            continue
        fecha, valor = serie[0]
        b.append(_bullet(f"{etiqueta}: {valor:g}  ·  última lectura registrada ({fecha:%d/%m})"))
    return b


def build_blocks(lunes, domingo, grat, semana, sync, series):
    now = datetime.now()
    b = [_p(f"Actualizado automáticamente por kpis.py · {now:%Y-%m-%d %H:%M}  ·  "
            f"semana {lunes:%d/%m} – {domingo:%d/%m}")]

    # Instagram: sin sección dedicada — es 100% manual desde 2026-08-09 y ya
    # aparece, como cualquier otro KPI con Clave, en la tarjeta del panel y en
    # "Serie temporal" más abajo (bloques_serie), sin código específico.

    # KPI 2 — Gratitud
    b.append(_h2("🙏 Diario de Gratitud · Mental"))
    n = grat["dias"]
    b.append(_callout(f"{n}/7 días con entrada esta semana (objetivo ≥ {META_GRATITUD})",
                      "🟢" if n >= META_GRATITUD else ("🟡" if n > 0 else "🔴")))
    b.append(_bullet(f"Histórico acumulado: {grat['total_historico']} entradas"))

    # KPIs 3 y 4 — plantilla semanal
    b.append(_h2("✅ Sistema Semanal · Internal"))
    if not semana:
        b.append(_callout("No se encontró ninguna sección \"Semana …\" en la página de "
                          "Planificación Semanal.", "🔴"))
        return b + bloques_serie(sync, series)

    # Guard contra re-parseo ciego de una Página Fija que ya avanzó de semana.
    # parse_semana_actual() SIEMPRE lee la página en vivo, sin comprobar si esa
    # página en vivo es la semana que se está reportando (`lunes`/`domingo`).
    # Si para cuando se dispara este render la página ya se reseteó a la
    # semana siguiente (p. ej. un `dash-update` por un motivo no relacionado —
    # backfill de un KPI nuevo— llega DESPUÉS de un `week open`), un uso
    # directo de `semana` pintaría las estadísticas en blanco de la semana
    # NUEVA bajo la cabecera de la semana ANTERIOR que se suponía se estaba
    # reportando. Reproducido en vivo 2026-09-07: un backfill de Entrenamientos
    # disparó dash-update tras un week open y pisó el detalle bueno de W36 con
    # el "4/77 checks" en blanco de W37 (reparado a mano esa vez).
    # `cierre_repetido` en main() solo cubre el caso estrecho de "nada nuevo
    # entre las 4 claves semanales"; esto cubre el caso general comparando la
    # semana ISO del título en vivo contra la semana de referencia.
    semana_iso_esperada = _semana_iso(lunes)
    if semana_iso_esperada not in semana["titulo"]:
        b.append(_callout(
            f"La Página Fija ya no es de la semana reportada ({semana_iso_esperada}) — "
            f"título actual: «{semana['titulo']}». Probablemente ya se abrió la semana "
            "siguiente (`week open`). Se muestran las últimas lecturas ya registradas en "
            "KPI Readings en vez de re-parsear la página en vivo, para no pisar el detalle "
            "bueno con las estadísticas en blanco de la semana nueva.", "⚠️"))
        b.extend(_bloques_sistema_semanal_desde_series(series))
        return b + bloques_serie(sync, series)

    dias = semana["dias"]
    presentes = len(dias)
    per_ok  = sum(v["personal"][0] for v in dias.values())
    per_tot = sum(v["personal"][1] for v in dias.values())
    fac_ok  = sum(v["facephi"][0]  for v in dias.values())
    fac_tot = sum(v["facephi"][1]  for v in dias.values())
    dias_completos = sum(1 for v in dias.values()
                         if v["personal"][1] and v["personal"][0] == v["personal"][1])

    pct = lambda ok, tot: round(100 * ok / tot) if tot else 0
    b.append(_callout(
        f"Bloque personal: {per_ok}/{per_tot} checks ({pct(per_ok, per_tot)}%)  ·  "
        f"{dias_completos} días completos (objetivo ≥ {META_CHECKS})",
        "🟢" if dias_completos >= META_CHECKS else ("🟡" if dias_completos else "🔴")))
    b.append(_callout(
        f"Bloque Facephi: {fac_ok}/{fac_tot} checks ({pct(fac_ok, fac_tot)}%)",
        "🟢" if pct(fac_ok, fac_tot) >= 70 else ("🟡" if fac_ok else "🔴")))

    # KPI Claude
    if REGISTRAR_PROYECTOS_PERSONALES:
        c = semana["claude_dias"]
        b.append(_callout(f"{c}/7 días con trabajo en proyectos personales "
                          f"(objetivo ≥ {META_CLAUDE})",
                          "🟢" if c >= META_CLAUDE else ("🟡" if c else "🔴")))

    # Aviso de integridad: si faltan días, el porcentaje no es comparable.
    if presentes < 7:
        b.append(_callout(
            f"Solo {presentes}/7 días presentes en «{semana['titulo']}» — los días "
            f"borrados no se pueden contar. Para que la métrica sea fiable, conserva "
            f"la semana completa hasta el lunes.", "⚠️"))
    b.append(_bullet("Días presentes: " + (", ".join(d for d in DIAS if d in dias) or "ninguno")))
    return b + bloques_serie(sync, series)

# ── Panel de tarjetas (lo primero que se ve al abrir la página) ─────────────────

FIRMA_TARJETAS = "Panel actualizado por kpis.py"


def sparkline(valores):
    """Serie como barras de texto. Funciona en plan free: no son imágenes."""
    if not valores:
        return ""
    barras = "▁▂▃▄▅▆▇█"
    lo, hi = min(valores), max(valores)
    if hi == lo:
        return barras[3] * len(valores)
    return "".join(barras[min(7, int((v - lo) / (hi - lo) * 7.999))] for v in valores)


def _tarjeta(etiqueta, emoji, texto, color):
    return {"object": "block", "type": "callout", "callout": {
        "rich_text": [_rt(texto)],
        "icon": {"type": "emoji", "emoji": emoji},
        "color": color,
    }}


MAX_POR_FILA = 3   # con 4+ columnas Notion parte las palabras y apila el sparkline


def _repartir_en_filas(columnas):
    """Trocea en filas de MAX_POR_FILA. Un column_list exige >= 2 columnas,
    así que si la última fila se queda con una sola, se reequilibra."""
    filas = [columnas[i:i + MAX_POR_FILA] for i in range(0, len(columnas), MAX_POR_FILA)]
    if len(filas) > 1 and len(filas[-1]) == 1:
        filas[-1].insert(0, filas[-2].pop())
    return filas


def _columna_tarjeta(fila, series):
    etiqueta, emoji, sufijo = fila["etiqueta"], fila["icono"], fila["sufijo"]
    serie = series.get(fila["kpi_id"], [])

    if not serie:
        texto = f"{etiqueta}\n—\nsin datos"
        color = "gray_background"
    elif (date.today() - serie[0][0]).days > UMBRAL_OBSOLETO_DIAS:
        # Dato real pero viejo (KPI manual sin actualizar) — no lo pintamos
        # como si fuera de esta semana. Mejor "sin dato" honesto que un
        # número desactualizado con pinta de actual.
        dias = (date.today() - serie[0][0]).days
        texto = f"{etiqueta}\nsin dato esta semana\núltima: {serie[0][1]:g}{sufijo} hace {dias}d"
        color = "gray_background"
    else:
        fecha, valor = serie[0]

        if fila["menor_es_mejor"]:
            # "Menor es mejor" compara contra la lectura anterior, no un
            # umbral absoluto — sin una previa no hay base de juicio.
            ok = (valor < serie[1][1]) if len(serie) > 1 else None
        elif fila["meta"] is not None:
            ok = valor >= fila["meta"]
        else:
            ok = None   # sin Meta ni "menor es mejor" → solo mostrar el dato, sin juicio
        color = "gray_background" if ok is None else (
            "green_background" if ok else "red_background")

        if fila["tipo"] == "Valor fijo":
            # Sin sparkline ni delta: para KPIs infrecuentes, la tendencia
            # semana a semana es ruido, no señal.
            texto = f"{etiqueta}\n{valor:g}{sufijo}\núltima lectura · {fecha:%d/%m}"
        else:
            cronologica = [v for _, v in reversed(serie[-8:])]
            chispa = sparkline(cronologica)
            if len(serie) > 1:
                d = valor - serie[1][1]
                flecha = "▲" if d > 0 else ("▼" if d < 0 else "=")
                delta = f"{flecha} {abs(d):g}"
            else:
                delta = "1ª lectura"
            texto = f"{etiqueta}\n{valor:g}{sufijo}\n{chispa}\n{delta} · {fecha:%d/%m}"

    return {"object": "block", "type": "column",
            "column": {"children": [_tarjeta(etiqueta, emoji, texto, color)]}}


def construir_tarjetas(series):
    """Una tarjeta por fila Activo de Dashboard Layout [DB], en el orden y con
    el tipo (Tarjeta / Valor fijo) que Javi haya configurado en Notion.

    Las filas con el mismo `Grupo` (p. ej. "Coaching") no se intercalan con
    el resto por Orden: se agrupan en su propio bloque de filas, con un
    heading_3 delante, para que una familia de KPIs relacionados quede junta
    visualmente en vez de repartida entre bloques de 3 sin relación entre sí.
    write_tarjetas() necesita reconocer heading_3 como parte del panel
    gestionado para poder borrarlo y regenerarlo (ver ahí)."""
    sueltas, grupos, orden_grupos = [], {}, []
    for fila in layout_rows():
        g = fila["grupo"]
        if not g:
            sueltas.append(fila)
            continue
        if g not in grupos:
            grupos[g] = []
            orden_grupos.append(g)
        grupos[g].append(fila)

    def filas_de(lista):
        columnas = [_columna_tarjeta(f, series) for f in lista]
        return [{"object": "block", "type": "column_list", "column_list": {"children": fila}}
                for fila in _repartir_en_filas(columnas)]

    bloques = filas_de(sueltas)
    for g in orden_grupos:
        bloques.append(_h3(f"🎯 {g}"))
        bloques.extend(filas_de(grupos[g]))
    bloques.append(_p(f"{FIRMA_TARJETAS} · {datetime.now():%Y-%m-%d %H:%M}"))
    return bloques


def write_tarjetas(bloques):
    """Reemplaza el panel y lo deja arriba del todo. Idempotente.

    El panel gestionado es el párrafo de firma más todo lo que hay justo
    delante: column_list (filas de tarjetas) y heading_3 (encabezados de
    Grupo, ver construir_tarjetas). La firma hace de ancla y de sello de
    frescura.
    """
    hijos = list_block_children(DASHBOARD_PAGE_ID)
    PANEL_TIPOS = ("column_list", "heading_3")

    for i, b in enumerate(hijos):
        if b["type"] == "paragraph" and FIRMA_TARJETAS in plain(b, "paragraph"):
            requests.delete(f"https://api.notion.com/v1/blocks/{b['id']}",
                            headers=NOTION_HEADERS).raise_for_status()
            # El panel puede ocupar varias filas y varios grupos: borra todo
            # bloque consecutivo del panel justo antes de la firma, no solo
            # el último.
            borradas, j = 0, i - 1
            while j >= 0 and hijos[j]["type"] in PANEL_TIPOS:
                requests.delete(f"https://api.notion.com/v1/blocks/{hijos[j]['id']}",
                                headers=NOTION_HEADERS).raise_for_status()
                borradas += 1
                j -= 1
            print(f"♻️  Panel anterior eliminado ({borradas} bloque(s)).")
            break

    ancla = list_block_children(DASHBOARD_PAGE_ID)[0]["id"]   # tras la cita de intro
    r = requests.patch(f"https://api.notion.com/v1/blocks/{DASHBOARD_PAGE_ID}/children",
                       headers=NOTION_HEADERS,
                       json={"children": bloques, "after": ancla})
    if not r.ok:
        print(f"❌ Error escribiendo el panel: {r.status_code} {r.text}")
    r.raise_for_status()
    print("✨ Panel de tarjetas publicado arriba del dashboard.")

# ── Escritura idempotente en el dashboard ───────────────────────────────────────

def find_managed_toggle():
    """Localiza el bloque gestionado en el dashboard.

    Ancla primaria: el título. Ancla secundaria: la FIRMA que el propio script
    escribe en su primer párrafo — sobrevive a que se renombre o se convierta el
    título en un enlace, que es justo lo que pasó el 31/07/2026.
    """
    for b in list_block_children(DASHBOARD_PAGE_ID):
        if b["type"] != "toggle":
            continue
        if SENTINEL in plain(b, "toggle"):
            return b["id"]
        if b.get("has_children"):
            for hijo in list_block_children(b["id"])[:3]:
                if hijo["type"] == "paragraph" and FIRMA in plain(hijo, "paragraph"):
                    return b["id"]
    return None


def write_section(blocks):
    toggle_id = find_managed_toggle()

    if toggle_id:
        for hijo in list_block_children(toggle_id):
            requests.delete(f"https://api.notion.com/v1/blocks/{hijo['id']}",
                            headers=NOTION_HEADERS).raise_for_status()
        r = requests.patch(f"https://api.notion.com/v1/blocks/{toggle_id}/children",
                           headers=NOTION_HEADERS, json={"children": blocks})
        accion = f"actualizado (toggle {toggle_id})"
    else:
        toggle = {"object": "block", "type": "toggle",
                  "toggle": {"rich_text": [_rt(SENTINEL)], "children": blocks}}
        r = requests.patch(f"https://api.notion.com/v1/blocks/{DASHBOARD_PAGE_ID}/children",
                           headers=NOTION_HEADERS, json={"children": [toggle]})
        accion = "creado (nuevo toggle)"
    if not r.ok:
        print(f"❌ Notion write error {r.status_code}: {r.text}")
    r.raise_for_status()
    print(f"♻️  Bloque '{SENTINEL}' {accion}.")

# ── Main ────────────────────────────────────────────────────────────────────────

def main():
    if "--reset-semana" in sys.argv:
        print("🧹 Reset explícito de la Página Fija desde la Plantilla…")
        resetear_semana_desde_plantilla()
        return

    write = "--write" in sys.argv
    lunes, domingo = semana_referencia()
    es_lunes = date.today().weekday() == 0

    print("=" * 55)
    print(f"📈 2nd Brain — KPIs Personales — semana {lunes:%d/%m/%Y} – {domingo:%d/%m/%Y}")
    print("=" * 55)

    grat   = kpi_gratitud(lunes, domingo)
    semana = parse_semana_actual()

    print(f"🙏 Gratitud: {grat['dias']}/7 días esta semana  ·  {grat['total_historico']} entradas históricas")

    if not semana:
        print("✅ Sistema semanal: ⚠️  no se encontró la página de la semana")
    else:
        dias = semana["dias"]
        per_ok  = sum(v["personal"][0] for v in dias.values())
        per_tot = sum(v["personal"][1] for v in dias.values())
        fac_ok  = sum(v["facephi"][0]  for v in dias.values())
        fac_tot = sum(v["facephi"][1]  for v in dias.values())
        print(f"✅ «{semana['titulo']}» — {len(dias)}/7 días con contenido")
        print(f"   personal: {per_ok}/{per_tot}  ·  facephi: {fac_ok}/{fac_tot}  ·  "
              f"claude: {semana['claude_dias']}/7")
        if not es_lunes:
            print("   ℹ️  hoy no es lunes: es una foto a medias, no se registrará como lectura final")

    if not write:
        print("\nℹ️  Modo lectura. Usa --write para publicar en el dashboard.")
        return

    print("\n🗂️  Sincronizando KPI Readings…")
    sync = sincronizar_readings(lunes, domingo, grat, semana, es_lunes)
    for clave, valor in sync["creadas"]:
        print(f"   ✅ lectura creada — {clave}: {valor:g}")
    for clave, nombre in sync["saltadas"]:
        print(f"   ⏭️  ya existía — {nombre}")
    for clave, motivo in sync["omitidas"]:
        print(f"   ⚠️  omitida — {clave} ({motivo})")
    for clave in sync["sin_kpi"]:
        print(f"   ❌ sin fila en KPIs [DB] — {clave}")

    tareas = sincronizar_tareas_pendientes(lunes, es_lunes)
    if tareas["estado"] == "creada":
        print(f"   ✅ lectura creada — tareas_pendientes: {tareas['alta']:g} alta prioridad "
              f"({tareas['abiertas']} abiertas de {tareas['total']} totales)")
    elif tareas["estado"] == "saltada":
        print("   ⏭️  ya existía — tareas_pendientes")
    elif tareas["estado"] == "sin_kpi":
        print("   ❌ sin fila en KPIs [DB] — tareas_pendientes")
    elif tareas["estado"] == "no_lunes":
        print("   ⚠️  omitida — tareas_pendientes (solo se registra el lunes, al cerrar la semana)")

    # Guarda contra un --write tardío el mismo lunes (cron retrasado por
    # GitHub Actions — visto 2 lunes seguidos, ver memoria) que aterriza
    # DESPUÉS de que Javi ya haya cerrado y reseteado a mano: si las 3
    # lecturas semanales ya existían y ninguna es nueva en esta pasada, el
    # cierre de hoy YA se hizo. Repetir el render leería parse_semana_actual()
    # sobre la Página Fija ya reseteada (semana en blanco) y pisaría el
    # detalle bueno del dashboard con datos de la semana equivocada — aunque
    # sync ya haya evitado duplicar la LECTURA, el RENDER seguía siendo ciego
    # a eso. Las tarjetas leen la serie histórica, no la página en vivo, así
    # que no tienen este problema y SÍ se repintan: hasta dic-2026 se saltaban
    # «por simplicidad, nada cambió desde la última escritura buena», pero eso
    # es falso para los KPIs manuales — Instagram entra siempre DESPUÉS del
    # cierre, y su tarjeta se quedaba una semana atrasada.
    claves_semanales = {CLAVE_GRATITUD, *CLAVES_PLANTILLA,
                        *(clave for clave, _ in CLAVES_COACHING)}
    nuevas_esta_vez = {clave for clave, _ in sync["creadas"]}
    saltadas_esta_vez = {clave for clave, _ in sync["saltadas"]}
    cierre_repetido = (es_lunes and (claves_semanales & saltadas_esta_vez)
                       and not (claves_semanales & nuevas_esta_vez))

    if cierre_repetido:
        print("\n⏭️  El cierre de esta semana ya se había hecho — no se repinta el "
              "detalle (evita pisarlo con una lectura tardía sobre la Página Fija "
              "ya reseteada).")
        print("📊 Repintando solo las tarjetas (leen la serie: recogen lo manual, p. ej. Instagram)…")
        write_tarjetas(construir_tarjetas(series_por_kpi()))
        print(f"🔗 https://app.notion.com/p/{DASHBOARD_PAGE_ID}")
    else:
        print("\n📊 Escribiendo en el dashboard…")
        series = series_por_kpi()            # una sola pasada, compartida por tarjetas y detalle
        write_tarjetas(construir_tarjetas(series))
        write_section(build_blocks(lunes, domingo, grat, semana, sync, series))
        print(f"🔗 https://app.notion.com/p/{DASHBOARD_PAGE_ID}")

    # Archivo: incondicional cada lunes, nunca destructivo (solo crea). Es la
    # red de seguridad antes de cualquier corrección o del reset posterior —
    # que YA NO es automático (ver --reset-semana): así Javi tiene margen para
    # revisar/corregir el cierre antes de que se borre nada de la Página Fija.
    # `--no-archivo` lo usa brain.py en `dash update`: repintar el dashboard no
    # es cerrar la semana, y el archivo lo dispara explícitamente `week close`.
    if es_lunes and "--no-archivo" not in sys.argv:
        print("\n🗄️  Archivando la semana bajo # Histórico…")
        archivar_semana(lunes)


if __name__ == "__main__":
    main()
