"""Primera ronda del día: el boletín de hoy aún no está publicado (03/11/2026)."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import huesca_bop  # noqa: E402
import pais_vasco_bopv  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402


def rss(title):
    body = ("<rss><channel><title>" + title + "</title>"
            + "<description>" + "x" * 900 + "</description></channel></rss>")
    response = mock.Mock(status_code=200, content=body.encode())
    session = mock.Mock()
    session.get.return_value = response
    return session


class BopvRssTest(unittest.TestCase):
    def test_rss_aun_con_el_boletin_anterior(self):
        with mock.patch.object(pais_vasco_bopv, "session",
                               return_value=rss("Boletín Nº 209, fecha 02/11/2026")):
            self.assertIsNone(pais_vasco_bopv.latest_rss(
                date(2026, 11, 3), 209, date(2026, 11, 2)))

    def test_rss_con_otro_boletin_sigue_siendo_error(self):
        with mock.patch.object(pais_vasco_bopv, "session",
                               return_value=rss("Boletín Nº 205, fecha 27/10/2026")):
            with self.assertRaises(ProvincialCoverageError):
                pais_vasco_bopv.latest_rss(date(2026, 11, 3), 209, date(2026, 11, 2))



class HuescaSinNumerar(unittest.TestCase):
    """04/11/2026: la ficha de hoy existe pero aún sin número («BOP núm. del ...»)."""

    def audit(self, error):
        today = date(2026, 11, 4)

        def reader(day):
            if day == today:
                raise ProvincialCoverageError(error)
            if day.weekday() >= 5:
                return None
            return {"date": day, "pages": 1, "read": 3, "notices": [],
                    "number": 180 + (day - date(2026, 10, 1)).days}

        # Numeración consecutiva solo en días laborables.
        numbers = {}
        n = 180
        for i in range(30):
            d = date(2026, 10, 6) + (date(2026, 10, 7) - date(2026, 10, 6)) * i
            if d.weekday() < 5:
                numbers[d] = n
                n += 1

        def numbered(day):
            ed = reader(day)
            if ed:
                ed["number"] = numbers[day]
            return ed

        with mock.patch.object(huesca_bop, "latest_issue_date", return_value=today):
            return huesca_bop.audit(today=today, reader=numbered, fetch_home=lambda url: "")

    def test_lee_hasta_el_anterior(self):
        data = self.audit("Huesca 2026-11-04: cabecera de edicion incorrecta BOP núm. del 04/11/2026")
        self.assertEqual(data["historyCoverage"]["publicationDates"][-1], "2026-11-03")
        self.assertIn("2026-11-04", data["historyCoverage"]["nonPublicationDates"])

    def test_otros_errores_siguen_fallando(self):
        with self.assertRaises(ProvincialCoverageError):
            self.audit("Huesca 2026-11-04: falta total de anuncios")

    def test_listado_aun_vacio_lee_hasta_el_anterior(self):
        """21/12/2026: BOP 242 con número y sumario, pero el buscador decía «No hay resultados»."""
        html = ("<html><body><h2><strong>BOP núm. 242</strong> del 21/12/2026</h2>"
                "<p>BOPH-2026-242 Sumario: PDF</p><h3>Anuncios</h3><p>No hay resultados</p></body></html>")
        with self.assertRaises(ProvincialCoverageError) as ctx:
            huesca_bop.parse_index(html, date(2026, 12, 21))
        self.assertIn("listado de anuncios aun vacio", str(ctx.exception))
        data = self.audit("Huesca 2026-11-04: listado de anuncios aun vacio")
        self.assertEqual(data["historyCoverage"]["publicationDates"][-1], "2026-11-03")

    def test_listado_vacio_de_otro_dia_sigue_fallando(self):
        today = date(2026, 11, 4)

        def reader(day):
            if day == today - timedelta(days=1):
                raise ProvincialCoverageError("Huesca 2026-11-03: listado de anuncios aun vacio")
            return None if day.weekday() >= 5 else {"date": day, "pages": 1, "read": 1, "notices": [], "number": 1}

        with mock.patch.object(huesca_bop, "latest_issue_date", return_value=today):
            with self.assertRaises(ProvincialCoverageError):
                huesca_bop.audit(today=today, reader=reader, fetch_home=lambda url: "")


if __name__ == "__main__":
    unittest.main()


class BoePrimeraHora(unittest.TestCase):
    """10/12/2026: a la 1:14, 4:28 y 7:21 el sumario de hoy aún daba 404."""

    def setUp(self):
        import boe_nacional
        self.boe = boe_nacional

    def fetcher(self, error=None):
        def fetch(day):
            if error:
                raise self.boe.BoeCoverageError(f"BOE {day}: respuesta oficial no verificable: {error}")
            return {}
        return fetch

    def at(self, hour):
        from datetime import datetime, timezone
        # 10/12/2026 es jueves; en invierno Madrid = UTC+1.
        return datetime(2026, 12, 10, hour - 1, 20, tzinfo=timezone.utc)

    def test_404_de_madrugada_es_pendiente(self):
        self.assertTrue(self.boe.today_pending(self.at(7), self.fetcher("HTTP Error 404: Not Found")))

    def test_404_a_mediodia_es_fallo(self):
        self.assertFalse(self.boe.today_pending(self.at(13), self.fetcher("HTTP Error 404: Not Found")))

    def test_otros_errores_o_publicado_no_son_pendiente(self):
        self.assertFalse(self.boe.today_pending(self.at(7), self.fetcher("HTTP Error 500")))
        self.assertFalse(self.boe.today_pending(self.at(7), self.fetcher()))


class LeonPaginaVacia(unittest.TestCase):
    """16/12/2026: la página de hoy de BOP León existe sin número y sin anuncios."""

    HTML = ("<h1><strong>BOP núm. </strong> del 16/12/2026</h1>"
            "<div class='resultados_listado'>No hay resultados</div>")

    def setUp(self):
        import andalucia_opencms_bop as oc
        from leon_bop import LEON
        self.oc, self.leon = oc, LEON

    def test_pagina_vacia_se_reconoce(self):
        with self.assertRaises(self.oc.EditionNotYetPublished):
            self.oc.parse_page(self.leon, self.HTML, date(2026, 12, 16))

    def test_solo_hoy_se_salta(self):
        from datetime import timedelta
        end = date(2026, 12, 16)
        start = end - timedelta(days=29)
        days = [start + timedelta(days=i) for i in range(30)
                if (start + timedelta(days=i)).weekday() < 5]
        pdf = "https://bop.dipuleon.es/export/sites/dipuleon/BOP/2026/x.pdf"

        def reader(empty_day):
            def fake(s, d):
                if d == empty_day:
                    self.oc.parse_page(s, self.HTML.replace("16/12/2026", d.strftime("%d/%m/%Y")), d)
                if d not in days:
                    return None
                n = 200 + days.index(d)
                return {"date": d, "number": n, "read": 5, "pages": 1, "pdf": pdf,
                        "notices": [{"id": f"LN-2026-{n}", "date": d.strftime("%d/%m/%Y")}]}
            return fake

        with mock.patch.object(self.oc, "pdf_url_ok", return_value=True):
            result = self.oc.audit(self.leon, 30, end, reader(end))
            self.assertIn("2026-12-16", result["historyCoverage"]["nonPublicationDates"])
            with self.assertRaises(ProvincialCoverageError):
                self.oc.audit(self.leon, 30, end, reader(date(2026, 12, 15)))
