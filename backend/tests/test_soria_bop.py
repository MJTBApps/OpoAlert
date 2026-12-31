import re
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import soria_bop  # noqa: E402

APP_ID = re.compile(r"SR-\d{4}-\d{1,6}")  # Province.kt


class NumeroDeAnuncio(unittest.TestCase):
    def test_numero_normal(self):
        self.assertEqual(soria_bop.notice_number("2887"), 2887)

    def test_numero_con_letra(self):
        # BOP de Soria del 04/11/2026: anuncios «2087a» y «2087b».
        self.assertEqual(soria_bop.notice_number("2087a"), 208701)
        self.assertEqual(soria_bop.notice_number("2087b"), 208702)
        self.assertTrue(APP_ID.fullmatch(f"SR-2026-{soria_bop.notice_number('9999z')}"))

    def test_enlace_con_letra(self):
        path = ("/index.php/mod.documentos/mem.descargar/"
                "fichero.documentos_2087b_76dde3f8%232E%23pdf")
        self.assertEqual(soria_bop._DOC.fullmatch(path)[1], "2087b")


PDF_EMPLEO = """bases que han de regir convocatoria para la selección de una plaza de
Informador-a Turístico-a, en régimen laboral, por el sistema de concurso-oposi-
ción. Los aspirantes presentarán su solicitud."""
PDF_AYUDAS = """Bases de la convocatoria del Plan Sequía. Podrán solicitar la subvención los
ayuntamientos; la solicitud la firmará el alcalde o un funcionario."""


class BasesSinDecirPlaza(unittest.TestCase):
    """31/12/2026: «Bases convocatoria <puesto>» no se reconocía y el feed quedaba vacío."""

    def test_titulos_dudosos(self):
        for t in ("ÓLVEGA - Bases convocatoria Informador/a Turístico",
                  "Bases convocatoria Director Escuela de Música",
                  "GORMAZ - Bases contratación Especialista",
                  "SERVICIO DE COOPERACIÓN LOCAL - Bases Convocatoria Plan Sequía 2026-2027"):
            self.assertTrue(soria_bop.doubtful(t), t)
        for t in ("Presupuesto General 2027", "Bases ayudas a Asociaciones Culturales",
                  "Bases Convocatoria ocho plazas de Cabo del SPEIS"):  # esta ya se reconoce
            self.assertFalse(soria_bop.doubtful(t), t)

    def test_confirmacion_en_el_pdf(self):
        self.assertTrue(soria_bop.confirms_job(PDF_EMPLEO))
        self.assertFalse(soria_bop.confirms_job(PDF_AYUDAS))

    def edicion(self, pdf):
        base = "https://bop.dipsoria.es/index.php/mod.documentos/mem.descargar/fichero.documentos_"
        html = (f'<h1>BOP 138</h1><p>02/12/2026</p><a href="{base}BOPSoria_138_2f3f7bc5%232E%23pdf">BOP</a>'
                f'<ul class="lst"><li>II. ADMINISTRACIÓN LOCAL - AYUNTAMIENTOS - ALIUD - Presupuesto General 2026 '
                f'<a href="{base}2350_2f3f7bc5%232E%23pdf">Descargar 2350 159 KB</a></li>'
                f'<li>- ÓLVEGA - Bases convocatoria Informador/a Turístico '
                f'<a href="{base}2351_2f3f7bc5%232E%23pdf">Descargar 2351 368 KB</a></li></ul>')
        with mock.patch.object(soria_bop, "fetch", lambda url, pdf=False: "" if pdf else html), \
                mock.patch.object(soria_bop, "pdf_text", lambda url: pdf):
            return soria_bop.one((date(2026, 12, 2), 138, "u"))

    def test_edicion(self):
        x = self.edicion(PDF_EMPLEO)
        self.assertEqual([(n["id"], n["entity"], n["type"]) for n in x["notices"]],
                         [("SR-2026-2351", "Ayuntamiento de Ólvega", "Plaza / oposición")])
        self.assertEqual(self.edicion(PDF_AYUDAS)["notices"], [])

    def test_periodo_sin_convocatorias(self):
        row = {"day": date(2026, 12, 2), "number": "138", "read": 2, "notices": [], "pdf": "p"}
        with mock.patch.object(soria_bop, "fetch", lambda *a, **k: ""), \
                mock.patch.object(soria_bop, "archive", lambda *a: [1]), \
                mock.patch.object(soria_bop, "one", lambda c: row):
            x = soria_bop.audit(today=date(2026, 12, 31))
        self.assertEqual((x["notices"], x["coverage"]["opportunities"]), ([], 0))


if __name__ == "__main__":
    unittest.main()
