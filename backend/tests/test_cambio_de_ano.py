"""El 1 de enero los portales aún no tienen nada del año nuevo (1/1/2027).

BOJA y BOC (Canarias) no ofrecían 2027, la portada de Cádiz seguía en el último BOP
de 2026, el índice abierto de Murcia estaba vacío y la ficha del primer BOME de
Melilla no enlazaba el sumario ni los PDF de sus artículos.
"""
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import boja_autonomico as boja  # noqa: E402
import cadiz_bop as cadiz  # noqa: E402
import canarias_boc as boc  # noqa: E402
import melilla_bome as bome  # noqa: E402
import murcia_borm as borm  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402

TODAY = date(2027, 1, 1)
START = TODAY - timedelta(days=29)
DECEMBER = [START + timedelta(days=i) for i in range(29) if (START + timedelta(days=i)).weekday() < 5]


class BojaTest(unittest.TestCase):
    def test_solo_si_calendario_y_primer_boletin_dan_404(self):
        with mock.patch.object(boja, "missing", return_value=True):
            self.assertTrue(boja.year_not_started(2027, TODAY))
            self.assertFalse(boja.year_not_started(2026, TODAY))
            self.assertFalse(boja.year_not_started(2027, date(2027, 2, 1)))
        with mock.patch.object(boja, "missing", side_effect=lambda url: url.endswith("2027.html")):
            self.assertFalse(boja.year_not_started(2027, TODAY))

    def test_un_error_del_portal_no_es_un_404(self):
        client = mock.Mock()
        client.get.return_value = mock.Mock(status_code=503)
        with mock.patch.object(boja, "session", return_value=client), mock.patch.object(boja.time, "sleep"):
            self.assertFalse(boja.missing("https://www.juntadeandalucia.es/eboja/2027.html"))


class CanariasTest(unittest.TestCase):
    def calendar(self, end, missing):
        issues = {i: d for i, d in enumerate(DECEMBER, 1)}
        root = BeautifulSoup("<a href='./2026/'>2026</a>", "html.parser")
        with mock.patch.object(boc, "fetch", return_value=root), \
                mock.patch.object(boc, "missing", return_value=missing), \
                mock.patch.object(boc, "year_issues", return_value=issues):
            return boc.calendar(end - timedelta(days=29), end)

    def test_archivo_sin_el_ano_nuevo(self):
        self.assertEqual(self.calendar(TODAY, True)[-1], (len(DECEMBER), date(2026, 12, 31)))

    def test_si_ya_hay_boletin_numero_1_es_error(self):
        with self.assertRaisesRegex(ProvincialCoverageError, "no ofrece el año 2027"):
            self.calendar(TODAY, False)


class CadizTest(unittest.TestCase):
    def audit(self, today):
        days = {250 - i: d for i, d in enumerate(reversed([date(2026, 11, 30), date(2026, 12, 1), *DECEMBER]))}
        root = "<h2>Boletín número 250 del año 2026</h2>" + "".join(
            f"<div class='resumenEventos'><a href='/boletin/Boletin-numero-{n}-del-ano-2026/'>BOP</a>"
            f"<p class='fechaEvento'>{d:%d/%m/%Y}</p></div>" for n, d in days.items())

        def scanner(number, year):
            self.assertEqual(year, 2026)
            return {"number": number, "date": days[number], "count": 3, "sections": ["X"],
                    "candidates": [{"id": f"CA-2026-{300000 + number}", "date": days[number].strftime("%d/%m/%Y")}]}
        with mock.patch.object(cadiz, "get", return_value=mock.Mock(text=root)):
            return cadiz.audit(30, today, scanner=scanner, session_factory=mock.Mock)

    def test_portada_en_el_ultimo_bop_del_ano_anterior(self):
        history = self.audit(TODAY)["historyCoverage"]
        self.assertEqual((history["rangeStart"], history["rangeEnd"]), ("2026-12-03", "2027-01-01"))
        self.assertEqual(history["bulletins"][-1], "250")

    def test_portada_parada_dias_despues_es_error(self):
        with self.assertRaisesRegex(ProvincialCoverageError, "sin boletines desde 2026-12-31"):
            self.audit(date(2027, 1, 12))
        with self.assertRaisesRegex(ProvincialCoverageError, "ejercicio vigente"):
            self.audit(date(2027, 2, 1))


class MurciaTest(unittest.TestCase):
    def portal(self, path):
        zone = ZoneInfo("Europe/Madrid")
        if path == "boletin/fechas":
            return [str(int(datetime(d.year, d.month, d.day, tzinfo=zone).timestamp() * 1000))
                    for d in (date(2026, 12, 1), *DECEMBER)]
        parts = path.split("/")
        day = datetime.strptime(parts[2] if parts[1] == "fecha" else parts[1], "%d-%m-%Y").date()
        extra = date(2026, 12, 22)
        if path.startswith("suplemento/fecha/"):
            return [{"numero": 10}] if day == extra else []
        number = 10 if parts[0] == "suplemento" else 280 + DECEMBER.index(day)
        base = 9000 if parts[0] == "suplemento" else 6000 + 20 * DECEMBER.index(day)
        stamp = day.strftime("%d-%m-%Y")
        return {"numero": number, "ano": 2026, "fechaPublicacion": stamp, "anunciosBoletin": [
            {"id": 840000 + base + i, "numero": base + i, "ano": 2026, "fechaPublicacion": stamp,
             "numeroBoletin": number, "anunciante": "Consejería de Salud", "subAnunciante": "Servicio Murciano de Salud",
             "sumario": "Convocatoria de una plaza de Administrativo por oposición libre."} for i in range(15)]}

    def audit(self, portal=None):
        response = mock.Mock(status_code=200, url=borm.SOURCE, content=b"[]",
                             headers={"Content-Type": "application/json"}, json=lambda: [])
        with mock.patch.object(borm, "session", return_value=mock.Mock(get=mock.Mock(return_value=response))), \
                mock.patch.object(borm, "portal", side_effect=portal or self.portal), \
                mock.patch.object(borm.time, "sleep"):
            return borm.audit(TODAY, verify_pdf=False)

    def test_indice_vacio_lee_diciembre_del_portal(self):
        feed = self.audit()
        self.assertEqual(feed["historyCoverage"]["rangeStart"], "2026-12-03")
        self.assertIn("10E", feed["historyCoverage"]["bulletins"])
        self.assertEqual(feed["coverage"]["announcementsRead"], 15 * (len(DECEMBER) + 1))
        notice = next(n for n in feed["notices"] if n["id"] == "MU-2026-6000")
        self.assertEqual(notice["entity"], "Consejería de Salud - Servicio Murciano de Salud")
        self.assertEqual(notice["url"], "https://www.borm.es/services/anuncio/846000/pdf")

    def test_falta_un_boletin_es_error(self):
        def broken(path):
            data = self.portal(path)
            return data[:8] + data[9:] if path == "boletin/fechas" else data
        with self.assertRaises(ProvincialCoverageError):
            self.audit(broken)

    def test_una_redireccion_del_portal_detiene_la_lectura_sin_insistir(self):
        client = mock.Mock()
        client.get.return_value = mock.Mock(status_code=302, headers={"Location": "https://otra.example/x"})
        with mock.patch.object(borm, "session", return_value=client), mock.patch.object(borm.time, "sleep"):
            with self.assertRaisesRegex(ProvincialCoverageError, "a otra.example"):
                borm.portal("boletin/fechas")
        self.assertEqual(client.get.call_count, 1)

    def test_indice_vacio_fuera_del_primer_trimestre_es_error(self):
        response = mock.Mock(status_code=200, url=borm.SOURCE, content=b"[]",
                             headers={"Content-Type": "application/json"}, json=lambda: [])
        with mock.patch.object(borm, "session", return_value=mock.Mock(get=mock.Mock(return_value=response))):
            with self.assertRaises(ProvincialCoverageError):
                borm.get_index(date(2027, 10, 1))


class MelillaTest(unittest.TestCase):
    URL = "https://bomemelilla.es/bome/BOME-B-2027-6445"

    def issue(self, article="/bome/BOME-B-2027-6445/articulo/1", edition="BOME-B-2027-6445", pdf=None):
        page = BeautifulSoup(f"""<h1>BOME  Nº 6445 del viernes, 1 de enero de 2027</h1>
            <a href="/bome/descargar/{edition}.pdf">DESCARGAR BOME</a><h4>CONSEJERÍA DE PRESIDENCIA</h4>
            <ul><li><h5>ARTÍCULO 1 <span>(CVE: BOME-A-2027-1)</span></h5>
            <blockquote>Extracto de los acuerdos del Consejo de Gobierno.</blockquote>
            <a href="{article}">Vista web</a></li></ul>""", "html.parser")
        asked = []

        def get(url, pdf=False, attempts=3):
            if not pdf:
                return page
            asked.append(url)
            if pdf_error and "BOME-S-" in url:
                raise ProvincialCoverageError("HTTP 404")
        pdf_error = pdf == "404"
        with mock.patch.object(bome, "get", side_effect=get):
            return bome.issue((self.URL, (False, 6445, TODAY))), asked

    def test_ficha_sin_enlace_al_sumario_ni_a_los_articulos(self):
        row, asked = self.issue()
        self.assertEqual(row["pdfs"], ["https://bomemelilla.es/bome/descargar/BOME-A-2027-1.pdf"])
        self.assertIn("https://bomemelilla.es/bome/descargar/BOME-S-2027-6445.pdf", asked)

    def test_sigue_fallando_si_no_se_puede_comprobar(self):
        for bad in ({"pdf": "404"}, {"edition": "BOME-B-2027-6446"},
                    {"article": "/bome/BOME-B-2027-6445/articulo/2"}):
            with self.assertRaises(ProvincialCoverageError):
                self.issue(**bad)


if __name__ == "__main__":
    unittest.main()
