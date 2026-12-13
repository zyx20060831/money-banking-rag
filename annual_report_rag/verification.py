"""Read one cropped NIM row. Never let OCR silently replace audited inputs."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import fitz
from PIL import Image, UnidentifiedImageError
from io import BytesIO

from .margins import Bank, REPORTS


def sample(root: Path, name: str) -> bytes:
    filename, page = REPORTS[name]
    box = (71, 572, 520, 588) if name == "宁波银行" else (24, 572, 430, 588)
    with fitz.open(root / filename) as doc:
        return doc[page - 1].get_pixmap(clip=fitz.Rect(box), matrix=fitz.Matrix(3, 3)).tobytes("png")


def validate_image(image: bytes) -> None:

    try:
        with Image.open(BytesIO(image), formats=["PNG", "JPEG"]) as im:
            if im.width * im.height > 6000000:
                raise ValueError("请只截取净息差一行，图片需小于 600 万像素。")
            im.load()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError("图片读取失败，请使用 PNG 或 JPEG。") from exc


def scan(image: bytes) -> str:
    from rapidocr_onnxruntime import RapidOCR

    validate_image(image)
    rows, _ = RapidOCR(intra_op_num_threads=2)(image)
    return " ".join(str(r[1]) for r in sorted(rows or [], key=lambda item: item[0][0][0]))


def verify(bank: Bank, text: str) -> tuple[float, float]:
    line = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).upper()
    match = re.fullmatch(r"净息差(?:\(NIM\)|NIM)?(\d\.\d{2})%(\d\.\d{2})%(?:\(\d+\)BPS)?", line)
    if not match:
        raise ValueError("需要单独一行，含“净息差”和两列百分数，按 2025、2024 年排列。请核对原图。")
    current, prior = map(float, match.groups())
    if any(abs(value - year.disclosed * 100) > 1e-6 for value, year in
           [(current, bank.current), (prior, bank.prior)]):
        raise ValueError("与所选银行年报不符，请检查银行、年份顺序和小数点。")
    return current, prior

def original_table(root: Path, name: str, factors: bool) -> bytes:
    filename, page = REPORTS[name]
    if name == "宁波银行":
        page += int(factors)
        box = (70, 65, 522, 327) if factors else (70, 275, 522, 592)
    else:
        box = (20, 321, 575, 592)
    with fitz.open(root / filename) as doc:
        return doc[page - 1].get_pixmap(clip=fitz.Rect(box), matrix=fitz.Matrix(2, 2)).tobytes("png")
