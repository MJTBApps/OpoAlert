import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import contextlib  # noqa: E402
import io  # noqa: E402

import plazo_fin  # noqa: E402
from plazo_fin import (  # noqa: E402
    REGIONAL_HOLIDAYS, REGIONAL_SOURCES, boe_community, easter, end_for, estimate_end, feed_communities,
    national_holidays, starts_with_own_bulletin)
from plazos import add_end_dates, notice_communities, problem  # noqa: E402


class StartTest(unittest.TestCase):
    def test_own_bop(self):
        t = ("El plazo de presentación de las instancias será de veinte días hábiles contados a partir "
             "del día siguiente al de la publicación en el “Boletín Oficial de la Provincia”.")
        self.assertTrue(starts_with_own_bulletin("huesca_bop.json", t))

    def test_boe_in_a_bop_is_not_own(self):
        t = ("El plazo será de diez días hábiles, contados a partir del siguiente al de la publicación "
             "del extracto de la convocatoria en el Boletín Oficial del Estado.")
        self.assertFalse(starts_with_own_bulletin("convocatorias.json", t))
        self.assertTrue(starts_with_own_bulletin("boe.json", t))

    def test_two_bulletins_named(self):
        t = ("Plazo de veinte días naturales a contar desde el día siguiente a la publicación en el BOP "
             "y en el Boletín Oficial del Estado.")
        self.assertFalse(starts_with_own_bulletin("toledo_bop.json", t))

    def test_last_publication(self):
        t = ("El termini serà de vint dies hàbils comptats a partir de l’endemà de la darrera publicació "
             "de l’anunci al BOPB.")
        self.assertFalse(starts_with_own_bulletin("barcelona_bop.json", t))

    def test_this_notice_without_bulletin(self):
        t = ("Las solicitudes se presentarán en el plazo de diez días naturales a contar desde el día "
             "siguiente a la publicación de este anuncio.")
        self.assertTrue(starts_with_own_bulletin("zamora_bop.json", t))

    def test_cut_quote_or_unknown_feed(self):
        t = ("…plazo de diez días hábiles a contar desde el día siguiente a la publicación de este anuncio "
             "en el Boletín Oficial de…")
        self.assertFalse(starts_with_own_bulletin("ciudad_real_bop.json", t))
        ok = "Plazo de diez días hábiles desde el día siguiente a la publicación de este anuncio."
        self.assertFalse(starts_with_own_bulletin("barcelona.json", ok))  # CIDO: catálogo, no boletín

    def test_other_regional_bulletin(self):
        t = ("El termini de presentació de sol·licituds és de vint dies hàbils, comptats des de l’endemà de "
             "la publicació de la convocatòria en el Diari Oficial de la Generalitat de Catalunya.")
        self.assertFalse(starts_with_own_bulletin("girona_bop.json", t))
        self.assertTrue(starts_with_own_bulletin("cataluna_dogc.json", t))


class EndTest(unittest.TestCase):
    def test_easter(self):
        self.assertEqual(easter(2026), date(2026, 4, 5))
        self.assertEqual(easter(2027), date(2027, 3, 28))

    def test_working_days_skip_weekends_and_national_holidays(self):
        self.assertEqual(estimate_end(date(2026, 11, 7), 10, "hábiles"), date(2026, 11, 20))
        # 8/12 es fiesta nacional; 6/12 cae en domingo.
        self.assertEqual(estimate_end(date(2026, 11, 13), 20, "hábiles"), date(2026, 12, 14))
        # Viernes Santo 2027: 26/3.
        self.assertEqual(estimate_end(date(2027, 3, 22), 4, "hábiles"), date(2027, 3, 29))

    def test_calendar_days(self):
        self.assertEqual(estimate_end(date(2026, 11, 12), 20, "naturales"), date(2026, 12, 2))

    def test_rejects_odd_values(self):
        self.assertIsNone(estimate_end(date(2026, 1, 1), 0, "hábiles"))
        self.assertIsNone(estimate_end(date(2026, 1, 1), 10, "meses"))

    def test_end_for_and_plazos_file(self):
        item = {"days": 10, "kind": "naturales", "page": 1,
                "text": "Plazo de diez días naturales desde el día siguiente a la publicación de este anuncio."}
        self.assertEqual(end_for("soria_bop.json", item, date(2026, 11, 20)), "2026-11-30")
        self.assertIsNone(end_for("soria_bop.json", item, None))
        items = {"https://x.es/a.pdf": dict(item, hasta="2000-01-01")}
        add_end_dates("soria_bop.json", items, {"https://x.es/a.pdf": date(2026, 11, 20)})
        self.assertEqual(items["https://x.es/a.pdf"]["hasta"], "2026-11-30")
        self.assertIsNone(problem("https://x.es/a.pdf", items["https://x.es/a.pdf"], {"https://x.es/a.pdf"}))
        self.assertEqual(problem("https://x.es/a.pdf", dict(item, hasta="30/11"), {"https://x.es/a.pdf"}),
                         "fecha estimada no válida")



BOE_TEXT = ("El plazo de presentación de solicitudes será de veinte días hábiles contados a partir del día "
            "siguiente al de la publicación de este extracto en el «Boletín Oficial del Estado».")


class RegionalHolidaysTest(unittest.TestCase):
    def test_fortuna_murcia(self):
        """BOE-A-2026-24163: el 7/12/2026 es fiesta en Murcia (traslado del 6/12, domingo)."""
        notice = {"url": "https://www.boe.es/boe/dias/2026/11/18/pdfs/BOE-A-2026-24163.pdf",
                  "entity": "Ayuntamiento de Fortuna (Murcia)", "date": "18/11/2026"}
        feed = {"notices": [notice]}
        items = {notice["url"]: {"days": 20, "kind": "hábiles", "page": 1, "text": BOE_TEXT}}
        add_end_dates("boe.json", items, {notice["url"]: date(2026, 11, 18)}, notice_communities("boe.json", feed))
        self.assertEqual(items[notice["url"]]["hasta"], "2026-12-18")
        # Sin saber la comunidad, como antes.
        self.assertEqual(end_for("boe.json", items[notice["url"]], date(2026, 11, 18)), "2026-12-17")

    def test_librilla_calendar_days_unchanged(self):
        """BOE-A-2026-25055: 20 días naturales; los festivos no cambian nada."""
        item = {"days": 20, "kind": "naturales", "page": 1, "text": BOE_TEXT.replace("hábiles", "naturales")}
        self.assertEqual(end_for("boe.json", item, date(2026, 11, 28), "Región de Murcia"), "2026-12-18")

    def test_boe_without_province_only_national(self):
        for entity in ("Universidad de Murcia", "MINISTERIO DE DEFENSA", "Ayuntamiento de Palencia", "UNIVERSIDADES",
                       "Ayuntamiento de Fortuna (Región imaginaria)", "Ayuntamiento de A (Madrid) y de B (Toledo)", ""):
            self.assertIsNone(boe_community(entity), entity)
        notice = {"url": "https://www.boe.es/a.pdf", "entity": "Universidad de Murcia"}
        communities = notice_communities("boe.json", {"notices": [notice]})
        item = {"days": 20, "kind": "hábiles", "page": 1, "text": BOE_TEXT}
        self.assertEqual(end_for("boe.json", item, date(2026, 11, 18), communities[notice["url"]]), "2026-12-17")

    def test_boe_communities(self):
        cases = {
            "Ayuntamiento de Soneja (Castellón/Castelló)": "Comunidad Valenciana",
            "Ayuntamiento de Valencia de Don Juan (León)": "Castilla y León",
            "Diputación Provincial de Cádiz": "Andalucía",
            "Cabildo Insular de Tenerife (Santa Cruz de Tenerife)": "Canarias",
            "Consejo Insular de Mallorca": "Illes Balears",
            "COMUNIDAD AUTÓNOMA DEL PRINCIPADO DE ASTURIAS": "Principado de Asturias",
            "COMUNITAT VALENCIANA": "Comunidad Valenciana",
            "COMUNIDAD FORAL DE NAVARRA": "Comunidad Foral de Navarra",
        }
        for entity, community in cases.items():
            self.assertEqual(boe_community(entity), community, entity)

    def test_bulletin_feeds_take_their_community(self):
        communities = feed_communities()
        self.assertEqual(communities["murcia_borm.json"], "Región de Murcia")
        self.assertEqual(communities["convocatorias.json"], "Comunidad Valenciana")
        self.assertEqual(communities["lleida_bop.json"], "Cataluña")
        self.assertNotIn("boe.json", communities)
        for feed in set(plazo_fin.OWN) | plazo_fin.BOP_FEEDS:
            if feed != "boe.json":
                self.assertIn(communities.get(feed), REGIONAL_HOLIDAYS[2026], feed)
        # 7/12/2026 es fiesta en Aragón: un plazo del BOA se alarga un día (sin ella, el 9/12).
        item = {"days": 5, "kind": "hábiles", "page": 1,
                "text": "Plazo de cinco días hábiles desde el día siguiente a la publicación de este anuncio."}
        items = {"https://x.es/a.pdf": dict(item)}
        add_end_dates("aragon_boa.json", items, {"https://x.es/a.pdf": date(2026, 12, 1)},
                      notice_communities("aragon_boa.json", {"n": [{"url": "https://x.es/a.pdf"}]}))
        self.assertEqual(items["https://x.es/a.pdf"]["hasta"], "2026-12-10")

    def test_year_without_calendar_uses_national_and_warns(self):
        year = max(REGIONAL_HOLIDAYS) + 1
        plazo_fin.MISSING_YEARS.clear()
        start = date(year, 12, 1)
        self.assertEqual(estimate_end(start, 10, "hábiles", "Región de Murcia"), estimate_end(start, 10, "hábiles"))
        self.assertIn(year, plazo_fin.MISSING_YEARS)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            plazo_fin.warn_missing_years()
        self.assertIn(f"::warning::Sin calendario autonómico de {year}", out.getvalue())
        plazo_fin.MISSING_YEARS.clear()

    def test_calendars_are_complete_and_cited(self):
        self.assertEqual(set(REGIONAL_HOLIDAYS), set(REGIONAL_SOURCES))
        for year, calendar in REGIONAL_HOLIDAYS.items():
            self.assertEqual(len(calendar), 19, year)  # 17 comunidades, Ceuta y Melilla
            self.assertIn("boe.es", REGIONAL_SOURCES[year])
            for community, days in calendar.items():
                found = {date(year, m, d) for m, d in days}
                self.assertEqual(len(found), len(days), community)
                # Las fiestas nacionales no sustituibles que no caen en domingo están en todas.
                self.assertLessEqual({d for d in national_holidays(year) if d.weekday() < 6}, found, community)


if __name__ == "__main__":
    unittest.main()
