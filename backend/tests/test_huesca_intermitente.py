"""BOP Huesca, 21/12/2026: el portal responde de forma intermitente.

- La página 2 del listado del BOP 242 salía sin contador ni fichas una de cada
  dos veces: se vuelve a pedir; si sigue vacía, la lectura falla.
- La portada alternaba el enlace al BOP del 18/12 y al de hoy: basta con haber
  leído hasta su último número (leer uno posterior no es un hueco).
"""
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import huesca_bop  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402
from test_huesca_bop import detail, sample_index  # noqa: E402

DAY = date(2026, 12, 21)
EMPTY = ("<html><body><h2>BOP núm. 242 del 21/12/2026</h2><h3>Anuncios</h3>"
         "<p>Diputación Provincial de Huesca</p></body></html>")


def pages():
    first = sample_index(DAY, 242, entries=20).replace("al 20 de 20", "al 20 de 25")
    second = sample_index(DAY, 242, entries=5, page=2).replace("al 25 de 5", "al 25 de 25")
    return first, second


class PaginaVaciaIntermitente(unittest.TestCase):
    def reader(self, empties):
        first, second = pages()
        calls = {"n": 0}

        def read(url, allow_missing=False):
            if "/anuncio/" in url:
                return detail(DAY)
            if url.endswith("?page=2"):
                calls["n"] += 1
                return EMPTY if calls["n"] <= empties else second
            return first
        return read

    def test_pagina_vacia_una_vez_se_vuelve_a_pedir(self):
        with mock.patch.object(huesca_bop.time, "sleep"):
            data = huesca_bop.scan(DAY, reader=self.reader(1), pause=0)
        self.assertEqual(data["read"], 25)
        self.assertEqual(data["pages"], 2)

    def test_pagina_siempre_vacia_sigue_fallando(self):
        with mock.patch.object(huesca_bop.time, "sleep"):
            with self.assertRaises(ProvincialCoverageError):
                huesca_bop.scan(DAY, reader=self.reader(99), pause=0)


class PortadaAtrasada(unittest.TestCase):
    def audit(self, portada, last_read):
        start = date(2026, 11, 22)
        days = [date.fromordinal(start.toordinal() + i) for i in range(30)]
        work = [d for d in days if d.weekday() < 5 and d <= last_read]

        def reader(day):
            if day not in work:
                return None
            return {"date": day, "pages": 1, "read": 3, "notices": [],
                    "number": 220 + work.index(day)}

        with mock.patch.object(huesca_bop, "latest_issue_date", return_value=portada):
            return huesca_bop.audit(today=DAY, reader=reader, fetch_home=lambda url: "")

    def test_portada_con_el_anterior_y_hoy_leido(self):
        data = self.audit(date(2026, 12, 18), DAY)
        self.assertEqual(data["historyCoverage"]["publicationDates"][-1], "2026-12-21")

    def test_falta_el_ultimo_de_la_portada_sigue_fallando(self):
        with self.assertRaises(ProvincialCoverageError):
            self.audit(DAY, date(2026, 12, 18))


if __name__ == "__main__":
    unittest.main()
