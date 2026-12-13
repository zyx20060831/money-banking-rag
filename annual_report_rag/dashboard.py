"""Offline annual report comparison, Streamlit views."""
from __future__ import annotations

import csv
import io
from pathlib import Path

import streamlit as st

from .margins import Bank, REPORTS, POLICY, policy_excerpt, read_bank
from .verification import original_table, sample, scan, verify, validate_image


STYLE = """
<style>
.stMainBlockContainer {max-width:1120px;padding:2.7rem 2.4rem 4rem}
header[data-testid="stHeader"] {background:transparent;height:2.5rem}
.stApp {font-family:"Microsoft YaHei UI",sans-serif}
.mast {font-size:13px;letter-spacing:2px;color:#157568;border-bottom:1px solid #b9cdc9;
 padding-bottom:10px;margin-bottom:11px;font-weight:600}
.mast span {float:right;letter-spacing:1px}
h1 {font-size:clamp(24px,3vw,34px)!important;letter-spacing:.01em;padding:0!important}
h3 {font-size:20px!important;padding:0!important}
.ledger {font-variant-numeric:tabular-nums;border-top:3px solid #167468;padding:14px 0 4px}
.ledger strong {font-size:20px}
.ledger b {float:right;font-size:24px;line-height:1.25}
.ledger p {font-size:15px;margin:6px 0}
.rail {height:11px;background:#e6ecec;margin:16px 0 8px;position:relative}
.rail i {display:block;height:100%}
.rail span {position:absolute;height:22px;top:-6px;width:3px;background:#263e54}
.note {font-size:14px;line-height:1.8;padding:12px 18px;background:#eff5f3;color:#233f42}
div[data-testid="stTable"] {font-variant-numeric:tabular-nums}
@media(max-width:650px){.stMainBlockContainer{padding:3rem 1rem}.mast span{display:none}}
</style>"""


@st.cache_data(show_spinner=False)
def _read(root: Path, name: str, stamp: int) -> Bank:
    return read_bank(root, name)


@st.cache_data(show_spinner=False)
def _policy(root: Path, stamp: int) -> str:
    return policy_excerpt(root)


def _money(value: float) -> str:
    if abs(value) < 1e-7:
        return "0.00"
    return f"{value / 100:+,.2f}" if abs(value) >= .5 else f"{value / 100:+,.6f}"


def _amount(value: float) -> str:
    if 1e-7 <= abs(value) < .5:
        return f"{value*100:+.2f} 万元"
    return f"{_money(value)} 亿元"


def _ledger(bank: Bank, growth: float, cut: int, limit: float) -> None:
    margin = bank.current.margin - cut / 10000
    threshold = bank.prior.margin / margin - 1
    change = bank.simulate(growth, cut)
    gap = (growth - threshold) * 100
    status = "高于" if gap > 0 else "低于"
    digits = 4 if abs(gap) < .01 else 2
    distance = f"{status}持平线 {abs(gap):.{digits}f} 个百分点"
    if abs(gap) < .00005:
        distance = "已在持平线附近（差距不足 0.00005 个百分点）"
    color = "#117568" if change >= 0 else "#ad512e"
    st.markdown(f"""
<div class="ledger" style="border-color:{color}">
<strong>{bank.name}</strong><b style="color:{color}">{_amount(change)}</b>
<p>净息差　{bank.prior.disclosed:.2%} → {margin:.2%}</p>
<div class="rail"><i style="width:{growth/limit*100}%;background:{color}"></i>
<span style="left:{threshold/limit*100}%"></span></div>
<p>资产增速 <strong>{growth:.2%}</strong>　持平线 {threshold:.{digits}%}</p>
<p>{distance}</p></div>
""", unsafe_allow_html=True)


def _export(banks: list[Bank], growths: list[float], cut: int) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["银行", "2025年报PDF页", "2024日均生息资产(百万元)", "2025日均生息资产(百万元)",
                     "2024利息净收入(百万元)", "2025利息净收入(百万元)", "2024披露净息差(%)",
                     "2025披露净息差(%)", "年报规模因素(亿元)", "年报利率因素(亿元)", "实际变动(亿元)",
                     "实际增速(%)", "设定增速(%)", "净息差额外降幅(bp)", "测算净息差(%)",
                     "持平增速(%)", "测算利息净收入较2024年变动(亿元)"])
    for b, g in zip(banks, growths, strict=True):
        margin = b.current.margin - cut/10000
        result = b.simulate(g, cut)
        writer.writerow([b.name, "19、20" if b.name == "宁波银行" else "17",
                         b.prior.assets, b.current.assets, b.prior.income, b.current.income,
                         round(b.prior.disclosed*100, 2), round(b.current.disclosed*100, 2),
                         b.scale/100, b.rate/100, b.change/100, round(b.growth*100, 6),
                         round(g*100, 6), cut, round(margin*100, 8), round((b.prior.margin/margin-1)*100, 6),
                         round(result/100, 6 if abs(result) < .5 else 2)])
    return buf.getvalue().encode("utf-8-sig")


@st.cache_data(show_spinner=False)
def _table_image(root: Path, name: str, factors: bool, stamp: int) -> bytes:
    return original_table(root, name, factors)


def _breakdown(root: Path, banks: list[Bank]) -> None:
    nb = banks[0]
    loan = round((nb.prior.loan_yield - nb.current.loan_yield)*10000)
    deposit = round((nb.prior.deposit_cost - nb.current.deposit_cost)*10000)
    drop = round((nb.prior.disclosed - nb.current.disclosed)*10000)
    title = f"贷款收益率降了 {loan} 个基点，存款付息率降了 {deposit} 个，宁波银行净息差为何只降 {drop} 个？"
    with st.expander(title):
        st.write(f"直接相减得到 {loan-deposit} 个基点。可贷款收益率按贷款余额算，存款付息率按存款余额算，两边的本金不同。银行还收债券利息、付同业利息。")
        st.write("把每项利息都除以当年的日均生息资产，再比较两年。下表单位为基点，支出占比下降记为正数。")
        labels = ["贷款收入", "其他利息收入", "存款支出", "其他利息支出"]
        rows = []
        for b in banks:
            values = b.contributions()
            rows.append({"银行": b.name, **{k:f"{v:+.2f}" for k,v in zip(labels,values,strict=True)},
                         "净息差变化": f"{sum(values):+.2f}"})
        st.table(rows)
        st.caption("按年报百万元金额计算，各列独立舍入。分项包含资产负债结构变化。下方可调出原表。")
    with st.expander("核对年报原表和页码"):
        selection = st.radio("选择原表", ["宁波银行 · 第 19 页", "宁波银行 · 第 20 页", "中国银行 · 第 17 页"], horizontal=True)
        name = selection.split()[0]
        path = root / REPORTS[name][0]
        st.image(_table_image(root, name, "20 页" in selection, path.stat().st_mtime_ns),
                 caption=REPORTS[name][0])


def comparison(root: Path, banks: list[Bank]) -> None:
    st.title("净息差都降了，为何两家银行的利息净收入一增一减？")
    st.caption("2025 年利息净收入较 2024 年的变化　/　横条为日均生息资产增速，竖线为维持上年收入所需的增速。")
    scenario = st.radio("情景", ["年报实绩", "对调两行增速", "自己试算"], horizontal=True, label_visibility="collapsed")
    growths = [b.growth for b in banks]
    cut = 0
    if scenario == "对调两行增速":
        growths.reverse()
        st.caption("只交换日均生息资产增速，各行保留自己的 2025 年净息差。")
    elif scenario == "自己试算":
        left, right = st.columns(2)
        growths = [left.slider("两行日均生息资产增速（%）", 0., 30., 10., .1)/100]*2
        cut = right.slider("在各行 2025 年净息差上再降多少个基点？", 0, 30, 0)
    limit = max(.25, max(growths), max(b.prior.margin/(b.current.margin-cut/10000)-1 for b in banks)) * 1.04
    for col, b, growth in zip(st.columns(2, gap="large"), banks, growths, strict=True):
        with col:
            _ledger(b, growth, cut, limit)
    if scenario == "年报实绩":
        st.subheader("规模增长抵消了多少减收？")
        st.table([{"银行": b.name, "规模因素（亿元）": _money(b.scale), "利率因素（亿元）": _money(b.rate),
                   "合计（亿元）": _money(b.change), "年报 PDF": "第 20 页" if i == 0 else "第 17 页"}
                  for i, b in enumerate(banks)])
        st.markdown(f"宁波银行扩大规模带来的增收，足以抵消利率变化带来的减收。中行扩大规模多收了 {banks[1].scale/100:.2f} 亿元，利率变化却让它少收了 {abs(banks[1].rate)/100:.2f} 亿元，全年合计少收 {abs(banks[1].change)/100:.2f} 亿元。")
    else:
        st.subheader("试算和年报相差多少？")
        for b, g in zip(banks, growths, strict=True):
            change = b.simulate(g, cut)
            st.write(f"**{b.name}**　年报实绩 {_money(b.change)} 亿元，试算 {_amount(change)}，相差 {_amount(change-b.change)}。")
        st.caption("银行买入债券也能扩大生息资产。这里只估算利息净收入，手续费、信用减值损失等还会影响净利润。")
    with st.expander("持平线怎么算？为什么用原始金额？"):
        st.write("利息净收入 = 日均生息资产 × 净息差。用上年利息净收入除以本年净息差，就得到收入持平所需的资产规模。再除以上年日均生息资产、减 1，就是图中的持平增速。")
        st.write("每年都用当年的利息净收入除以当年的日均生息资产，算出净息差，再比较两年。图上百分数保留的小数位较少，计算时用的是未舍入的值。")
        st.table([{"银行": b.name, "年份": str(year), "日均生息资产（百万元）": f"{y.assets:,}",
                   "利息净收入（百万元）": f"{y.income:,}", "反算净息差": f"{y.margin:.5%}"}
                  for b in banks for year,y in [(2024,b.prior),(2025,b.current)]])
    _breakdown(root, banks)
    try:
        quote = _policy(root, (root / POLICY).stat().st_mtime_ns)
        st.markdown(f'<div class="note">央行在 2025 年第四季度货币政策执行报告第 28 页写道，“{quote}”。<br>LPR 变动不等于净息差变动。存款成本、资产结构和重定价时间也会影响结果，中行还涉及外币业务。</div>', unsafe_allow_html=True)
    except (OSError, ValueError, IndexError):
        st.warning("未读到央行报告第 28 页，请核对文件。")
    st.download_button("下载本次测算及原始金额 · CSV", _export(banks, growths, cut), f"两行净息差_{scenario}.csv", "text/csv")


def check_image(root: Path, banks: list[Bank]) -> None:
    st.title("只看两位小数，会算错增减方向吗？")
    st.write("可以直接用下方原图。自己截图时，只保留“净息差”一行，左列为 2025 年，右列为 2024 年。")
    selected = st.radio("选择银行", list(REPORTS), horizontal=True)
    b = next(b for b in banks if b.name == selected)
    filename, page = REPORTS[b.name]
    file = st.file_uploader("上传单行截图，或直接用下方年报原图", type=["png","jpg","jpeg"])
    raw = file.getvalue() if file else sample(root, b.name)
    if file and len(raw) > 5_000_000:
        st.warning("图片请控制在 5 MB 以内。")
        return
    st.caption("上传截图" if file else f"{filename}　/　PDF 第 {page} 页")
    try:
        validate_image(raw)
    except ValueError as exc:
        st.warning(str(exc))
        return
    st.image(raw)
    if st.button("识别并核对", type="primary"):
        try:
            with st.spinner("正在本机识别图片…"):
                line = scan(raw)
            st.text(f"OCR 读数　{line or '没有识别到文字'}")
            cur, prev = verify(b, line)
            st.success(f"两列与年报相符。净息差从 {prev:.2f}% 降到 {cur:.2f}%，下降 {round((prev-cur)*100)} 个基点。")
            st.write(f"如果直接拿截图的两位小数算持平线，结果是 {prev/cur-1:.2%}。用年报金额反算，结果是 {b.threshold:.2%}。差别来自舍入。")
            # Pick a growth rate between the two thresholds to isolate rounding.
            growth = round(((prev/cur - 1) + b.threshold) * 50, 1) / 100
            approx = b.prior.assets * ((1+growth)*cur - prev) / 100
            exact = b.simulate(growth)
            st.markdown(f"**把日均生息资产增速设为 {growth:.1%}，会得到相反的判断。** "
                        f"用截图的百分数估算两年收入，变化为 {_money(approx)} 亿元。"
                        f"改用年报金额反算的净息差，变化为 {_money(exact)} 亿元。")
            st.caption("这个假设增速特意取在两条持平线之间。回到“自己试算”，把额外降幅设为 0 即可复核。")
        except ValueError as e:
            st.warning(str(e))
        except Exception:
            st.error("图片识别失败，请检查图片和 RapidOCR 安装。")
    st.caption("只核对行名和两个百分数，不能据此判断图片来源。上传内容不会改写年报或测算输入。")


def dashboard(root: Path, page: str) -> None:
    try:
        banks = [_read(root, name, (root / filename).stat().st_mtime_ns)
                 for name, (filename, _) in REPORTS.items()]
        if page == "截图核对":
            check_image(root, banks)
        else:
            comparison(root, banks)
    except (OSError, ValueError, IndexError) as e:
        st.error(f"无法核对两份原版年报，已停止测算。{e}")
