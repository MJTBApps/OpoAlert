import hashlib,ssl,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import badajoz_bop

class BadajozCertificadoTest(unittest.TestCase):
    """24/12/2026: el portal envía el intermedio RSA con un certificado ECC."""
    def test_intermedio_oficial_sin_alterar(self):
        pem=badajoz_bop.INTERMEDIATE.read_text()
        self.assertIn("BEGIN CERTIFICATE",pem)
        self.assertEqual(hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest(),badajoz_bop.INTERMEDIATE_SHA256)
    def test_paquete_incluye_certifi_y_el_intermedio(self):
        import certifi
        bundle=Path(badajoz_bop.ca_bundle()).read_text()
        self.assertTrue(bundle.startswith(Path(certifi.where()).read_text()))
        self.assertIn(badajoz_bop.INTERMEDIATE.read_text().strip(),bundle)
    def test_la_sesion_verifica_certificados(self):
        s=badajoz_bop.session()
        self.assertEqual(s.verify,badajoz_bop.ca_bundle())
        ctx=ssl.create_default_context(cafile=s.verify)
        self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

if __name__=="__main__":unittest.main()
