"""Verificación offline de brain.py — no toca Notion ni GitHub.

    python3 tests/test_brain.py

Cubre la guarda de `week close`: fuera de lunes debe negarse SIN archivar nada.
Si se archivara un martes, la Página Fija (aún la semana anterior) quedaría
guardada con el nombre de la semana en curso, y ese nombre ocupado impediría
archivar la semana de verdad el lunes siguiente.
"""
import os
import sys
import types
from datetime import date
from pathlib import Path

os.environ.setdefault("NOTION_TOKEN", "dummy-para-el-test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

for _mod in ("requests", "yaml"):
    try:
        __import__(_mod)
    except ImportError:
        sys.modules[_mod] = types.ModuleType(_mod)

import brain  # noqa: E402

fallos = []


def check(nombre, cond):
    print(f"  {'✅' if cond else '❌'} {nombre}")
    if not cond:
        fallos.append(nombre)


def con_fecha(dia):
    """Sustituye `date` dentro de brain para que today() devuelva `dia`."""
    class _Fecha(date):
        @classmethod
        def today(cls):
            return dia
    brain.date = _Fecha


llamadas = []
brain.kpis.archivar_semana = lambda lunes: llamadas.append(("archivar", lunes))
brain.dash_update = lambda: llamadas.append(("dash",)) or 0
brain.diagnostico = lambda: {"huecos": [], "lunes": date(2026, 11, 30)}

print("\nweek close")

con_fecha(date(2026, 12, 1))   # martes
rc = brain.week_close()
check("un martes se niega (exit 1)", rc == 1)
check("un martes NO archiva ni repinta nada", llamadas == [])

con_fecha(date(2026, 11, 30))  # lunes
rc = brain.week_close()
check("un lunes cierra (exit 0)", rc == 0)
check("un lunes archiva primero y luego repinta",
      [c[0] for c in llamadas] == ["archivar", "dash"])

print("\n" + ("❌ FALLOS: " + ", ".join(fallos) if fallos else "✅ Todo correcto"))
sys.exit(1 if fallos else 0)
