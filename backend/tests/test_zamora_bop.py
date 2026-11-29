import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import zamora_bop  # noqa: E402
from provincial_common import ProvincialCoverageError  # noqa: E402


def edition(day, number):
    return {"day": day, "number": str(number), "read": 3, "pdf": f"pdf{number}",
            "notices": [{"id": f"ZM-{number:09d}", "date": day.strftime("%d/%m/%Y")}]}


class ZamoraAuditTest(unittest.TestCase):
    # 30 días hasta el 29/11/2026: 11 ediciones porque el lunes 2/11 fue festivo.
    DAYS = [date(2026, 11, d) for d in (27, 25, 23, 20, 18, 16, 13, 11, 9, 6, 4)]

    def run_audit(self, rows):
        with mock.patch.object(zamora_bop, "get", return_value=""), \
             mock.patch.object(zamora_bop, "listing", return_value=rows), \
             mock.patch.object(zamora_bop, "scan", side_effect=lambda t: edition(t[0], t[1])):
            return zamora_bop.audit(today=date(2026, 11, 29))

    def test_festivo_deja_once_ediciones_consecutivas(self):
        rows = [(d, 139 - i, "u") for i, d in enumerate(self.DAYS)]
        feed = self.run_audit(rows)
        self.assertEqual(feed["historyCoverage"]["issuesRead"], 11)

    def test_falta_un_numero_sigue_fallando(self):
        rows = [(d, 139 - i - (1 if i >= 5 else 0), "u") for i, d in enumerate(self.DAYS)]
        with self.assertRaises(ProvincialCoverageError):
            self.run_audit(rows)

    def test_muy_pocas_ediciones_sigue_fallando(self):
        rows = [(d, 139 - i, "u") for i, d in enumerate(self.DAYS[:9])]
        with self.assertRaises(ProvincialCoverageError):
            self.run_audit(rows)


if __name__ == "__main__":
    unittest.main()
