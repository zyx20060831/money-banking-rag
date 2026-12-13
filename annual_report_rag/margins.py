"""Two 2025 annual reports. Amounts in RMB millions, rates as fractions."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

REPORTS = {
    "宁波银行": ("002142_宁波银行_2025_年度报告.pdf", 19),
    "中国银行": ("601988_中国银行_2025_年度报告.pdf", 17),
}
POLICY = "2025年第四季度中国货币政策执行报告.pdf"


@dataclass(frozen=True)
class Year:
    assets: int
    income: int
    disclosed: float
    gross: int
    loan_income: int
    deposit_expense: int
    loan_yield: float
    deposit_cost: float

    @property
    def components(self) -> tuple[int, ...]:
        # Income positive, expenses negative. Each term uses the same denominator.
        return (self.loan_income, self.gross - self.loan_income, -self.deposit_expense,
                self.income - self.gross + self.deposit_expense)

    @property
    def margin(self) -> float:
        return self.income / self.assets


@dataclass(frozen=True)
class Bank:
    name: str
    prior: Year
    current: Year
    scale: int
    rate: int

    @property
    def growth(self) -> float:
        return self.current.assets / self.prior.assets - 1

    @property
    def threshold(self) -> float:
        return self.prior.margin / self.current.margin - 1

    @property
    def change(self) -> int:
        return self.current.income - self.prior.income

    def contributions(self) -> tuple[float, ...]:
        """Year-on-year NIM movement in basis points, including mix changes."""
        return tuple((now/self.current.assets - old/self.prior.assets)*10000
                     for now, old in zip(self.current.components, self.prior.components, strict=True))

    def simulate(self, growth: float, cut_bp: float = 0) -> float:
        """Change from 2024 income at a given asset growth and extra NIM cut."""
        margin = self.current.margin - cut_bp / 10000
        if not (math.isfinite(growth) and growth > -1 and math.isfinite(margin) and margin > 0):
            raise ValueError("请检查资产增速和净息差。")
        return self.prior.assets * (1 + growth) * margin - self.prior.income


def read_pages(path: Path, numbers: list[int]) -> list[str]:
    try:
        with pdfplumber.open(path, pages=numbers) as pdf:
            pages = [
                p.dedupe_chars(tolerance=1, extra_attrs=("fontname", "size"))
                .extract_text(x_tolerance=2, y_tolerance=3)
                for p in pdf.pages
            ]
    except OSError:
        raise
    except Exception as exc:
        # pdfminer versions wrap syntax, stream and encryption errors differently.
        raise ValueError(f"无法解析 {path.name}，请检查文件是否损坏或加密。") from exc
    if len(pages) != len(numbers) or not all(pages):
        raise ValueError(f"{path.name} 缺少指定页或文字层。")
    return pages


def _row(text: str, pattern: str) -> list[str]:
    matches = re.findall("^" + pattern + "$", text, flags=re.M)
    if len(matches) != 1:
        raise ValueError("年报表格行缺失或重复，请核对原版 PDF 的版式。")
    return list(matches[0])


def parse_bank(name: str, table: str, factors: str) -> Bank:
    nb = name == "宁波银行"
    amount = r"(\d{1,3}(?:,\d{3})*)"
    signed = r"(\(?\d{1,3}(?:,\d{3})*\)?)"
    pct = r"(\d+\.\d{2})%"
    header = re.search(r"^2025 年 2024 年.*\n项目\n平均余额 利息收支 平均利率 平均余额 利息收支 平均利率", table, re.M)
    if not header or "百万元" not in table:
        raise ValueError("未识别出 2025、2024 年的年报表头或金额单位。")
    body = table[header.end():]
    assets, debts = body.split("\n负债\n" if nb else "\n付息负债\n", 1)
    totals = " ".join([amount, amount, pct] * 2) + ("" if nb else (" " + signed) * 3)
    a = _row(assets, ("总生息资产 " if nb else "小计 ") + totals)
    d = _row(debts, ("总付息负债 " if nb else "小计 ") + totals)
    loans = _row(assets, "发放贷款[及和]垫款 " + totals)
    deposits = _row(debts, "吸收存款 " + totals)
    income = _row(debts, f"利息净收入 {amount} {amount}" + ("" if nb else (" " + signed) * 3))
    rates = _row(debts, rf"净息差(?:（NIM）)? {pct} {pct}(?: \(\d+\)Bps)?")
    parts = _row(factors, ("净利息收入变动" if nb else "利息净收入 " + amount + " " + amount) + (" " + signed) * 3)

    def number(s: str) -> int:
        if s.startswith("(") != s.endswith(")"):
            raise ValueError("表中负数括号不完整。")
        return int(s.replace(",", "").replace("(", "-").replace(")", ""))

    def year(i: int) -> Year:
        offset = 3 * i
        for row in (a, d, loans, deposits):
            balance, interest = map(number, row[offset:offset+2])
            if balance <= 0 or abs(interest/balance - float(row[offset+2])/100) > .000050001:
                raise ValueError(f"{name}利息金额与平均利率不符。")
        y = Year(number(a[offset]), number(income[i]), float(rates[i]) / 100,
                 number(a[offset+1]), number(loans[offset+1]), number(deposits[offset+1]),
                 float(loans[offset+2])/100, float(deposits[offset+2])/100)
        if y.assets <= 0 or y.income <= 0 or abs(y.margin - y.disclosed) > 0.000050001:
            raise ValueError(f"{name}净息差与金额不符，请复核表格。")
        if number(a[offset + 1]) - number(d[offset + 1]) != y.income:
            raise ValueError(f"{name}利息收支不平。")
        return y

    scale, rate, net = map(number, parts[-3:])
    bank = Bank(name, year(1), year(0), scale, rate)
    if scale + rate != net or net != bank.change:
        raise ValueError(f"{name}规模和利率两项合计与收入变动不符。")
    return bank


def read_bank(root: Path, name: str) -> Bank:
    filename, page = REPORTS[name]
    rows = read_pages(root / filename, [page, page + 1] if name == "宁波银行" else [page])
    return parse_bank(name, rows[0], rows[-1])


def policy_excerpt(root: Path) -> str:
    text = re.sub(r"\s+", "", read_pages(root / POLICY, [28])[0])
    match = re.search(r"2025年5月，下调7天期逆回购操作利率[^。]*?LPR均下降[\d.]+个百分点", text)
    if not match:
        raise ValueError("央行报告第 28 页的段落未找到。")
    return match.group()
