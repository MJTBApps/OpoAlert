"""En Navidad 30 días completos traen menos boletines (Badajoz, 26/12/2026: 17).

Varios lectores exigían 18 o 19 y rechazaban un archivo oficial completo. El mínimo
es 15, como en clm_common.publish_audit; que no falte ninguno lo siguen comprobando
la numeración consecutiva y los extremos de la ventana.
"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import avila_bop  # noqa: E402
import badajoz_bop  # noqa: E402
import caceres_bop  # noqa: E402
import cyl_bocyl  # noqa: E402
import dogv_autonomico  # noqa: E402
import extremadura_doe  # noqa: E402
import galicia_dog  # noqa: E402
import galicia_ourense  # noqa: E402
import gipuzkoa_bog  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402

END = date(2026, 12, 26)
START = END - timedelta(days=29)
CLOSED = {date(2026, 12, d) for d in (7, 8, 24, 25)}
# Calendario oficial de Badajoz del 27/11 al 26/12/2026.
DAYS = [d for d in (START + timedelta(days=i) for i in range(30))
        if d.weekday() < 5 and d not in CLOSED]


def issue(day):
    return {"day": day, "number": str(100 + DAYS.index(day)), "read": 3, "notices": []}


def badajoz_get(days):
    def get(url, pdf=False):
        month = url[-6:]
        name = badajoz_bop.MONTHS[int(month[4:])]
        links = "".join(f'<a href="index.php?FechaSolicitada={d:%Y%m%d}">{d.day}</a>'
                        for d in days if f"{d:%Y%m}" == month)
        return f"<h4>{name} {month[:4]}</h4>{links}"
    return get


class NavidadTest(unittest.TestCase):
    def test_el_calendario_real_tiene_17_boletines(self):
        self.assertEqual(len(DAYS), 17)

    def test_badajoz(self):
        with mock.patch.object(badajoz_bop, "get", side_effect=badajoz_get(DAYS)):
            self.assertEqual(badajoz_bop.archive(START, END), DAYS)

    def test_badajoz_con_menos_de_15_sigue_fallando(self):
        with mock.patch.object(badajoz_bop, "get", side_effect=badajoz_get(DAYS[:7] + DAYS[10:])):
            with self.assertRaisesRegex(ProvincialCoverageError, "falta histórico"):
                badajoz_bop.archive(START, END)

    def test_badajoz_si_falta_uno_en_medio_falla_por_la_numeracion(self):
        with mock.patch.object(badajoz_bop, "archive", return_value=DAYS[:8] + DAYS[9:]), \
                mock.patch.object(badajoz_bop, "scan", side_effect=issue):
            with self.assertRaisesRegex(ProvincialCoverageError, "discontinuos"):
                badajoz_bop.audit(END)

    def test_caceres(self):
        before = [date(2026, 11, d) for d in range(1, 27) if date(2026, 11, d).weekday() < 5]

        def load(service, params):
            return [{"diaBop": d.day, "idBoletin": 900 + i} for i, d in enumerate(before + DAYS)
                    if d.month == params["mes"]]
        with mock.patch.object(caceres_bop, "load", side_effect=load):
            self.assertEqual([d for d, _ in caceres_bop.archive(START, END)], DAYS)

    def test_avila(self):
        html = "".join(f'<a href="/boletin-oficial/{d.year}/{d:%d-%m-%Y}.html">x</a>' for d in DAYS)
        with mock.patch.object(avila_bop, "load", return_value=html):
            self.assertEqual(avila_bop.issues(START, END), DAYS)

    def test_doe(self):
        before = [date(2026, 11, d) for d in range(1, 27) if date(2026, 11, d).weekday() < 5]

        def get(url, post=None, **kwargs):
            return "".join(f'<a href="/ultimosdoe/mostrardoe.php?fecha={d:%Y%m%d}&t=o">x</a>'
                           for d in before + DAYS if str(d.month) == post["messel"])
        with mock.patch.object(extremadura_doe, "get", side_effect=get):
            self.assertEqual([d for d, _ in extremadura_doe.calendar(START, END)], DAYS)

    def test_dogv(self):
        rows = [{"fecha": d.isoformat(), "esBis": False} for d in DAYS]
        with mock.patch.object(dogv_autonomico, "read_json", return_value=rows), \
                mock.patch.object(dogv_autonomico, "START", START), \
                mock.patch.object(dogv_autonomico, "END", END):
            self.assertEqual(dogv_autonomico.calendar()[0], DAYS)

    def audit(self, module, days, wrap, missing):
        """Ejecuta audit() con los días dados y devuelve las ediciones que acepta."""
        with mock.patch.object(module, "read_day",
                               side_effect=lambda d: wrap(issue(d)) if d in days else missing), \
                mock.patch.object(module, "publish_audit",
                                  side_effect=lambda source, province, issues, **k: issues):
            return module.audit(END)

    def test_lectores_dia_a_dia(self):
        for module, wrap, missing in ((galicia_dog, lambda x: x, None),
                                      (gipuzkoa_bog, lambda x: x, None),
                                      (galicia_ourense, lambda x: [x], [])):
            with self.subTest(module.__name__):
                self.assertEqual([x["day"] for x in self.audit(module, DAYS, wrap, missing)], DAYS)
                with self.assertRaises(ProvincialCoverageError):
                    self.audit(module, DAYS[:8] + DAYS[9:], wrap, missing)

    def test_bocyl(self):
        with mock.patch.object(cyl_bocyl, "get", return_value=""), \
                mock.patch.object(cyl_bocyl, "days_in_calendar", return_value=set(DAYS)), \
                mock.patch.object(cyl_bocyl, "scan", side_effect=issue), \
                mock.patch.object(cyl_bocyl, "publish_audit",
                                  side_effect=lambda s, p, issues, **k: issues):
            self.assertEqual(len(cyl_bocyl.audit(END)), 17)


if __name__ == "__main__":
    unittest.main()
