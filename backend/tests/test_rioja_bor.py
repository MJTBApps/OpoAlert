import unittest,sys
from pathlib import Path
from datetime import date,timedelta
from unittest import mock
from urllib.parse import urlsplit,parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from defusedxml import ElementTree as ET
import rioja_bor
from provincial_common import ProvincialCoverageError

def workdays(first,last):
 d=first
 while d<=last:
  if d.weekday()<5:yield d
  d+=timedelta(days=1)

def fake_calendar(editions):
 """editions: {(año, mes): [(día, número), ...]} -> fetch() simulado de tipo=3."""
 def fetch(url,pdf=False,attempts=3):
  q=parse_qs(urlsplit(url).query)
  assert q["tipo"]==["3"]
  rows=editions.get((int(q["anio"][0]),int(q["mes"][0])),[])
  xml="<aplication status='ok'>"+"".join(
   f'<day value="{d.strftime("%d/%m/%Y")}" numero="{n}"/>' for d,n in rows)+"</aplication>"
  return ET.fromstring(xml)
 return fetch

def numbered(days,first):
 return [(d,first+i) for i,d in enumerate(days)]

class RiojaCalendarTest(unittest.TestCase):
 def test_months_cross_year(self):
  self.assertEqual(rioja_bor.months(date(2025,12,17),date(2026,1,15)),[(2025,12),(2026,1)])
  self.assertEqual(rioja_bor.months(date(2026,10,1),date(2026,10,30)),[(2026,10)])

 def test_year_change_numbering_restarts(self):
  dec=numbered([d for d in workdays(date(2025,12,1),date(2025,12,31)) if d!=date(2025,12,25)],233)
  jan=numbered([d for d in workdays(date(2026,1,2),date(2026,1,31)) if d!=date(2026,1,6)],1)
  with mock.patch.object(rioja_bor,"fetch",fake_calendar({(2025,12):dec,(2026,1):jan})):
   items=rioja_bor.calendar(date(2026,1,15))
  self.assertEqual(items[0][0],date(2025,12,17))
  self.assertEqual(items[-1],(date(2026,1,15),9))
  self.assertIn((date(2026,1,2),1),items)

 def test_gap_in_numbering_fails(self):
  oct_=numbered(list(workdays(date(2026,10,1),date(2026,10,30))),189)
  del oct_[5]
  with mock.patch.object(rioja_bor,"fetch",fake_calendar({(2026,10):oct_})):
   with self.assertRaises(ProvincialCoverageError):rioja_bor.calendar(date(2026,10,30))

 def test_stale_calendar_fails(self):
  oct_=numbered(list(workdays(date(2026,10,1),date(2026,10,22))),189)
  with mock.patch.object(rioja_bor,"fetch",fake_calendar({(2026,10):oct_})):
   with self.assertRaises(ProvincialCoverageError):rioja_bor.calendar(date(2026,10,30))

 def test_pdf_url_only_official_viewer(self):
  url=rioja_bor.pdf_url("42998127-1-PDF-580507")
  self.assertTrue(url.startswith("https://ias1.larioja.org/boletin/Bor_Boletin_visor_Servlet?"))
  with self.assertRaises(ProvincialCoverageError):rioja_bor.pdf_url("../x")

PAGE=("BOLETÍN OFICIAL DE LA RIOJA\nNúm.223\nMiércoles, 18 de noviembre de 2026\nPágina 19462\n"
 "II.AUTORIDADES Y PERSONAL\nUNIVERSIDAD DE LA RIOJA\nTÉCNICO/A: convocatoria para la contratación como personal\n"
 "indefinido del Proyecto PID2024-157613OB-C21. SPARKS\n202611160125711\nII.1284\n"
 +"Resolución￿1821/2026,￿de￿10￿de￿noviembre￿de￿la￿Rectora "*8)
HEAD=ET.fromstring("<cabecera><romano_letra>II</romano_letra><numero_anuncio>1284</numero_anuncio></cabecera>")
NOTICE={"id":"RI-2026-x","date":"18/11/2026","bulletin":"223","entity":"UNIVERSIDAD DE LA RIOJA",
 "title":"TÉCNICO/A: convocatoria para la contratación como personal indefinido del Proyecto PID2024-157613OB-C21. SPARKS"}

class RiojaEmptyBodyTest(unittest.TestCase):
 """17/12/2026: la API dio vacío el texto íntegro de BOR 223 (18/11/2026) II.1284."""
 def test_pdf_confirms_notice(self):
  self.assertTrue(rioja_bor.pdf_identity_ok(PAGE,NOTICE,HEAD))

 def test_pdf_of_other_bulletin_or_notice_fails(self):
  self.assertFalse(rioja_bor.pdf_identity_ok(PAGE.replace("Núm.223","Núm.224"),NOTICE,HEAD))
  self.assertFalse(rioja_bor.pdf_identity_ok(PAGE.replace("18 de noviembre","19 de noviembre"),NOTICE,HEAD))
  self.assertFalse(rioja_bor.pdf_identity_ok(PAGE.replace("II.1284","II.12845"),NOTICE,HEAD))
  self.assertFalse(rioja_bor.pdf_identity_ok(PAGE.replace("SPARKS","OTRO"),NOTICE,HEAD))
  self.assertFalse(rioja_bor.pdf_identity_ok(PAGE.replace("UNIVERSIDAD DE LA RIOJA","AYUNTAMIENTO"),NOTICE,HEAD))
  self.assertFalse(rioja_bor.pdf_identity_ok(PAGE[:300],NOTICE,HEAD))

 def test_empty_body_without_pdf_confirmation_fails(self):
  xml=("<aplication><anuncio><cabecera><fecha>18-11-2026</fecha><numero_bor>223</numero_bor>"
   "<romano_letra>II</romano_letra><organo>UNIVERSIDAD DE LA RIOJA</organo>"
   f"<titulo>{NOTICE['title']}</titulo><numero_anuncio>1284</numero_anuncio></cabecera>"
   "<contenido tipo='html'>\n</contenido></anuncio></aplication>")
  n=dict(NOTICE,url=rioja_bor.pdf_url("43390274-1-PDF-580973"),officialHtml="x")
  with mock.patch.object(rioja_bor,"fetch",return_value=ET.fromstring(xml)), \
       mock.patch.object(rioja_bor,"verify_pdf_identity",side_effect=ProvincialCoverageError("no")) as v:
   with self.assertRaises(ProvincialCoverageError):rioja_bor.verify_notice(n)
  v.assert_called_once()

if __name__=="__main__":unittest.main()
