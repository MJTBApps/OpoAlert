"""28/12/2026: el boletín de hoy aún no está y el último es de antes de Navidad."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import badajoz_bop  # noqa: E402
from huecos import tail_gap  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402

END = date(2026, 12, 28)
START = END - timedelta(days=29)
CLOSED = {date(2026, 12, d) for d in (7, 8, 24, 25, 28)}
DAYS = [d for d in (START + timedelta(days=i) for i in range(30))
        if d.weekday() < 5 and d not in CLOSED]


def calendar(days):
    def get(url, pdf=False):
        if len(url.rsplit("=", 1)[1]) == 8:  # página de un día con boletín
            return "<div id='sumario_dinamico'><article>anuncio</article></div>"
        month = url[-6:]
        links = "".join(f'<a href="index.php?FechaSolicitada={d:%Y%m%d}">{d.day}</a>'
                        for d in days if f"{d:%Y%m}" == month)
        return f"<h4>{badajoz_bop.MONTHS[int(month[4:])]} {month[:4]}</h4>{links}"
    return get


class HuecosTest(unittest.TestCase):
    def test_navidad_y_ano_nuevo(self):
        self.assertEqual(tail_gap(date(2026, 12, 23), END), 1)
        self.assertEqual(tail_gap(date(2026, 12, 30), date(2027, 1, 4)), 1)

    def test_un_dia_laborable_sin_boletin_cuenta(self):
        # Almería: faltan el 22 y el 23/12 en la hemeroteca.
        self.assertEqual(tail_gap(date(2026, 12, 21), END), 7)
        self.assertEqual(tail_gap(date(2026, 12, 22), date(2026, 12, 27)), 5)
        # El boletín del 28 ya es exigible el 29.
        self.assertEqual(tail_gap(date(2026, 12, 23), date(2026, 12, 29)), 6)
        self.assertEqual(tail_gap(date(2026, 11, 9), date(2026, 11, 14)), 5)

    def test_mismo_dia_y_fecha_posterior(self):
        self.assertEqual(tail_gap(END, END), 0)
        self.assertEqual(tail_gap(END + timedelta(days=1), END), -1)

    def test_badajoz(self):
        with mock.patch.object(badajoz_bop, "get", side_effect=calendar(DAYS)):
            self.assertEqual(badajoz_bop.archive(START, END), DAYS)

    def test_badajoz_sin_el_del_23_sigue_fallando(self):
        # Quedan 15 boletines, para que falle por el final y no por el mínimo de 15.
        with mock.patch.object(badajoz_bop, "get", side_effect=calendar(DAYS[:-1])):
            with self.assertRaisesRegex(ProvincialCoverageError, "falta histórico"):
                badajoz_bop.archive(START, END)


if __name__ == "__main__":
    unittest.main()
