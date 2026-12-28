"""28/12/2026: Ávila con la ficha de hoy vacía y BOPV con 4 días de parón y 4 anuncios."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import avila_bop  # noqa: E402
import pais_vasco_bopv as bopv  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402

END = date(2026, 12, 28)
CLOSED = {date(2026, 12, d) for d in (7, 8, 25)}
DAYS = [d for d in (END - timedelta(days=29 - i) for i in range(30))
        if d.weekday() < 5 and d not in CLOSED]
EMPTY = ("<h3>Ficha del boletín [ {0:%d/%m/%Y} ]</h3><div>B.O.P. 0/26 Completo en formato (.pdf)</div>"
         "<p>Listado de los anuncios publicados en el boletín</p>")
FULL = ("<h3>Ficha del boletín [ {0:%d/%m/%Y} ]</h3><div>B.O.P. {1}/26 Completo</div>"
        "<div class='listado'><span>AYUNTAMIENTO DE ÁVILA</span><ul><li>nº {1}/26 "
        "<a href='https://www.diputacionavila.es/bops/2026/{0:%d-%m-%Y}/{0:%d-%m-%Y}_{1}26.pdf'>"
        "Convocatoria de una plaza de Administrativo mediante oposición</a></li></ul></div>")


class AvilaFichaVacia(unittest.TestCase):
    def audit(self, empty):
        def load(url, pdf=False):
            if pdf:
                return ""
            day = next(d for d in DAYS if f"{d:%d-%m-%Y}.html" in url)
            return (EMPTY if day == empty else FULL).format(day, 200 + DAYS.index(day))
        with mock.patch.object(avila_bop, "issues", return_value=DAYS), \
                mock.patch.object(avila_bop, "load", side_effect=load):
            return avila_bop.audit(today=END)

    def test_hoy_vacio_lee_hasta_el_anterior(self):
        history = self.audit(END)["historyCoverage"]
        self.assertEqual(history["publicationDates"][-1], "2026-12-24")
        self.assertIn("2026-12-28", history["nonPublicationDates"])

    def test_otro_dia_vacio_sigue_fallando(self):
        with self.assertRaises(avila_bop.ListingPending):
            self.audit(date(2026, 12, 24))

    def test_con_numero_y_sin_anuncios_sigue_fallando(self):
        html = EMPTY.format(END).replace("0/26 C", "248/26 C")
        with self.assertRaises(ProvincialCoverageError) as ctx:
            avila_bop.parse(html, END)
        self.assertNotIsInstance(ctx.exception, avila_bop.ListingPending)

    def test_con_anuncios_y_sin_numero_sigue_fallando(self):
        with self.assertRaisesRegex(ProvincialCoverageError, "sin número"):
            avila_bop.parse(FULL.format(END, 0), END)


class BopvParon(unittest.TestCase):
    CODES = ["2605463", "2605464", "2605465", "2605466"]

    def session(self, summary, number="247"):
        items = "".join(
            f"<item><title>ORDEN de cese {c}{'x' * 200}</title><link>https://www.euskadi.eus/y22-bopv/es/"
            f"bopv2/datos/2026/12/{c}a.shtml</link><pubDate>2026-12-28</pubDate></item>" for c in self.CODES)
        rss = f"<rss><channel><title>Boletín Nº 247, fecha 28/12/2026</title>{items}</channel></rss>"
        html = (f'<a href="2026/12/s26_0{number}.pdf">PDF</a>'
                + "".join(f'<a href="2026/12/{c}a.shtml">x</a>' for c in summary))

        def get(url, **_):
            return mock.Mock(status_code=200, content=(rss if url.endswith(".xml") else html).encode())
        return mock.patch.object(bopv, "session", return_value=mock.Mock(get=get))

    def latest(self):
        return bopv.latest_rss(END, 246, date(2026, 12, 24))

    def test_boletin_corto_igual_que_el_sumario(self):
        with self.session(self.CODES):
            self.assertEqual(self.latest()["read"], 4)

    def test_boletin_corto_incompleto_falla(self):
        with self.session(self.CODES + ["2605467"]):
            with self.assertRaisesRegex(ProvincialCoverageError, "sin todos los anuncios"):
                self.latest()

    def test_sumario_de_otro_boletin_falla(self):
        with self.session(self.CODES, "246"):
            with self.assertRaisesRegex(ProvincialCoverageError, "no es el del boletín"):
                self.latest()

    def audit(self, last):
        issues = [{"day": d, "number": str(200 + i), "read": 1, "notices": []}
                  for i, d in enumerate(DAYS) if d <= last]
        with mock.patch.object(bopv, "month_data", return_value=[]), \
                mock.patch.object(bopv, "read_data", return_value=issues), \
                mock.patch.object(bopv, "latest_rss", return_value=None), \
                mock.patch.object(bopv, "publish_audit", side_effect=lambda s, p, rows, today: rows):
            return bopv.audit(today=END)

    def test_paron_de_navidad(self):
        self.assertEqual(self.audit(date(2026, 12, 24))[-1]["day"], date(2026, 12, 24))

    def test_falta_un_dia_laborable(self):
        with self.assertRaisesRegex(ProvincialCoverageError, "atrasado"):
            self.audit(date(2026, 12, 22))


if __name__ == "__main__":
    unittest.main()
