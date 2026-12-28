"""Días entre el último boletín y hoy, sin contar un parón de festivos.

28/12/2026: el último BOP de Badajoz era del 23/12 (24 sin boletín según su calendario
oficial, 25 Navidad y fin de semana) y el de hoy aún no estaba publicado: 5 días, y los
lectores admiten 4. En Año Nuevo vuelve a pasar.
"""
from __future__ import annotations
from datetime import date, timedelta

# Fiestas nacionales de fecha fija, más Nochebuena y Nochevieja (inhábiles en la
# Administración del Estado y sin boletín en muchas provincias).
CLOSED = {(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1),
          (12, 6), (12, 8), (12, 24), (12, 25), (12, 31)}
MAX_CLOSED_GAP = 6


def closed(day: date) -> bool:
    return day.weekday() >= 5 or (day.month, day.day) in CLOSED


def tail_gap(last: date, end: date) -> int:
    """Días naturales de `last` a `end`; si todos los intermedios son festivos o fin de
    semana, 1: solo puede faltar el boletín de hoy. Un solo día laborable sin boletín
    deja el recuento normal, y un parón de más de seis días nunca se acepta."""
    days = (end - last).days
    if 1 < days <= MAX_CLOSED_GAP and all(
            closed(last + timedelta(days=i)) for i in range(1, days)):
        return 1
    return days
