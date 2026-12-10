"""Fecha orientativa del último día de un plazo de presentación.

Solo se estima cuando la frase literal del anuncio dice que el plazo cuenta desde el día
siguiente a la publicación **en el mismo boletín** del que sale el anuncio (o «de este
anuncio»), porque entonces la fecha de inicio es la del propio boletín, que ya conocemos.
Si cuenta desde el BOE, desde otro diario oficial o desde la «última publicación», no se
estima nada.

La estimación es **conservadora**: nunca da un día posterior al real.
- Días hábiles (Ley 39/2015): se saltan sábados, domingos, las fiestas nacionales que
  ninguna comunidad puede cambiar y, solo cuando se sabe con seguridad de qué comunidad
  es el anuncio, las fiestas de esa comunidad publicadas en el BOE (ver REGIONAL_HOLIDAYS).
  Los festivos locales e insulares no se descuentan: solo pueden alargar el plazo real.
- Días naturales: se cuentan todos; si el último cae en día inhábil, el plazo real se
  alarga al siguiente hábil.
Por eso la app la muestra como «como pronto» y recuerda comprobar el anuncio.
"""
from __future__ import annotations

import re
import sys
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from plazos import fold

# Cómo se nombra cada boletín en los anuncios (texto sin tildes y en minúsculas).
_BOP = (r"boletin oficial de (?:la )?provincia|boletin oficial da provincia|butlleti oficial de la provincia"
        r"|\bb\.?\s?o\.?\s?p\b\.?|\bbop[b-z]?\b")
ALIASES = {
    "BOE": r"boletin oficial del estado|\bb\.?\s?o\.?\s?e\b\.?",
    "BOP": _BOP,
    "DOGV": r"diari oficial de la (?:comunitat|generalitat) valenciana|diario oficial de la (?:comunidad|generalitat) valenciana|\bdogv\b|\bdocv\b",
    "DOGC": r"diari oficial de la generalitat de catalunya|diario oficial de la generalitat de cataluna|\bdogc\b",
    "BOJA": r"boletin oficial de la junta de andalucia|\bboja\b",
    "BOA": r"boletin oficial de aragon|\bboa\b",
    "BOIB": r"boletin oficial de las illes balears|butlleti oficial de les illes balears|\bboib\b",
    "BOC_IC": r"boletin oficial de canarias",
    "BOC_CN": r"boletin oficial de cantabria",
    "BOCYL": r"boletin oficial de castilla y leon|\bbocyl\b",
    "DOCM": r"diario oficial de castilla-?\s?la mancha|\bdocm\b",
    "DOE": r"diario oficial de extremadura|\bdoe\b",
    "DOG": r"diario oficial de galicia|\bdog\b",
    "BOCM": r"boletin oficial de la comunidad de madrid|\bbocm\b",
    "BORM": r"boletin oficial de la region de murcia|\bborm\b",
    "BON": r"boletin oficial de navarra|\bbon\b",
    "BOPV": r"boletin oficial del pais vasco|euskal herriko agintaritzaren aldizkaria|\bbopv\b",
    "BOR": r"boletin oficial de la rioja|\bbor\b",
    "BOPA": r"boletin oficial del principado de asturias|\bbopa\b",
    "BOCCE": r"boletin oficial de (?:la ciudad (?:autonoma )?de )?ceuta|\bbocce\b",
    "BOME": r"boletin oficial de (?:la ciudad (?:autonoma )?de )?melilla|\bbome\b",
    "BOB": r"boletin oficial de bizkaia|bizkaiko aldizkari ofiziala|\bbob\b",
    "BOG": r"boletin oficial de gipuzkoa|gipuzkoako aldizkari ofiziala|\bbog\b",
    "BOTHA": r"boletin oficial del territorio historico de alava|\bbotha\b",
    "BOP_LP": r"boletin oficial de la provincia de las palmas",
}
_COMPILED = {k: re.compile(v) for k, v in ALIASES.items()}

# Boletín propio de cada feed. Sin entrada (CIDO, catálogos agregados): no se estima.
OWN = {
    "boe.json": "BOE", "valencia_dogv.json": "DOGV", "cataluna_dogc.json": "DOGC",
    "andalucia_boja.json": "BOJA", "aragon_boa.json": "BOA", "baleares_boib.json": "BOIB",
    "canarias_boc.json": "BOC_IC", "cantabria_boc.json": "BOC_CN", "castilla_leon_bocyl.json": "BOCYL",
    "castilla_mancha_docm.json": "DOCM", "extremadura_doe.json": "DOE", "galicia_dog.json": "DOG",
    "madrid_bocm.json": "BOCM", "murcia_borm.json": "BORM", "navarra_bon.json": "BON",
    "pais_vasco_bopv.json": "BOPV", "rioja_bor.json": "BOR", "asturias_bopa.json": "BOPA",
    "ceuta_bocce.json": "BOCCE", "melilla_bome.json": "BOME", "bizkaia_bob.json": "BOB",
    "gipuzkoa_bog.json": "BOG", "alava_botha.json": "BOTHA",
}
# Los BOP: «Boletín Oficial de la Provincia», «BOP», «BOPG»…
BOP_FEEDS = {
    "convocatorias.json", "alicante.json", "castellon.json", "albacete_bop.json", "almeria_bop.json",
    "avila_bop.json", "badajoz_bop.json", "barcelona_bop.json", "burgos_bop.json", "caceres_bop.json",
    "cadiz_bop.json", "canarias_las_palmas.json", "canarias_santa_cruz.json", "ciudad_real_bop.json",
    "cordoba_bop.json", "cuenca_bop.json", "galicia_coruna.json", "galicia_lugo.json",
    "galicia_ourense.json", "galicia_pontevedra.json", "girona_bop.json", "granada_bop.json",
    "guadalajara_bop.json", "huelva_bop.json", "huesca_bop.json", "jaen_bop.json", "leon_bop.json",
    "lleida_bop.json", "palencia_bop.json", "salamanca_bop.json", "segovia_bop.json", "sevilla_bop.json",
    "soria_bop.json", "tarragona_bop.json", "teruel_bop.json", "toledo_bop.json", "valladolid_bop.json",
    "zamora_bop.json", "zaragoza_bop.json",
}

# «a partir del día siguiente al de la publicación», «des de l'endemà de la publicació»,
# «dende o día seguinte ao da publicación».
FROM_NEXT_DAY = re.compile(r"(?:dia )?siguiente|endema|dia seguent|seguinte")
PUBLICATION = re.compile(r"publicacio(?:n)?\b|publicacion")
THIS_NOTICE = re.compile(
    r"(?:este|presente|dicho) (?:anuncio|edicto|extracto)|(?:aquest|aquesta|el present) (?:anunci|edicte)"
    r"|(?:deste|este|o presente) (?:anuncio|edicto)")
# Varias publicaciones: el plazo empieza con la última, que no sabemos cuándo es.
SEVERAL = re.compile(r"ultim[ao]|darrer[ao]|ultima de|posterior|ambos|ambdos|integro|integra")


def starts_with_own_bulletin(feed_name: str, text: str) -> bool:
    """True solo si la frase hace contar el plazo desde este mismo boletín."""
    own = OWN.get(feed_name) or ("BOP" if feed_name in BOP_FEEDS else None)
    if not own or not text or text.rstrip().endswith("…"):
        return False
    folded = fold(text)
    if not (FROM_NEXT_DAY.search(folded) and PUBLICATION.search(folded)) or SEVERAL.search(folded):
        return False
    named = {k for k, rx in _COMPILED.items() if rx.search(folded)}
    if own == "BOP":
        # «Boletín Oficial de la Provincia de Las Palmas» es un BOP: no cuenta como otro.
        named.discard("BOP_LP")
    if named:
        return named == {own}
    return bool(THIS_NOTICE.search(folded))


def easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


# Fiestas laborales de cada comunidad y de Ceuta y Melilla, copiadas del anexo de la
# resolución anual de la Dirección General de Trabajo (fiestas nacionales, autonómicas y
# de Ceuta y Melilla; los días que caen en domingo no figuran). Solo días que son fiesta
# en TODA la comunidad:
# - Canarias: no se incluyen las fiestas de cada isla (nota 1 de las resoluciones).
# - Cataluña: en Arán, Sant Esteve (2026) y el Lunes de Pascua (2027) se sustituyen por el
#   17 de junio (nota 2), así que esos días no se descuentan en ninguna parte.
# Para cada año nuevo: copiar la resolución publicada en el BOE (octubre del año anterior).
# Nunca escribir una fecha que no esté en ella.
REGIONAL_SOURCES = {
    # Resolución de 17 de octubre de 2025, de la Dirección General de Trabajo (BOE de 28/10/2025)
    2026: "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2025-21667",
    # Resolución de 8 de octubre de 2026, de la Dirección General de Trabajo (BOE de 13/10/2026)
    2027: "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-21254",
}
REGIONAL_HOLIDAYS: dict[int, dict[str, tuple[tuple[int, int], ...]]] = {
    2026: {
        "Andalucía": ((1, 1), (1, 6), (2, 28), (4, 2), (4, 3), (5, 1), (8, 15), (10, 12), (11, 2), (12, 7), (12, 8), (12, 25)),
        "Aragón": ((1, 1), (1, 6), (4, 2), (4, 3), (4, 23), (5, 1), (8, 15), (10, 12), (11, 2), (12, 7), (12, 8), (12, 25)),
        "Principado de Asturias": ((1, 1), (1, 6), (4, 2), (4, 3), (5, 1), (8, 15), (9, 8), (10, 12), (11, 2), (12, 7), (12, 8), (12, 25)),
        "Illes Balears": ((1, 1), (1, 6), (3, 2), (4, 2), (4, 3), (4, 6), (5, 1), (8, 15), (10, 12), (12, 8), (12, 25), (12, 26)),
        "Canarias": ((1, 1), (1, 6), (4, 2), (4, 3), (5, 1), (5, 30), (8, 15), (10, 12), (11, 2), (12, 8), (12, 25)),
        "Cantabria": ((1, 1), (1, 6), (4, 2), (4, 3), (5, 1), (7, 28), (8, 15), (9, 15), (10, 12), (12, 7), (12, 8), (12, 25)),
        "Castilla-La Mancha": ((1, 1), (1, 6), (4, 2), (4, 3), (4, 6), (5, 1), (6, 4), (8, 15), (10, 12), (11, 2), (12, 8), (12, 25)),
        "Castilla y León": ((1, 1), (1, 6), (4, 2), (4, 3), (4, 23), (5, 1), (8, 15), (10, 12), (11, 2), (12, 7), (12, 8), (12, 25)),
        # 26/12 (Sant Esteve) no: en Arán se sustituye.
        "Cataluña": ((1, 1), (1, 6), (4, 3), (4, 6), (5, 1), (6, 24), (8, 15), (9, 11), (10, 12), (12, 8), (12, 25)),
        "Extremadura": ((1, 1), (1, 6), (4, 2), (4, 3), (5, 1), (8, 15), (9, 8), (10, 12), (11, 2), (12, 7), (12, 8), (12, 25)),
        "Galicia": ((1, 1), (1, 6), (3, 19), (4, 2), (4, 3), (5, 1), (6, 24), (7, 25), (8, 15), (10, 12), (12, 8), (12, 25)),
        "Comunidad de Madrid": ((1, 1), (1, 6), (4, 2), (4, 3), (5, 1), (5, 2), (8, 15), (10, 12), (11, 2), (12, 7), (12, 8), (12, 25)),
        "Región de Murcia": ((1, 1), (1, 6), (3, 19), (4, 2), (4, 3), (5, 1), (6, 9), (8, 15), (10, 12), (12, 7), (12, 8), (12, 25)),
        "Comunidad Foral de Navarra": ((1, 1), (1, 6), (3, 19), (4, 2), (4, 3), (4, 6), (5, 1), (8, 15), (10, 12), (11, 2), (12, 8), (12, 25)),
        "País Vasco": ((1, 1), (1, 6), (3, 19), (4, 2), (4, 3), (4, 6), (5, 1), (7, 25), (8, 15), (10, 12), (12, 8), (12, 25)),
        "La Rioja": ((1, 1), (1, 6), (4, 2), (4, 3), (4, 6), (5, 1), (6, 9), (8, 15), (10, 12), (12, 7), (12, 8), (12, 25)),
        "Comunidad Valenciana": ((1, 1), (1, 6), (3, 19), (4, 3), (4, 6), (5, 1), (6, 24), (8, 15), (10, 9), (10, 12), (12, 8), (12, 25)),
        "Ciudad Autónoma de Ceuta": ((1, 1), (1, 6), (4, 2), (4, 3), (5, 1), (5, 27), (8, 5), (8, 15), (9, 2), (10, 12), (12, 8), (12, 25)),
        "Ciudad Autónoma de Melilla": ((1, 1), (1, 6), (3, 20), (4, 2), (4, 3), (5, 1), (5, 27), (8, 15), (10, 12), (12, 7), (12, 8), (12, 25)),
    },
    2027: {
        "Andalucía": ((1, 1), (1, 6), (3, 1), (3, 25), (3, 26), (5, 1), (8, 16), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Aragón": ((1, 1), (1, 6), (3, 25), (3, 26), (4, 23), (5, 1), (8, 16), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Principado de Asturias": ((1, 1), (1, 6), (3, 25), (3, 26), (5, 1), (8, 16), (9, 8), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Illes Balears": ((1, 1), (1, 6), (3, 1), (3, 25), (3, 26), (3, 29), (5, 1), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Canarias": ((1, 1), (1, 6), (3, 25), (3, 26), (5, 1), (8, 16), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Cantabria": ((1, 1), (1, 6), (3, 25), (3, 26), (5, 1), (7, 28), (9, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Castilla-La Mancha": ((1, 1), (1, 6), (3, 25), (3, 26), (5, 1), (5, 27), (5, 31), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Castilla y León": ((1, 1), (1, 6), (3, 25), (3, 26), (4, 23), (5, 1), (8, 16), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        # 29/3 (Lunes de Pascua) no: en Arán se sustituye.
        "Cataluña": ((1, 1), (1, 6), (3, 26), (5, 1), (6, 24), (9, 11), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Extremadura": ((1, 1), (1, 6), (3, 25), (3, 26), (5, 1), (9, 8), (10, 11), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Galicia": ((1, 1), (1, 6), (3, 19), (3, 25), (3, 26), (5, 1), (5, 17), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Comunidad de Madrid": ((1, 1), (1, 6), (3, 19), (3, 25), (3, 26), (5, 1), (8, 16), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Región de Murcia": ((1, 1), (1, 6), (3, 19), (3, 25), (3, 26), (5, 1), (6, 9), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Comunidad Foral de Navarra": ((1, 1), (1, 6), (3, 19), (3, 25), (3, 26), (3, 29), (5, 1), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "País Vasco": ((1, 1), (1, 6), (3, 25), (3, 26), (3, 29), (5, 1), (10, 7), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "La Rioja": ((1, 1), (1, 6), (3, 25), (3, 26), (3, 29), (5, 1), (6, 9), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Comunidad Valenciana": ((1, 1), (1, 6), (3, 19), (3, 26), (3, 29), (5, 1), (10, 9), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Ciudad Autónoma de Ceuta": ((1, 1), (1, 6), (3, 25), (3, 26), (5, 1), (5, 17), (8, 5), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
        "Ciudad Autónoma de Melilla": ((1, 1), (1, 6), (3, 10), (3, 25), (3, 26), (5, 1), (5, 17), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)),
    },
}
COMMUNITIES = tuple(REGIONAL_HOLIDAYS[2026])

# Años para los que se ha pedido una comunidad sin calendario cargado (se avisa en el registro).
MISSING_YEARS: set[int] = set()


def national_holidays(year: int) -> set[date]:
    """Fiestas nacionales que ninguna comunidad sustituye (Viernes Santo incluido)."""
    fixed = [(1, 1), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)]
    return {date(year, m, d) for m, d in fixed} | {easter(year) - timedelta(days=2)}


def holidays(year: int, community: str | None = None) -> set[date]:
    """Días inhábiles (además de sábados y domingos) que se descuentan con seguridad."""
    days = national_holidays(year)
    if community is None:
        return days
    calendar = REGIONAL_HOLIDAYS.get(year)
    if calendar is None:
        MISSING_YEARS.add(year)
        return days
    return days | {date(year, m, d) for m, d in calendar[community]}


def estimate_end(published: date, days: int, kind: str, community: str | None = None) -> date | None:
    """Último día del plazo como pronto, contando desde el día siguiente a «published».

    «community» (nombre de SourceCatalog.kt) solo si se sabe con seguridad; si no, solo
    se descuentan las fiestas nacionales."""
    if not 1 <= days <= 90:
        return None
    if kind == "naturales":
        return published + timedelta(days=days)
    if kind != "hábiles":
        return None
    day, left = published, days
    while left:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in holidays(day.year, community):
            left -= 1
    return day


def parse_feed_date(value: object) -> date | None:
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", str(value or ""))
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def end_for(feed_name: str, item: dict, published: date | None, community: str | None = None) -> str | None:
    """«AAAA-MM-DD» o None si no se puede estimar con seguridad."""
    if published is None or not starts_with_own_bulletin(feed_name, item.get("text", "")):
        return None
    end = estimate_end(published, item.get("days", 0), item.get("kind", ""), community)
    return end.isoformat() if end else None


# --- De qué comunidad es cada anuncio ---------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]
KOTLIN = ROOT / "app" / "src" / "main" / "java" / "es" / "opoalert" / "app"


@lru_cache(maxsize=None)
def feed_communities() -> dict[str, str]:
    """Feed («murcia_borm.json») → comunidad, leído de Province.kt y SourceCatalog.kt.

    El BOE y los catálogos sin comunidad en SourceCatalog no aparecen."""
    try:
        provinces = (KOTLIN / "Province.kt").read_text(encoding="utf-8")
        catalog = (KOTLIN / "SourceCatalog.kt").read_text(encoding="utf-8")
    except OSError:
        print("::warning::No se encuentran Province.kt / SourceCatalog.kt: solo fiestas nacionales")
        return {}
    feed_of = {m.group(1): m.group(2) for m in re.finditer(
        r"\n    ([A-Z_]+)\(.*?mjtbapps\.github\.io/OpoAlert/([a-z0-9_]+\.json)", provinces, re.S)}
    out = {}
    for m in re.finditer(r"\n        ((?:Province\.[A-Z_]+(?:, )?)+) -> Territory\(\"([^\"]+)\"", catalog):
        community = m.group(2)
        for name in re.findall(r"Province\.([A-Z_]+)", m.group(1)):
            if name in feed_of and community in COMMUNITIES:
                out[feed_of[name]] = community
    return out


# Provincias tal como las escribe el BOE entre paréntesis (sin tildes y en minúsculas).
PROVINCES = {
    "Andalucía": ("almeria", "cadiz", "cordoba", "granada", "huelva", "jaen", "malaga", "sevilla"),
    "Aragón": ("huesca", "teruel", "zaragoza"),
    "Principado de Asturias": ("asturias",),
    "Illes Balears": ("illes balears", "islas baleares", "baleares"),
    "Canarias": ("las palmas", "santa cruz de tenerife"),
    "Cantabria": ("cantabria",),
    "Castilla-La Mancha": ("albacete", "ciudad real", "cuenca", "guadalajara", "toledo"),
    "Castilla y León": ("avila", "burgos", "leon", "palencia", "salamanca", "segovia", "soria", "valladolid", "zamora"),
    "Cataluña": ("barcelona", "girona", "gerona", "lleida", "lerida", "tarragona"),
    "Extremadura": ("badajoz", "caceres"),
    "Galicia": ("a coruna", "la coruna", "lugo", "ourense", "orense", "pontevedra"),
    "Comunidad de Madrid": ("madrid",),
    "Región de Murcia": ("murcia",),
    "Comunidad Foral de Navarra": ("navarra",),
    "País Vasco": ("araba", "alava", "bizkaia", "vizcaya", "gipuzkoa", "guipuzcoa"),
    "La Rioja": ("la rioja",),
    "Comunidad Valenciana": ("valencia", "alicante", "alacant", "castellon", "castello"),
    "Ciudad Autónoma de Ceuta": ("ceuta",),
    "Ciudad Autónoma de Melilla": ("melilla",),
}
_PROVINCE = {name: community for community, names in PROVINCES.items() for name in names}
# Encabezados del BOE con los anuncios de cada gobierno autonómico («COMUNIDAD AUTÓNOMA DE ARAGÓN»).
_HEADINGS = {
    "andalucia": "Andalucía", "aragon": "Aragón", "principado de asturias": "Principado de Asturias",
    "las illes balears": "Illes Balears", "illes balears": "Illes Balears", "canarias": "Canarias",
    "cantabria": "Cantabria", "castilla-la mancha": "Castilla-La Mancha", "castilla y leon": "Castilla y León",
    "cataluna": "Cataluña", "extremadura": "Extremadura", "galicia": "Galicia", "madrid": "Comunidad de Madrid",
    "la region de murcia": "Región de Murcia", "region de murcia": "Región de Murcia",
    "foral de navarra": "Comunidad Foral de Navarra", "pais vasco": "País Vasco", "la rioja": "La Rioja",
}
_ISLANDS = {
    "gran canaria": "Canarias", "tenerife": "Canarias", "lanzarote": "Canarias", "fuerteventura": "Canarias",
    "la palma": "Canarias", "la gomera": "Canarias", "el hierro": "Canarias",
    "mallorca": "Illes Balears", "menorca": "Illes Balears", "eivissa": "Illes Balears", "ibiza": "Illes Balears",
    "formentera": "Illes Balears",
}


def _province_community(text: str) -> str | None:
    """«castellon/castello» → Comunidad Valenciana; None si alguna parte no es una provincia."""
    found = {_PROVINCE.get(part.strip()) for part in text.split("/")}
    return found.pop() if len(found) == 1 and None not in found else None


def boe_community(entity: str) -> str | None:
    """Comunidad de un anuncio del BOE, solo cuando el organismo la dice sin dudas.

    - «Ayuntamiento de Fortuna (Murcia)»: la provincia entre paréntesis.
    - «Diputación Provincial de Cádiz», «Cabildo Insular de Tenerife», «Consejo Insular de Mallorca».
    - Encabezados autonómicos: «COMUNIDAD AUTÓNOMA DE ARAGÓN», «COMUNITAT VALENCIANA»…
    Ministerios, universidades, ayuntamientos sin provincia, etc.: None (solo fiestas nacionales)."""
    text = fold(re.sub(r"\s+", " ", entity or "").strip())
    if not text:
        return None
    if text.count("(") + text.count(")") > 2:
        return None  # varios organismos o varias provincias
    m = re.search(r"\(([^()]+)\)$", text)
    if m:
        return _province_community(m.group(1))
    if "(" in text or ")" in text:
        return None
    m = re.fullmatch(r"diputacion provincial de (.+)", text)
    if m:
        return _province_community(m.group(1))
    m = re.fullmatch(r"(?:cabildo|consejo|consell) insular de (.+)", text)
    if m:
        return _ISLANDS.get(m.group(1))
    if entity.isupper():
        if text == "comunitat valenciana":
            return "Comunidad Valenciana"
        m = re.fullmatch(r"comunidad (?:autonoma )?(?:de |del )?(.+)", text)
        if m:
            return _HEADINGS.get(m.group(1))
    return None


def notice_community(feed_name: str, notice: dict) -> str | None:
    """Comunidad del anuncio o None si no se sabe con seguridad."""
    if feed_name == "boe.json":
        return boe_community(str(notice.get("entity") or ""))
    return feed_communities().get(feed_name)


def warn_missing_years() -> None:
    """Avisa en el registro del workflow de los años sin calendario autonómico."""
    for year in sorted(MISSING_YEARS):
        print(f"::warning::Sin calendario autonómico de {year} en plazo_fin.REGIONAL_HOLIDAYS: "
              "solo se descuentan las fiestas nacionales. Copiar la resolución de fiestas laborales del BOE.",
              file=sys.stdout)
