import unittest
from pathlib import Path

from annual_report_rag.margins import REPORTS, parse_bank, read_bank, read_pages, policy_excerpt
from annual_report_rag.verification import verify
from annual_report_rag.retriever import BM25Retriever
from annual_report_rag.models import Chunk

ROOT = Path(__file__).resolve().parents[1]


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nb, cls.boc = [read_bank(ROOT, name) for name in REPORTS]

    def test_source_tables(self):
        for bank, expected in [(self.nb, (2585537, 3056484, 47993, 53161, 9867, -4699)),
                               (self.boc, (32119060, 35092431, 448934, 440705, 42154, -50383))]:
            self.assertEqual((bank.prior.assets, bank.current.assets, bank.prior.income,
                              bank.current.income, bank.scale, bank.rate), expected)
        self.assertIn("LPR均下降0.1个百分点", policy_excerpt(ROOT))

    def test_break_even_and_replay(self):
        for b, threshold in [(self.nb, 0.06722533), (self.boc, 0.11297433)]:
            self.assertAlmostEqual(b.threshold, threshold)
            self.assertAlmostEqual(b.simulate(b.threshold), 0)
            self.assertAlmostEqual(b.simulate(b.growth), b.change)
            self.assertAlmostEqual(b.simulate(b.growth, 10), b.change - .001*b.current.assets)
            with self.assertRaises(ValueError):
                b.simulate(float("nan"))

    def test_swap(self):
        self.assertEqual(round(self.nb.simulate(self.boc.growth)/100, 2), 11.40)
        self.assertEqual(round(self.boc.simulate(self.nb.growth)/100, 2), 279.02)

    def test_bad_source(self):
        table, factors = read_pages(ROOT / REPORTS["宁波银行"][0], [19,20])
        for old, new in [("1.74%", "1.84%"), ("52,044", "52,004"), ("2025 年 2024 年", "2024 年 2025 年")]:
            with self.assertRaises(ValueError):
                parse_bank("宁波银行", table.replace(old, new), factors)
        with self.assertRaises(ValueError):
            parse_bank("宁波银行", table, factors.replace("(4,699)", "4,699"))

    def test_image_conflicts(self):
        self.assertEqual(verify(self.nb, "净息差（NIM） 1. 74% 1.86%"), (1.74,1.86))
        for line in ["净利差 1.74% 1.86%", "净息差 1.86% 1.74%", "净息差 1.74%",
                     "净息差 1.26% 1.40%", "净息差 1.74% 1.86% 1.88%"]:
            with self.assertRaises(ValueError):
                verify(self.nb, line)

    def test_colloquial_query(self):
        chunks = [Chunk(str(i), "a", "a.pdf", i, "", t) for i,t in enumerate(
            ["存贷款总额", "生息资产 净息差 净利差 利息净收入 平均付息率", "去年比上一年"])]
        self.assertIn("净息差", BM25Retriever(chunks).search("靠存贷款赚差价的空间比上一年变大还是变小？")[0].chunk.text)


    def test_damaged_pdf(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"invalid.pdf"
            path.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "无法解析"):
                read_pages(path, [17])

    def test_balance_table_keeps_loan_and_deposit_rows(self):
        from annual_report_rag.extractor import _chunk_page
        from annual_report_rag.text_utils import section_level
        text = read_pages(ROOT / REPORTS["中国银行"][0], [17])[0]
        chunks, _ = _chunk_page(lines=text.splitlines(), document_id="a", source_name="a.pdf",
                                page_number=17, initial_section_path=[], chunk_size=800, overlap=120)
        hits = BM25Retriever(chunks).search("贷款收益率和存款付息率分别下降多少？", 2)
        table = next(item.chunk.text for item in hits if "发放贷款和垫款" in item.chunk.text and "2.96%" in item.chunk.text)
        for value in ("吸收存款","1.64%", "1.99%", "3.56%", "2025 年 2024 年"):
            self.assertIn(value, table)
        self.assertIsNone(section_level("441.5 万亿元，比上年末增长 8.2%。"))
        self.assertEqual(section_level("1.2 利息净收入"), 4)
