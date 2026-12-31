import unittest,sys
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import salamanca_bop as sa
from provincial_common import ProvincialCoverageError

class SalamancaTest(unittest.TestCase):
 def test_url_follows_year(self):
  self.assertEqual(sa.pdf_url(date(2025,12,31),7),
   "https://www.lasalina.es/documentacion/bop/2025/20251231/BOP-SA-20251231-007.pdf")
  sa.official_url(sa.pdf_url(date(2027,1,4),0))
  with self.assertRaises(ProvincialCoverageError):
   sa.official_url("https://www.lasalina.es/documentacion/bop/2026/20261030/otro.pdf")
 def test_cve_con_fecha_de_siete_cifras(self):
  text="CVE: BOP-SA-20261112-001\nCVE: BOP-SA-2026112-002\nCVE: BOP-SA-20261112-003\n"
  self.assertEqual(sa.extract_entry_info(text,date(2026,11,12)),[1,2,3])
 def test_misprinted_cve_kept_in_sequence(self):
  day=date(2025,12,18)
  text=("CVE: BOP-SA-20251218-000\nUno.\nCVE: BOP-SA-20251218-001\n"
        "Dos.\nCVE: BOP-SA-20251216-002\nTres.\nCVE: BOP-SA-20251218-0003\n")
  self.assertEqual(sa.extract_entry_info(text,day),[1,2,3])
 def test_erratas_de_fecha_en_sumario_largo(self):
  # BOP 251 del 31/12/2026: 4 de 96 CVE con una fecha de plantilla (20170809).
  day=date(2026,12,31)
  def toc(total,wrong):
   return "".join(f"Anuncio.\nCVE: BOP-SA-{'20170809' if n in wrong else '20261231'}-{n:03}\n" for n in range(1,total+1))
  text=toc(96,{34,35,39,76})
  self.assertEqual(sa.extract_entry_info(text,day),list(range(1,97)))
  self.assertEqual([r["index"] for r in sa.parse_titles(text,day) if r["misprintedCve"]],[34,35,39,76])
  for total,wrong in ((20,{3,4,5,6}),(96,set(range(30,40)))):
   with self.assertRaises(ProvincialCoverageError):sa.extract_entry_info(toc(total,wrong),day)
 def test_cabecera_con_errata_en_el_dia(self):
  # BOP 236 del 09/12/2026: «Miécoles» en la cabecera del PDF.
  for head,num in (("N.º 236 • Miécoles 9 de diciembre de 2026",236),("N.º 237 • Jueves 10 de diciembre de 2026",237)):
   self.assertEqual(int(sa.ISSUE_RE.search(sa.fold(head))[1]),num)
  self.assertIsNone(sa.ISSUE_RE.search(sa.fold("N.º 236 de diciembre")))
 def test_gap_or_duplicate_rejected(self):
  day=date(2026,10,30)
  with self.assertRaises(ProvincialCoverageError):
   sa.extract_entry_info("CVE: BOP-SA-20261030-001\nCVE: BOP-SA-20261030-003\n",day)
  with self.assertRaises(ProvincialCoverageError):
   sa.extract_entry_info("CVE: BOP-SA-20261030-001\nCVE: BOP-SA-20261029-001\n",day)
 def test_calendar_new_year(self):
  days=[date(2025,12,29),date(2025,12,30),date(2025,12,31),date(2026,1,2)]
  pub=[{"day":d,"number":n} for d,n in zip(days,[249,250,251,1])]
  old=sa.MIN_ISSUES;sa.MIN_ISSUES=3
  try:
   sa.check_calendar(pub,(date(2025,12,26),248),date(2025,12,27),date(2026,1,2))
   with self.assertRaises(ProvincialCoverageError):  # edition 248 missing
    sa.check_calendar(pub,(date(2025,12,26),247),date(2025,12,27),date(2026,1,2))
  finally:sa.MIN_ISSUES=old

if __name__=="__main__":unittest.main()
