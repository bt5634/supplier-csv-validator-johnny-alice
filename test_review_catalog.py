"""Tests for the offline supplier CSV validator (Speedbot practice policy)."""
import csv
import subprocess
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from review_catalog import load_rows, review  # noqa: E402

H = "case_id,row_id,product_key,title,sku,color,unit_price\n"


def decide(text):
    return list(review(load_rows(StringIO(text))))


class ValidatorTests(unittest.TestCase):
    def test_no_id_columns_use_batch_and_numbering(self):
        rows = decide("product_key,title,sku,color,unit_price\n"
                      "CASE-01,Travel pouch,P01,Navy,14.00\n"
                      "case-01,Travel bag,P02, navy ,14.0\n"
                      "CASE-02,Travel pouch,P03,Black,11.50\n")
        self.assertEqual(rows, [
            ("BATCH", "1", "CASE-01", "hold", "R3_VARIANT_COLLISION", ""),
            ("BATCH", "2", "case-01", "hold", "R3_VARIANT_COLLISION", ""),
            ("BATCH", "3", "CASE-02", "draft", "", "G-BATCH-CASE-02"),
        ])

    def test_invalid_rows_hold_locally(self):
        rows = decide(H +
                      "C1,r1,P1,T,S1,Navy,NaN\n"
                      "C1,r2,P1,T,S1,Navy,Inf\n"
                      "C1,r3,P1,T,S1,,10\n"
                      "C1,r4,P1,T,S1,Red,9.99\n")
        self.assertEqual([(r[3], r[4]) for r in rows],
                         [("hold", "R1_MISSING_FIELD")] * 3 + [("draft", "")])

    def test_sku_reuse_and_price_conflict_locality(self):
        rows = decide(H +
                      "C2,a,PA,T,SHARED,Navy,5\n"
                      "C2,b,PB,T,SHARED,Navy,5\n"
                      "C2,c,PC,T,OTHER,Navy,5\n"
                      "C2,d,PQ,T,S9,Navy,4\n"
                      "C2,e,PQ,T,S9,Navy,4.00\n"
                      "C2,f,PR,T,S8,Navy,4\n"
                      "C2,g,PR,T,S8,Navy,4.50\n")
        self.assertEqual([r[4] for r in rows],
                         ["R2_SKU_REUSED", "R2_SKU_REUSED", "",
                          "", "", "R4_PRICE_CONFLICT", "R4_PRICE_CONFLICT"])
        self.assertEqual(rows[3][5], rows[4][5])  # same draft group

    def test_precedence_r2_beats_r3(self):
        rows = decide(H +
                      "C3,a,PA,T,SX,Navy,5\n"
                      "C3,b,PB,T,SX,Navy,5\n"
                      "C3,c,PA,T,SY,navy,5\n")
        self.assertEqual([r[4] for r in rows[:2]], ["R2_SKU_REUSED"] * 2)

    def test_cli_structural_errors_exit_2(self):
        here = Path(__file__).parent
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write(H + "C4,a,P,T,S,Navy,1\nc4,A,P,T,S,Navy,1\n")
            dup = f.name
        r = subprocess.run([sys.executable, str(here / "review_catalog.py"), dup],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write("product_key,title,sku,color\nP,T,S,Navy\n")
            miss = f.name
        r = subprocess.run([sys.executable, str(here / "review_catalog.py"), miss],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
