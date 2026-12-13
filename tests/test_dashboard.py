import csv
import io
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from annual_report_rag.dashboard import _export
from annual_report_rag.margins import read_bank, REPORTS
from annual_report_rag.verification import sample, scan, verify

ROOT = Path(__file__).resolve().parents[1]


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.banks = [read_bank(ROOT, name) for name in REPORTS]

    def test_interest_components(self):
        for b, expected in zip(self.banks, [(-34.07,-18.50,27.19,13.68),(-40.72,-7.68,27.34,6.87)]):
            self.assertEqual(tuple(round(x, 2) for x in b.contributions()), expected)
            self.assertAlmostEqual(sum(b.contributions()), (b.current.margin-b.prior.margin)*10000)

    def test_real_ocr_and_rounding(self):
        for b, growth, approx, actual in zip(self.banks, [.068,.112], [-.43,3.60], [.35,-3.93]):
            cur, prev = verify(b, scan(sample(ROOT,b.name)))
            self.assertEqual(round(b.prior.assets*((1+growth)*cur-prev)/10000, 2), approx)
            self.assertEqual(round(b.simulate(growth)/100, 2), actual)

    def test_csv(self):
        text = _export(self.banks, [.1,.1], 10).decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(len(rows), 3)
        self.assertEqual([r[-1] for r in rows[1:]], ["-13.7", "-405.64"])

    def test_switch_scenarios(self):
        at = AppTest.from_file(str(ROOT/"app.py"), default_timeout=15).run()
        def check(*words):
            self.assertFalse(at.exception or at.error)
            text = " ".join(m.value for m in at.markdown)
            for word in words:
                self.assertIn(word, text)
        check("+51.68", "-82.29")
        at.radio[0].set_value("对调两行增速").run()
        check("+11.40", "+279.02")
        at.radio[0].set_value("自己试算").run()
        at.slider[0].set_value(11.3).run()
        check("11.2974%", "0.0026 个百分点")
        at.slider[0].set_value(10.).run()
        at.slider[1].set_value(10).run()
        check("-13.70", "-405.64")

        at.slider[0].set_value(27.2).run()
        at.slider[1].set_value(28).run()
        check("+4.45 万元")
