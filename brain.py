"""
2nd Brain — CLI unificado de modos (sin IA)

Un solo punto de entrada para los dos rituales del sistema:

    python brain.py week status     # foto de la semana + preflight de cierre
    python brain.py week fix        # checklist accionable de lo que falta
    python brain.py week close      # lecturas + dashboard + archivo
    python brain.py week brief      # «Foco de la semana» en la Página Fija
    python brain.py week open       # reset + renombrado de la Página Fija
    python brain.py dash status     # qué se pintaría, sin tocar Notion
    python brain.py dash update     # repinta las dos secciones del dashboard

No duplica lógica: orquesta `kpis.py` y `linter.py`, que siguen siendo
ejecutables por separado exactamente igual que antes.

Orden del ritual semanal (lunes):
    week status  →  week fix  →  week close  →  week open

`close` es idempotente (kpis.py ya se protege de cierres repetidos y
`archivar_semana` no duplica). `open` es el ÚNICO destructivo: se niega a
correr si la semana anterior no está archivada, salvo `--force`.
"""

import sys
from datetime import date, timedelta

try:
    # `brief` va PRIMERO a propósito: carga .env (si existe) antes de que kpis
    # lea NOTION_TOKEN del entorno al importarse. Ver brief._cargar_env.
    import brief
    import kpis
except KeyError:
    sys.exit("❌ Falta la variable de entorno NOTION_TOKEN.\n"
             "   Local:  export NOTION_TOKEN=secret_...  (o un .env en la raíz)\n"
             "   CI:     ya está como secret del repo.")

# La retro semanal (Coaching Assessment [DB]): el código NO la escribe nunca —
# solo comprueba si existe la entrada de la semana, porque una reflexión
# redactada por una máquina no es una reflexión. El ID lo tiene kpis.py, que es
# quien lee sus puntuaciones; aquí no se duplica.
RETRO_DB_ID = kpis.COACHING_DB_ID

BLOQUE = "─" * 60


def _url(page_id):
    return f"https://app.notion.com/p/{page_id.replace('-', '')}"


def _lunes_anterior(today=None):
    """Lunes de la semana YA CERRADA, mirando desde cualquier día. Distinto de
    kpis.semana_referencia(), que solo mira atrás si hoy es lunes."""
    today = today or date.today()
    return today - timedelta(days=today.weekday()) - timedelta(days=7)


def _entrada_retro(lunes, domingo):
    """¿Hay entrada de retro para la semana? (None si la DB no es accesible.)

    Defensivo a propósito: esta DB la renombra y remodela Javi a mano, así que
    el chequeo no puede tumbar el resto del diagnóstico. Busca cualquier
    propiedad de tipo date en la fila, sin depender del nombre del campo.
    """
    try:
        filas = kpis.query_db(RETRO_DB_ID)
    except Exception:
        return None
    for row in filas:
        for prop in row["properties"].values():
            if prop.get("type") != "date":
                continue
            fecha = (prop.get("date") or {}).get("start")
            if not fecha:
                continue
            d = kpis.datetime.fromisoformat(fecha[:10]).date()
            if lunes <= d <= domingo:
                return True
    return False


def _tiene_checks(semana, dia):
    """¿Ese día tiene algún to_do? Un día sin nada NO aparece en semana['dias']
    (parse_semana_actual solo devuelve los heading_2 con hijos), así que
    'ausente' y 'vacío' son el mismo caso y hay que tratarlos igual."""
    v = semana["dias"].get(dia)
    return bool(v and (v["personal"][1] or v["facephi"][1]))


# ── Diagnóstico: una sola pasada, dos renderizados (status y fix) ──────────────

def diagnostico():
    lunes, domingo = kpis.semana_referencia()
    es_lunes = date.today().weekday() == 0

    grat = kpis.kpi_gratitud(lunes, domingo)
    semana = kpis.parse_semana_actual()

    huecos = []      # lo que falta y se puede rellenar → alimenta `week fix`
    avisos = []      # contexto, no accionable

    if grat["dias"] < kpis.META_GRATITUD:
        huecos.append({
            "que": f"Gratitud: {grat['dias']}/{kpis.META_GRATITUD} días (meta semanal)",
            "donde": "Diario de Gratitud [DB]",
            "url": _url(kpis.GRATITUD_DB_ID),
            "como": f"Añade {kpis.META_GRATITUD - grat['dias']} entrada(s) con Fecha "
                    f"dentro de {lunes:%d/%m}–{domingo:%d/%m}.",
        })

    dias_vacios = []
    if not semana:
        huecos.append({
            "que": "No se encontró la Página Fija de la semana",
            "donde": "Planificación Semanal (Current Week)",
            "url": _url(kpis.PLANNING_PAGE_ID),
            "como": "Comprueba que los días son heading_2 con toggle y los to_do van dentro.",
        })
    else:
        # Un día "vacío" es tanto el que no tiene to_do como el que ni siquiera
        # aparece en la página (parse_semana_actual solo devuelve los heading_2
        # con hijos, así que un día sin nada NO está en el dict).
        # Solo cuentan los días ya transcurridos: en mitad de semana, los días
        # futuros están vacíos por definición y avisar de ellos es ruido.
        transcurridos = kpis.DIAS if es_lunes else kpis.DIAS[:date.today().weekday() + 1]
        dias_vacios = [d for d in transcurridos if not _tiene_checks(semana, d)]
        if dias_vacios:
            huecos.append({
                "que": f"{len(dias_vacios)} día(s) sin ningún check: {', '.join(dias_vacios)}",
                "donde": semana["titulo"],
                "url": _url(kpis.PLANNING_PAGE_ID),
                "como": "Rellena o marca los días que sí hiciste antes de cerrar.",
            })
        if kpis.REGISTRAR_PROYECTOS_PERSONALES and semana["claude_dias"] < kpis.META_CLAUDE:
            avisos.append(f"Proyectos personales: {semana['claude_dias']}/{kpis.META_CLAUDE} "
                          f"días (por debajo de la meta — dato, no error)")

    retro = _entrada_retro(lunes, domingo)
    if retro is False:
        huecos.append({
            "que": "Retro semanal sin escribir",
            "donde": "Coaching Assessment [DB]",
            "url": _url(RETRO_DB_ID),
            "como": "Escríbela tú: el sistema no la redacta. Es el único hueco que no se automatiza.",
        })
    elif retro is None:
        avisos.append("Retro semanal: no se pudo consultar la DB (¿sin acceso la integración?)")

    # Preflight de cierre: qué lecturas entrarían hoy. La regla de cada KPI NO
    # se reimplementa aquí — se le pregunta a kpis.valores_de_la_semana(), que
    # es quien decide en el cierre de verdad. Tenerla duplicada hizo que este
    # informe mintiera sobre Gratitud: decía «se creará» cualquier día, cuando
    # kpis.py ya la omitía fuera de lunes desde agosto. Un preflight que no
    # usa el código del cierre no es un preflight.
    idx = kpis.kpi_index()
    ya = kpis.readings_de_fecha(lunes)
    escribir, omitir = kpis.valores_de_la_semana(grat, semana, es_lunes, domingo)

    def _ya_resuelta(clave):
        """Estado que no depende de la regla del KPI: sin fila en KPIs [DB], o
        lectura ya registrada. None si hay que mirar la regla."""
        info = idx.get(clave)
        if not info:
            return "❌ sin fila en KPIs [DB]"
        if info["id"].replace("-", "") in ya:
            return "⏭️  ya registrada esta semana"
        return None

    lecturas = [(clave, _ya_resuelta(clave) or "✅ se creará al cerrar")
                for clave, _valor, _nota in escribir]
    lecturas += [(clave, _ya_resuelta(clave) or f"⏸️  {motivo}")
                 for clave, motivo in omitir]
    # Tareas pendientes no pasa por valores_de_la_semana: tiene su propia vía
    # (sincronizar_tareas_pendientes), con la misma regla de solo-lunes.
    lecturas.append((kpis.CLAVE_TAREAS, _ya_resuelta(kpis.CLAVE_TAREAS) or
                     ("✅ se creará al cerrar" if es_lunes else
                      "⏸️  solo se registra el lunes, al cerrar la semana")))

    archivada = kpis.existe_archivo(kpis._titulo_archivo(lunes))

    return {
        "lunes": lunes, "domingo": domingo, "es_lunes": es_lunes,
        "grat": grat, "semana": semana, "dias_vacios": dias_vacios,
        "huecos": huecos, "avisos": avisos,
        "lecturas": lecturas, "archivada": archivada,
        "cerrada": all(e.startswith("⏭️") for _, e in lecturas),
    }


def _cabecera(d, titulo):
    print(BLOQUE)
    print(f"{titulo} — semana {d['lunes']:%d/%m/%Y} – {d['domingo']:%d/%m/%Y}"
          f"  ({kpis._semana_iso(d['lunes'])})")
    print(BLOQUE)


def week_status():
    d = diagnostico()
    _cabecera(d, "📅 2nd Brain — Estado de la semana")

    g = d["grat"]
    marca = "✅" if g["dias"] >= kpis.META_GRATITUD else "⚠️ "
    print(f"{marca} Gratitud            {g['dias']}/{kpis.META_GRATITUD} días "
          f"({g['total_historico']} entradas históricas)")

    if d["semana"]:
        s = d["semana"]
        per_ok = sum(v["personal"][0] for v in s["dias"].values())
        per_tot = sum(v["personal"][1] for v in s["dias"].values())
        fac_ok = sum(v["facephi"][0] for v in s["dias"].values())
        fac_tot = sum(v["facephi"][1] for v in s["dias"].values())
        con_contenido = sum(1 for dia in kpis.DIAS if _tiene_checks(s, dia))
        marca = "✅" if con_contenido == 7 else "⚠️ "
        print(f"{marca} Página Fija         {con_contenido}/7 días con contenido — «{s['titulo']}»")
        detalle = (f"   · personal {per_ok}/{per_tot}   · facephi {fac_ok}/{fac_tot}   "
                   f"· entrenamientos {s['entrenamiento_dias']}/7")
        if kpis.REGISTRAR_PROYECTOS_PERSONALES:
            detalle += f"   · proyectos personales {s['claude_dias']}/7"
        print(detalle)
    else:
        print("❌ Página Fija         no encontrada")

    print(f"\n🗄️  Archivo de la semana: {'✅ ya archivada' if d['archivada'] else '⏳ pendiente (lo hace `week close`)'}")
    print("\n📊 Lecturas que entrarían al cerrar:")
    for clave, estado in d["lecturas"]:
        print(f"   {estado:<48} {clave}")

    if d["avisos"]:
        print("\nℹ️  Contexto:")
        for a in d["avisos"]:
            print(f"   · {a}")

    print()
    if d["cerrada"]:
        print("✅ Esta semana YA está cerrada. El siguiente paso es `week open`.")
    elif d["huecos"]:
        print(f"⚠️  {len(d['huecos'])} hueco(s) antes de cerrar. Ejecuta `brain.py week fix` para verlos.")
    else:
        print("✅ Sin huecos. Lista para `week close`.")
    return 0


def week_fix():
    d = diagnostico()
    _cabecera(d, "🩹 2nd Brain — Qué falta antes de cerrar")

    if not d["huecos"]:
        print("✅ Nada que corregir. Puedes cerrar con `brain.py week close`.\n")
        return 0

    print("Este modo NO escribe en Notion: te dice exactamente qué falta y dónde.\n"
          "Los datos de la semana los pones tú — inventarlos rompería la serie.\n")
    for i, h in enumerate(d["huecos"], 1):
        print(f"{i}. {h['que']}")
        print(f"   dónde  {h['donde']}")
        print(f"   cómo   {h['como']}")
        print(f"   link   {h['url']}\n")
    print("Cuando esté, vuelve a pasar `brain.py week status` y luego `week close`.")
    return 1        # exit≠0: hay trabajo pendiente (útil si algún día se encadena)


def _correr(modulo, *flags):
    """Ejecuta el main() de kpis/linter con los flags dados. Comparten el patrón
    de leer sys.argv directamente; se lo sustituimos y lo restauramos."""
    guardado = sys.argv
    sys.argv = [modulo.__file__, *flags]
    try:
        modulo.main()
    finally:
        sys.argv = guardado


def week_close():
    # Solo en lunes. Fuera de lunes, kpis.semana_referencia() apunta a la semana
    # EN CURSO: el cierre no registraría ninguna lectura (todas son de solo
    # lunes) y archivar_semana() guardaría la Página Fija —que todavía es la
    # semana anterior— con el nombre de la semana en curso. Ese nombre ya
    # ocupado impediría después archivar la semana de verdad, porque
    # existe_archivo() lo encontraría. Hasta dic-2026 no pasaba porque solo se
    # cerraba a mano y en lunes; con una tarea programada que puede correr un
    # martes (app cerrada el lunes), deja de ser teórico. El cron de GitHub
    # cierra cada lunes: es la red si el cierre a mano no se hizo.
    if date.today().weekday() != 0:
        print("🛑 `week close` solo funciona en lunes. Hoy cerraría la semana en curso "
              "en vez de la pasada y archivaría la Página Fija con el nombre equivocado.")
        print("   El cron de GitHub cierra cada lunes; si ni eso corrió, es un cierre "
              "a mano: no lo fuerces.")
        return 1
    d = diagnostico()
    if d["huecos"]:
        print(f"⚠️  Cerrando con {len(d['huecos'])} hueco(s) sin resolver "
              f"(`week fix` los lista). El cierre continúa: registra lo que hay.\n")
    # El archivo va PRIMERO: es la red de seguridad antes de tocar nada.
    # `archivar_semana` no duplica.
    print("🗄️  Archivando la semana bajo # Histórico …")
    kpis.archivar_semana(d["lunes"])
    print()
    dash_update()
    print("\n✅ Semana cerrada. Revisa el dashboard y, cuando estés conforme, "
          "abre la nueva con `brain.py week open`.")
    return 0


def week_retry():
    """Completa las lecturas que el cierre dejó fuera por llegar antes que el
    dato — en la práctica, hoy: el Coaching.

    Caso real dos semanas seguidas (W41 y W42): el cron cierra el lunes por la
    mañana, Javi rellena la autoevaluación después, y esas 6 lecturas se
    quedaban sin registrar para siempre — el cierre no reintenta, y un
    `week close` posterior ya apunta a la semana en curso, no a la cerrada.

    Solo recupera KPIs cuya fuente es FECHADA e INMUTABLE (la fila de Coaching
    Assessment con Date = domingo), nunca los que se calculan sobre la Página
    Fija en vivo: esa página ya es de otra semana y daría un dato falso. Por lo
    mismo repinta solo las TARJETAS —que leen la serie histórica— y no el
    detalle «Sistema Semanal», que se re-parsea de la página.
    """
    lunes = _lunes_anterior()
    domingo = lunes + timedelta(days=6)
    print(BLOQUE)
    print(f"🔁 2nd Brain — Recuperar lecturas pendientes — semana "
          f"{lunes:%d/%m/%Y} – {domingo:%d/%m/%Y}  ({kpis._semana_iso(lunes)})")
    print(BLOQUE)

    fila = kpis.obtener_coaching_semana(domingo)
    if fila is None:
        print(f"⏳ La autoevaluación de Coaching con Date = {domingo:%d/%m} sigue sin "
              "rellenar — nada que recuperar.")
        print(f"   {_url(RETRO_DB_ID)}")
        return 1

    idx = kpis.kpi_index()
    ya = kpis.readings_de_fecha(lunes)
    creadas = 0
    for clave, campo in kpis.CLAVES_COACHING:
        kpi = idx.get(clave)
        if not kpi:
            print(f"   ❌ sin fila en KPIs [DB] — {clave}")
            continue
        if kpi["id"].replace("-", "") in ya:
            print(f"   ⏭️  ya registrada — {kpi['nombre']}")
            continue
        valor = fila.get(campo)
        if valor is None:
            print(f"   ⚠️  dimensión «{campo}» sin puntuar esa semana — {clave}")
            continue
        kpis.crear_reading(kpi["id"], kpi["nombre"], lunes, float(valor),
                           None, kpi["frecuencia"])
        print(f"   ✅ lectura creada — {clave}: {valor:g}")
        creadas += 1

    if not creadas:
        print("\n✅ No faltaba ninguna lectura de Coaching.")
        return 0

    print(f"\n📊 Repintando las tarjetas del dashboard ({creadas} lectura(s) nueva(s))…")
    kpis.write_tarjetas(kpis.construir_tarjetas(kpis.series_por_kpi()))
    print(f"🔗 https://app.notion.com/p/{kpis.DASHBOARD_PAGE_ID}")
    return 0


def week_brief(dry_run=False, con_modelo=False, force=False):
    """Pinta «Foco de la semana» en la Página Fija: 3 tareas del backlog con el
    objetivo propuesto en una línea. Toda la lógica vive en brief.py."""
    return brief.generar(dry_run=dry_run, con_modelo=con_modelo, force=force)


def _titulo_pagina_fija():
    """Título de la Página Fija, p. ej. «Planificación Semanal (Current Week 7DIC ·
    W50-2026)». Lo pone el propio reset, así que dice qué semana tiene abierta
    la página. Más fiable que el heading interno, que Javi a veces edita."""
    r = kpis.requests.get(f"https://api.notion.com/v1/pages/{kpis.PLANNING_PAGE_ID}",
                          headers=kpis.NOTION_HEADERS)
    r.raise_for_status()
    return "".join(t.get("plain_text", "") for t in r.json()["properties"]["title"]["title"])


def week_open(force=False):
    # Idempotente: si la página ya es de la semana en curso, no se resetea otra
    # vez. Sin esto, un segundo `week open` el mismo día (la tarea programada
    # disparándose tarde después de una apertura a mano, o al revés) pasaba la
    # comprobación del archivo —el de la semana anterior sigue existiendo— y
    # borraba todo lo marcado desde la primera apertura.
    semana_actual = kpis._semana_iso(kpis._lunes_actual())
    if not force and semana_actual in _titulo_pagina_fija():
        print(f"⏭️  La Página Fija ya es de {semana_actual}: la semana ya está abierta. No se resetea.")
        print("   Volver a abrirla borraría lo marcado desde la apertura. Solo con --force.")
        return 0
    lunes_cerrado = _lunes_anterior()
    nombre = kpis._titulo_archivo(lunes_cerrado)
    if not kpis.existe_archivo(nombre) and not force:
        print(f"🛑 No existe el archivo «{nombre}».")
        print("   `week open` REEMPLAZA la Página Fija: sin archivo, esa semana se pierde.")
        print("   Cierra primero (`brain.py week close`) o fuerza con `--force` si sabes lo que haces.")
        return 1
    if force:
        print("⚠️  --force: se abre la semana sin verificar el archivo.")
    _correr(kpis, "--reset-semana")
    # El reset sustituye TODOS los bloques por los de la Plantilla, así que se
    # lleva por delante el Foco. Regenerarlo aquí es lo que lo hace sobrevivir
    # al ciclo semanal. Si falla, la semana ya está abierta: no se tumba por eso.
    print("\n🎯 Regenerando el Foco de la semana …")
    try:
        brief.generar()
    except Exception as e:
        print(f"⚠️  El Foco no se pudo regenerar ({type(e).__name__}). "
              f"La semana SÍ está abierta; relánzalo con `brain.py week brief`.")
    print("\n✅ Semana nueva abierta. Empieza a rellenar la Página Fija.")
    return 0


def dash_status():
    print("📊 Dashboard — qué se pintaría (sin escribir)\n")
    import linter
    _correr(linter)
    print()
    _correr(kpis)
    return 0


def dash_update():
    import linter
    print("🔧 Sección «Salud del Sistema» …")
    _correr(linter, "--dashboard")
    print("\n📈 Sección «KPIs Personales» …")
    _correr(kpis, "--write", "--no-archivo")
    return 0


MODOS = {
    ("week", "status"): week_status,
    ("week", "fix"):    week_fix,
    ("week", "close"):  week_close,
    ("week", "retry"):  week_retry,
    ("week", "brief"):  week_brief,
    ("week", "open"):   week_open,
    ("dash", "status"): dash_status,
    ("dash", "update"): dash_update,
}

USO = """2nd Brain — modos

  week status    foto de la semana + preflight de cierre (no escribe)
  week fix       checklist de lo que falta, con enlaces (no escribe)
  week close     lecturas + dashboard + archivo (idempotente)
  week retry     recupera las lecturas de la semana ya cerrada cuyo dato
                 llegó tarde (Coaching rellenado después del cierre)
  week brief     «Foco de la semana»: 3 tareas del backlog con el primer
                 paso preparado, al principio de la Página Fija
                 [--dry-run] [--con-modelo] [--force]
  week open      reset + renombrado de la Página Fija  [--force]
  dash status    qué se pintaría, sin tocar Notion
  dash update    repinta Salud del Sistema + KPIs Personales

Ritual del lunes:  week status → week fix → week close → week open
"""


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    if len(args) != 2 or (args[0], args[1]) not in MODOS:
        print(USO)
        return 2
    fn = MODOS[(args[0], args[1])]
    if fn is week_open:
        return fn(force=force)
    if fn is week_brief:
        return fn(dry_run="--dry-run" in sys.argv,
                  con_modelo="--con-modelo" in sys.argv, force=force)
    return fn()


if __name__ == "__main__":
    sys.exit(main() or 0)
