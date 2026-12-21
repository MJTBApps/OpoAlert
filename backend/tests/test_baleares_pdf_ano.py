"""BOIB: enlaces PDF con un año que no es el del boletín (20-21/12/2026)."""
import sys,unittest
from datetime import date
from pathlib import Path
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import baleares_boib as b
from provincial_common import ProvincialCoverageError

DAY=date(2026,12,15)
HEAD="Núm. 160\n15 de diciembre de 2026\nFascículo 370 - Sec. V. - Pág. 73899\n"

def fake_pdf(text):
    import pymupdf
    doc=pymupdf.open();page=doc.new_page();page.insert_text((50,72),text)
    data=doc.tobytes();doc.close();return data

class PdfYearTest(unittest.TestCase):
    def test_validate_marks_other_year(self):
        self.assertFalse(b.validate_pdf_url("https://www.caib.es/eboibfront/pdf/es/2026/160/1235282",160,DAY))
        self.assertTrue(b.validate_pdf_url("https://www.caib.es/eboibfront/pdf/es/2025/160/1235282",160,DAY))
        self.assertTrue(b.validate_pdf_url("https://www.caib.es/eboibfront/pdf/es/2018/152/1233910",152,date(2026,11,26)))
        for bad in ("https://www.caib.es/eboibfront/pdf/es/2026/161/1235282",   # otro número
                    "https://www.caib.es/eboibfront/pdf/es/2027/160/1235282",   # año futuro
                    "https://www.caib.es/eboibfront/pdf/es/1999/160/1235282"):
            with self.assertRaises(ProvincialCoverageError):b.validate_pdf_url(bad,160,DAY)

    def test_pdf_matches_number_and_date(self):
        self.assertTrue(b.pdf_matches(fake_pdf(HEAD),160,DAY))
        self.assertFalse(b.pdf_matches(fake_pdf(HEAD),161,DAY))
        self.assertFalse(b.pdf_matches(fake_pdf(HEAD),160,date(2026,12,16)))
        self.assertFalse(b.pdf_matches(b"<!DOCTYPE html><title>Manteniment",160,DAY))

    def test_maintenance_page_uses_other_year_if_pdf_confirms(self):
        good=fake_pdf(HEAD)
        url="https://www.caib.es/eboibfront/pdf/es/2026/160/1235282"
        served={"https://www.caib.es/eboibfront/pdf/es/2025/160/1235282":good}
        with mock.patch.object(b,"check_pdf",side_effect=ProvincialCoverageError("archivo no es PDF original")),\
             mock.patch.object(b,"download_pdf",side_effect=lambda u:served.get(u)),\
             mock.patch.object(b.time,"sleep"):
            self.assertEqual(b.resolve_pdf((url,160,DAY,False)),
                             "https://www.caib.es/eboibfront/pdf/es/2025/160/1235282")
            # Otro año enlazado por el portal: vale si el PDF confirma número y fecha.
            self.assertEqual(b.resolve_pdf(("https://www.caib.es/eboibfront/pdf/es/2025/160/1235282",160,DAY,True)),
                             "https://www.caib.es/eboibfront/pdf/es/2025/160/1235282")

    def test_fails_if_no_pdf_confirms(self):
        url="https://www.caib.es/eboibfront/pdf/es/2026/160/1235282"
        other=fake_pdf("Núm. 159\n12 de diciembre de 2026\n")
        with mock.patch.object(b,"check_pdf",side_effect=ProvincialCoverageError("archivo no es PDF original")),\
             mock.patch.object(b,"download_pdf",return_value=other),\
             mock.patch.object(b.time,"sleep"):
            with self.assertRaises(ProvincialCoverageError):b.resolve_pdf((url,160,DAY,False))

    def test_eli_link_failure_is_not_rescued(self):
        url="https://www.caib.es/eboibfront/eli/es-ib-01070504/odnz/2026/12/05/(2)/dof/spa/pdf"
        with mock.patch.object(b,"check_pdf",side_effect=ProvincialCoverageError("PDF no disponible")),\
             mock.patch.object(b,"download_pdf") as dl:
            with self.assertRaises(ProvincialCoverageError):b.resolve_pdf((url,160,DAY,False))
            dl.assert_not_called()

if __name__=="__main__":unittest.main()
