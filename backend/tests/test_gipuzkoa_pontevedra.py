import unittest,sys
from pathlib import Path
from datetime import date,timedelta
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import gipuzkoa_bog as gp
import galicia_pontevedra as po
from provincial_common import ProvincialCoverageError

class GipuzkoaSinBoletinTest(unittest.TestCase):
    def test_dia_sin_numero_es_dia_sin_boletin(self):
        html=b'<div id="sumario"><h2>Bolet\xc3\xadn \r\n\t\t 11-11-2026</h2></div>'+b" "*100
        with mock.patch.object(gp,"request",return_value=html):
            self.assertIsNone(gp.read_day(date(2026,11,11)))
    def test_fecha_sin_numero_de_otro_dia_falla(self):
        html=b'<div id="sumario"><h2>Bolet\xc3\xadn 10-11-2026</h2></div>'
        with mock.patch.object(gp,"request",return_value=html):
            with self.assertRaises(ProvincialCoverageError):gp.read_day(date(2026,11,11))

class PontevedraNombrePdfTest(unittest.TestCase):
    def test_sufijo_largo(self):
        self.assertTrue(po.same_notice("2026078647","20260786471507798201515392787"))
        self.assertTrue(po.same_notice("2026078647","2026078647"))
        self.assertFalse(po.same_notice("2026078647","2026078648"))
        self.assertFalse(po.same_notice("2026078647","20260786471"))
        self.assertFalse(po.same_notice("2026078647","20260786481507798201515392787"))


class PontevedraBoletinDeOtroAnoTest(unittest.TestCase):
    """13/12/2026: para el 11/12/2026 el portal sirve el BOPPO 237 del 11/12/2025."""
    def page(self, header):
        from bs4 import BeautifulSoup
        return BeautifulSoup(f"<h2>BOPPO número 237</h2><p>{header} - Descargar sumario</p>", "html.parser")

    def test_mismo_dia_de_otro_ano_falla_en_un_intento(self):
        html = self.page("BOPPO número 237 xoves, 11 de decembro de 2025")
        with mock.patch.object(po, "request", return_value=html):
            with self.assertRaises(ProvincialCoverageError):
                po.read_day_once(date(2026, 12, 11))

    def test_otro_ano_y_luego_el_bueno_lee_el_bueno(self):
        """15/12/2026: el portal alterna el boletín de 2025 y el BOPPO 239 de 2026."""
        old = self.page("BOPPO número 237 xoves, 11 de decembro de 2025")
        good = self.page("BOPPO número 239 venres, 11 de decembro de 2026")
        with mock.patch.object(po, "request", side_effect=[old, good]), \
             mock.patch.object(po.time, "sleep"):
            with self.assertRaises(ProvincialCoverageError) as ctx:
                po.read_day(date(2026, 12, 11))
        # El bueno ya no es «de otro año»: llega a leer los anuncios (aquí no hay).
        self.assertIn("sin anuncios", str(ctx.exception))

    def test_siempre_otro_ano_es_dia_sin_boletin(self):
        old = self.page("BOPPO número 237 xoves, 11 de decembro de 2025")
        with mock.patch.object(po, "request", return_value=old), \
             mock.patch.object(po.time, "sleep"):
            self.assertIsNone(po.read_day(date(2026, 12, 11)))

    def test_otra_fecha_del_mismo_ano_sigue_fallando(self):
        html = self.page("BOPPO número 237 mércores, 9 de decembro de 2026")
        with mock.patch.object(po, "request", return_value=html):
            with self.assertRaises(ProvincialCoverageError):
                po.read_day_once(date(2026, 12, 11))


class PontevedraBoletinDeOtroDiaTest(unittest.TestCase):
    """30/12/2026: para el 24 y el 25/12 el portal sirve el BOPPO 1 del 2/1 o el 248 del 28/12."""
    page = PontevedraBoletinDeOtroAnoTest.page

    def read(self, header, day):
        with mock.patch.object(po, "request", return_value=self.page(header)), \
             mock.patch.object(po.time, "sleep"):
            return po.read_day(day)

    def edition(self, day, number):
        return {"day": day, "number": str(number)}

    def test_otro_dia_queda_sin_acreditar(self):
        for header in ("BOPPO número 1 venres, 2 de xaneiro de 2026",
                       "BOPPO número 248 luns, 28 de decembro de 2026"):
            self.assertEqual(self.read(header, date(2026, 12, 24)),
                             {"day": date(2026, 12, 24), "unproven": True})

    def test_cabecera_sin_fecha_sigue_fallando(self):
        with self.assertRaises(ProvincialCoverageError):
            self.read("BOPPO número 248 sen data", date(2026, 12, 24))

    def test_festivo_y_hoy_valen(self):
        items = [self.edition(date(2026, 12, 23), 247)]
        po.check_unproven(date(2026, 12, 24), items, date(2026, 12, 30))
        po.check_unproven(date(2026, 12, 30), items, date(2026, 12, 30))

    def test_laborable_solo_con_numeros_seguidos(self):
        day, end = date(2026, 11, 18), date(2026, 11, 30)
        before = self.edition(date(2026, 11, 17), 220)
        po.check_unproven(day, [before, self.edition(date(2026, 11, 19), 221)], end)
        for items in ([before, self.edition(date(2026, 11, 19), 222)], [before]):
            with self.assertRaises(ProvincialCoverageError):
                po.check_unproven(day, items, end)

    def test_primer_dia_de_la_ventana_lee_la_edicion_anterior(self):
        day, end = date(2026, 11, 18), date(2026, 12, 17)
        items = [self.edition(date(2026, 11, 19), 221)]
        with mock.patch.object(po, "read_day", return_value=self.edition(date(2026, 11, 17), 220)):
            po.check_unproven(day, items, end)
        with mock.patch.object(po, "read_day", return_value=self.edition(date(2026, 11, 17), 219)):
            with self.assertRaises(ProvincialCoverageError):
                po.check_unproven(day, items, end)

    def test_auditoria_falla_si_falta_un_boletin(self):
        """Un festivo tampoco puede esconder un boletín: lo detecta la numeración."""
        def fake(day, skip):
            if day.weekday() >= 5: return None
            if day in (date(2026, 12, 24), date(2026, 12, 25)): return {"day": day, "unproven": True}
            fake.n += 1 + (skip and day == date(2026, 12, 28))
            return self.edition(day, fake.n)
        for skip in (False, True):
            fake.n = 230
            days = {}
            for i in range(30):
                d = date(2026, 12, 1) + timedelta(days=i)
                days[d] = fake(d, skip)
            with mock.patch.object(po, "read_day", side_effect=days.get), \
                 mock.patch.object(po, "publish_audit", return_value="ok"):
                if skip:
                    with self.assertRaises(ProvincialCoverageError):
                        po.audit(today=date(2026, 12, 30))
                else:
                    self.assertEqual(po.audit(today=date(2026, 12, 30)), "ok")
