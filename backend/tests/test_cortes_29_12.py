"""29/12/2026: Badajoz sin boletín el 28 por un ciberataque y cortes de red en Zaragoza."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import badajoz_bop  # noqa: E402
import zaragoza_bop  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402

NONE = ("<div class='informacion'><h3>AVISO</h3><p><span>No se publicó boletín en la fecha solicitada "
        "o los parámetros enviados son incorrectos</p></div>")
ISSUE = "<h1>Día</h1><div id='sumario_dinamico'><article>anuncio</article></div>"


def window(end, closed):
    days = (end - timedelta(days=29 - i) for i in range(30))
    return [d for d in days if d.weekday() < 5 and d not in closed]


class BadajozSinBoletin(unittest.TestCase):
    CLOSED = {date(2026, 12, d) for d in (7, 8, 24, 25, 28)}

    def archive(self, end, days, page=NONE, unpublished=()):
        asked = []

        def get(url, pdf=False):
            value = url.rsplit("=", 1)[1]
            if len(value) == 8:
                asked.append(value)
                linked = value in {f"{d:%Y%m%d}" for d in days if d not in unpublished}
                return ISSUE if linked else page
            links = "".join(f'<a href="index.php?FechaSolicitada={d:%Y%m%d}">{d.day}</a>'
                            for d in days if f"{d:%Y%m}" == value)
            return f"<h4>{badajoz_bop.MONTHS[int(value[4:])]} {value[:4]}</h4>{links}"
        with mock.patch.object(badajoz_bop, "get", side_effect=get):
            return badajoz_bop.archive(end - timedelta(days=29), end), asked

    def test_el_portal_confirma_el_dia_sin_boletin(self):
        end = date(2026, 12, 29)
        days = window(end, self.CLOSED | {end})
        result, asked = self.archive(end, days)
        self.assertEqual(result, days)
        self.assertEqual(asked, ["20261228"])  # ni festivos ni el de hoy

    def test_el_calendario_enlaza_hoy_sin_boletin(self):
        end = date(2026, 12, 29)
        days = window(end, self.CLOSED)
        self.assertEqual(days[-1], end)
        result, asked = self.archive(end, days, unpublished={end})
        self.assertEqual(result, days[:-1])
        self.assertEqual(asked, ["20261229", "20261228"])

    def test_el_de_hoy_publicado_se_conserva(self):
        end = date(2026, 12, 29)
        days = window(end, self.CLOSED)
        self.assertEqual(self.archive(end, days)[0][-1], end)

    def test_hoy_con_pagina_rara_no_se_descarta(self):
        end = date(2026, 12, 29)
        days = window(end, self.CLOSED)
        for page in ("<p>Error</p>", NONE + ISSUE):
            with self.subTest(page=page), mock.patch.object(badajoz_bop, "gap_ok", return_value=True):
                self.assertEqual(self.archive(end, days, page, {end})[0][-1], end)
        with self.assertRaisesRegex(ProvincialCoverageError, "no corresponde"):
            badajoz_bop.parse_day("<p>Error</p>", end)

    def test_otro_dia_enlazado_sin_boletin_sigue_fallando(self):
        end = date(2026, 12, 29)
        day = date(2026, 12, 23)
        days = window(end, self.CLOSED)
        self.assertIn(day, self.archive(end, days, unpublished={day})[0])
        with self.assertRaisesRegex(ProvincialCoverageError, "no corresponde"):
            badajoz_bop.parse_day(NONE, day)

    def test_si_el_portal_no_lo_confirma_falla(self):
        end = date(2026, 12, 29)
        days = window(end, self.CLOSED | {end})
        for page in (ISSUE, "<p>Error</p>", NONE + ISSUE):
            with self.subTest(page=page), self.assertRaisesRegex(ProvincialCoverageError, "falta histórico"):
                self.archive(end, days, page)

    def test_hueco_demasiado_largo_falla_aunque_lo_confirme(self):
        end = date(2027, 1, 1)
        days = [d for d in window(end, {date(2026, 12, 8)}) if d <= date(2026, 12, 23)]
        with self.assertRaisesRegex(ProvincialCoverageError, "falta histórico"):
            self.archive(end, days)

    def test_hueco_al_principio_de_la_ventana(self):
        end = date(2027, 1, 22)
        days = window(end, self.CLOSED | {date(2027, 1, 1), date(2027, 1, 6)})
        self.assertEqual((days[0] - (end - timedelta(days=29))).days, 5)
        self.assertEqual(self.archive(end, days)[0], days)
        with self.assertRaisesRegex(ProvincialCoverageError, "falta histórico"):
            self.archive(end, days, ISSUE)

    def test_lee_tambien_el_suplemento(self):
        def block(number, hour, title):
            return ("<div id='sumario_dinamico'><p class='nivel3'>Ayuntamiento de Prueba</p><article><dl>"
                    f"<dt>[ 0{number}]</dt><dd><a href='ventana_anuncio.php?id_anuncio=16{number}"
                    f"&amp;FechaSolicitada=20261223{hour}'>{title}</a><a href='https://www.dip-badajoz.es"
                    f"/ficheros/bop/bopedictos/2026-12-23{hour}_{number}.pdf'>PDF</a></dd></dl></article></div>")
        head = ("<h1>Día 23 de diciembre de 2026</h1><h3>Boletín ordinario n.º 244</h3>"
                "<h3>Suplemento Ⅰ del boletín ordinario n.º 244</h3>")
        title = "Convocatoria de una plaza de Administrativo mediante oposición"
        day = date(2026, 12, 23)
        data = badajoz_bop.parse_day(
            head + block(5050, "000000", "Padrón de agua") + block(5091, "150500", title), day)
        self.assertEqual(data["read"], 2)
        self.assertEqual([n["title"] for n in data["notices"]], [title])
        with self.assertRaisesRegex(ProvincialCoverageError, "sin anuncios"):
            badajoz_bop.parse_day(head + block(5050, "000000", title) + "<div id='sumario_dinamico'></div>", day)

    def test_hora_del_suplemento(self):
        path = "/ficheros/bop/bopedictos/2026-12-23{}_5091.pdf"
        self.assertTrue(badajoz_bop.PDF_RE.fullmatch(path.format("150500")))
        self.assertIsNone(badajoz_bop.PDF_RE.fullmatch(path.format("256000")))


class ZaragozaReintentos(unittest.TestCase):
    URL = zaragoza_bop.SOURCE + "?CMD=VEROBJ&MLKOB=1480179140606"

    def verify(self, *replies):
        session = mock.Mock(get=mock.Mock(side_effect=replies))
        with mock.patch.object(zaragoza_bop.time, "sleep"):
            try:
                zaragoza_bop.verify_pdf(session, self.URL)
            finally:
                self.calls = session.get.call_count

    def reply(self, body):
        return mock.Mock(status_code=200, url=self.URL, headers={"Content-Type": "application/pdf"},
                         iter_content=lambda chunk_size: iter([body]))

    def test_un_corte_se_reintenta(self):
        self.verify(requests.ConnectTimeout("timed out"), self.reply(b"%PDF-1.7"))
        self.assertEqual(self.calls, 2)

    def test_corte_permanente_falla(self):
        with self.assertRaisesRegex(ProvincialCoverageError, "inaccesible"):
            self.verify(*[requests.ConnectTimeout("timed out")] * zaragoza_bop.ATTEMPTS)
        self.assertEqual(self.calls, zaragoza_bop.ATTEMPTS)

    def test_documento_falso_falla_a_la_primera(self):
        with self.assertRaisesRegex(ProvincialCoverageError, "no es PDF"):
            self.verify(self.reply(b"<html>"), self.reply(b"%PDF-1.7"))
        self.assertEqual(self.calls, 1)


if __name__ == "__main__":
    unittest.main()
