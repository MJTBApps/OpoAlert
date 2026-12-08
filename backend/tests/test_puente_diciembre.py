"""Puente de diciembre de 2026 (lunes 7 festivo autonómico y martes 8 festivo nacional).

Ese martes fallaron once lectores: la última edición era del viernes 4 (4 días antes de
hoy, y varios lectores solo admitían 3), algunos portales responden distinto en un
festivo entre semana y la portada del BOP de Lleida listaba la edición adicional antes
que la ordinaria. Pruebas sin red.
"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from provincial_common import ProvincialCoverageError
import asturias_bopa as A
import boa_autonomico as BOA
import galicia_coruna as AC
import lleida_bop as L
import tarragona as T
from test_asturias_bopa import html as bopa_html, item as bopa_item, workdays
from test_lleida_bop import edict, JOB, OTHER

TODAY = date(2026, 12, 8)
START = TODAY - timedelta(days=29)


def bridge_workdays(first, last):
    """Días laborables sin el lunes 7 ni el martes 8 de diciembre de 2026."""
    return [d for d in workdays(first, last) if d not in (date(2026, 12, 7), date(2026, 12, 8))]


class EdgeOfFourDaysTest(unittest.TestCase):
    def keys(self, last):
        return [(d, str(216 + i)) for i, d in enumerate(bridge_workdays(START, last))]

    def test_friday_before_the_bridge_is_enough(self):
        BOA.check_issues(self.keys(date(2026, 12, 4)), START, TODAY)

    def test_five_days_without_edition_still_fails(self):
        with self.assertRaises(ProvincialCoverageError):
            BOA.check_issues(self.keys(date(2026, 12, 3)), START, TODAY)


class LleidaOrderTest(unittest.TestCase):
    def page(self, suffixes):
        day = date(2026, 12, 7)
        out = ["<html><body>"]
        for k, suffix in enumerate(suffixes):
            out.append(f"<h1> Bop número: 234/{suffix} - {day:%d/%m/%Y} </h1><ul>")
            out.append(edict(day, 234, suffix, 10000 + k, "AJUNTAMENT DE TÀRREGA (TÀRREGA)", JOB if k else OTHER))
            out.append("</ul>")
        out.append("</body></html>")
        return "".join(out)

    def test_additional_edition_listed_first(self):
        issue = L.parse_issue(self.page([1, 0]))
        self.assertEqual((issue["number"], issue["editions"], issue["read"]), (234, 2, 2))

    def test_missing_or_repeated_edition_still_fails(self):
        for suffixes in ([1, 2], [0, 0], [1, 1]):
            with self.assertRaises(ProvincialCoverageError):
                L.parse_issue(self.page(suffixes))


class AsturiasHolidayTest(unittest.TestCase):
    def not_found(self, day):
        return (f'<div id="p_p_id_{A.PORTLET}_">Consultar por fecha No se ha encontrado el boletín '
                f'del día {day:%d/%m/%Y}. Asegúrate que el día seleccionado no sea domingo ni festivo</div>')

    def test_not_found_page_is_no_bulletin(self):
        with self.assertRaises(A.NoBulletin) as ctx:
            A.parse_summary(self.not_found(TODAY), None)
        self.assertEqual(ctx.exception.day, TODAY)
        with self.assertRaises(A.NoBulletin):
            A.parse_summary(self.not_found(TODAY), TODAY)

    def test_not_found_for_another_date_fails(self):
        with self.assertRaises(ProvincialCoverageError) as ctx:
            A.parse_summary(self.not_found(TODAY), date(2026, 12, 4))
        self.assertNotIsInstance(ctx.exception, A.NoBulletin)

    def portal(self):
        days = bridge_workdays(date(2026, 10, 1), date(2026, 12, 4))
        by = {d: 180 + i for i, d in enumerate(days)}

        def loader(d):
            if d in by:
                i = days.index(d)
                return A.parse_summary(bopa_html(d, by[d], days[i - 1], [bopa_item(f"2026-{d.toordinal() % 100000:05d}")]), d)
            if d.weekday() < 5:
                return A.parse_summary(self.not_found(d), d)
            last = days[-1]
            return A.parse_summary(bopa_html(last, by[last], days[-2], [bopa_item("2026-99999")], pdfs=False), d)
        return loader

    def test_walk_from_holiday_without_latest(self):
        pages = A.walk(TODAY, None, self.portal())
        self.assertEqual(pages[-1]["day"], date(2026, 12, 4))
        self.assertEqual(pages[0]["day"], date(2026, 11, 9))

    def test_walk_fails_after_too_many_days(self):
        with self.assertRaises(ProvincialCoverageError):
            A.walk(date(2026, 12, 12), None, self.portal())


class TarragonaHolidayTest(unittest.TestCase):
    def scanner(self, missing):
        def scan(day):
            if day in missing:
                raise T.NoEdition("HTTP Error 500")
            return {"date": day, "total": 3, "pages": 1, "notices": []}
        return scan

    def test_today_and_national_holiday_without_index(self):
        h = T.build_history(30, TODAY, self.scanner({TODAY}))
        self.assertIn(TODAY.isoformat(), h["historyCoverage"]["nonPublicationDates"])
        later = T.build_history(30, date(2026, 12, 10), self.scanner({TODAY}))
        self.assertIn(TODAY.isoformat(), later["historyCoverage"]["nonPublicationDates"])

    def test_ordinary_weekday_without_index_fails(self):
        with self.assertRaises(T.NoEdition):
            T.build_history(30, TODAY, self.scanner({date(2026, 12, 2)}))

    def test_scan_day_turns_500_into_no_edition(self):
        def fetch(url):
            raise ProvincialCoverageError(f"BOPT: error descargando {url}: HTTP Error 500: Internal Server Error")
        with self.assertRaises(T.NoEdition):
            T.scan_day(TODAY, fetch)

        def timeout(url):
            raise ProvincialCoverageError(f"BOPT: error descargando {url}: timed out")
        with self.assertRaises(ProvincialCoverageError) as ctx:
            T.scan_day(TODAY, timeout)
        self.assertNotIsInstance(ctx.exception, T.NoEdition)


class CorunaHolidayTest(unittest.TestCase):
    def session(self, status):
        response = mock.Mock(status_code=status, content=b"x" * 3865)
        return mock.Mock(get=mock.Mock(return_value=response))

    def test_weekday_500_only_when_looking_for_latest(self):
        with mock.patch.object(AC, "session", return_value=self.session(500)), mock.patch.object(AC.time, "sleep"):
            self.assertIsNone(AC.get_html(TODAY, leading=True))
            with self.assertRaises(ProvincialCoverageError):
                AC.get_html(TODAY)


if __name__ == "__main__":
    unittest.main()
