"""Ventana del historico de BOP Valencia sin ningun boletin (domingo 6/12/2026).

Desde que las ventanas no cruzan de mes, la ultima puede ser solo un domingo.
Su ficha no llevaba requestedStart y validar_feed.py rechazaba el feed
(«Ventana 7.requestedStart: fecha ISO invalida: None»).
"""
import copy
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from validar_feed import validate_feed, FeedValidationError
from history import empty_window_chunk, publication_windows
from bop_full import CoverageError


def fixture():
    return json.loads((ROOT / 'backend/tests/fixture_feed_2026_10_28.json')
                      .read_text(encoding='utf-8'))


def validate(data):
    return validate_feed(data, expected_end=date(2026, 10, 28),
                         now=datetime(2026, 10, 28, 12, tzinfo=timezone.utc))


class VentanaVaciaTests(unittest.TestCase):
    def split_sunday(self, chunk):
        """Divide la ventana 4-8/10 en domingo 4/10 (vacia) y 5-8/10."""
        data = fixture()
        chunks = data['historyCoverage']['chunks']
        second = chunks[1]
        self.assertEqual(second['requestedStart'], '2026-10-04')
        second['requestedStart'] = '2026-10-05'
        second['nonPublicationDates'] = []
        chunks.insert(1, chunk)
        return data

    def sunday_window(self):
        return {'requestedStart': date(2026, 10, 4), 'requestedEnd': date(2026, 10, 4),
                'start': None, 'end': None, 'publishedDates': [],
                'nonPublicationDates': [date(2026, 10, 4)]}

    def test_ventana_de_solo_domingo_pasa_el_validador(self):
        data = self.split_sunday(empty_window_chunk(self.sunday_window()))
        report = validate(data)
        self.assertEqual(report['daysWithBulletin'], 21)

    def test_la_ficha_antigua_sin_requestedStart_sigue_fallando(self):
        old = {'start': '2026-10-04', 'end': '2026-10-04', 'pagesVisited': 0,
               'announcementsRead': 0, 'bulletins': [], 'opportunities': 0,
               'nonPublicationDates': ['2026-10-04'], 'complete': True}
        with self.assertRaises(FeedValidationError):
            validate(self.split_sunday(old))

    def test_ventana_vacia_con_resultados_se_rechaza(self):
        chunk = empty_window_chunk(self.sunday_window())
        chunk['announcementsRead'] = 5
        with self.assertRaises(FeedValidationError):
            validate(self.split_sunday(chunk))

    def test_no_se_puede_vaciar_una_ventana_con_boletin(self):
        window = self.sunday_window()
        window['publishedDates'] = [date(2026, 10, 4)]
        window['nonPublicationDates'] = []
        with self.assertRaises(CoverageError):
            empty_window_chunk(window)

    def test_ventana_vacia_debe_marcar_todos_sus_dias(self):
        window = self.sunday_window()
        window['requestedEnd'] = date(2026, 10, 5)
        with self.assertRaises(CoverageError):
            empty_window_chunk(window)

    def test_plan_real_del_6_12_2026_termina_en_ventana_vacia(self):
        first, last = date(2026, 11, 7), date(2026, 12, 6)
        published = [date(2026, 12, 4)]
        windows = publication_windows(first, last, published, 5)
        self.assertEqual(windows[-1]['requestedStart'], date(2026, 12, 6))
        self.assertIsNone(windows[-1]['start'])
        chunk = empty_window_chunk(windows[-1])
        self.assertEqual(chunk['requestedStart'], '2026-12-06')
        self.assertEqual(chunk['publishedDates'], [])


if __name__ == '__main__':
    unittest.main()
