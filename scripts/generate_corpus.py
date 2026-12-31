"""Create a reproducible local demo or a larger, text-heavy retrieval benchmark."""

import json
import sys
from io import BytesIO
from pathlib import Path

import pymupdf as fitz
from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont


def receipt(n):
    image = Image.new("RGB", (1040, 620), "white")
    draw = ImageDraw.Draw(image)
    font_path = next(
        (
            str(p)
            for p in [
                Path("C:/Windows/Fonts/arial.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            ]
            if p.exists()
        ),
        None,
    )
    font = ImageFont.truetype(font_path, 52) if font_path else ImageFont.load_default(size=52)
    lines = ["NORTH DEPOT", f"RECEIPT {71020 + n}", "AIR FILTER", "TOTAL 125.00"]
    for i, s in enumerate(lines):
        draw.text((90, 65 + 130 * i), s, fill="#131d26", font=font)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue(), lines


def generate(root, count):
    for folder in [
        "Engineering",
        "Finance/Payroll",
        "Operations",
        "Purchasing",
        "Receipts",
        "Finance/PayrollOld",
    ]:
        (root / folder).mkdir(parents=True, exist_ok=True)
    truth = []

    def add(query, file, label, kind, reference=None):
        truth.append(dict(query=query, file=file, label=label, kind=kind, reference=reference))

    for i in range(10):
        name = f"Engineering/Service manual {40 + i}.pdf"
        code = f"INV-2026-{41 + i:03}"
        page_num = 17 - i
        with fitz.open() as pdf:
            for page_id in range(1, 18):
                page = pdf.new_page()
                page.insert_text(
                    (52, 70), "NORTHSTAR     /     FIELD ENGINEERING", fontsize=12, color=(0.1, 0.36, 0.48)
                )
                page.insert_text((52, 146), "Maintenance procedure", fontsize=29)
                page.insert_text(
                    (52, 215),
                    "Service record     /     " + (code if page_id == page_num else f"INV-2025-{page_id:03}"),
                    fontsize=18,
                )
                page.insert_text(
                    (52, 288), "Replace the intake filter and document the pressure reading.", fontsize=13
                )
                page.insert_text((52, 778), f"Section {page_id}     |     Reference copy", fontsize=11)
            pdf.save(root / name, garbage=4, deflate=True)
        add(code, name, "Page " + str(page_num), "pdf")
    sheet = Workbook()
    ws = sheet.active
    ws.title = "Sheet3"
    for i in range(1, 66):
        ws.append([i, "Filter housing", "KL", 20 + i, "PCS"])
    for i in range(10):
        q = f"AX-{850 + i}-B"
        ws[f"B{42 + i}"] = q
        add(q, "Operations/Parts register.xlsx", f"Sheet3!B{42 + i}", "xlsx")
    sheet.save(root / "Operations/Parts register.xlsx")
    for group, words in [
        (
            "zh",
            [
                "空调保养",
                "采购清单",
                "库存盘点",
                "交货验收",
                "供应商管理",
                "温度记录",
                "设备故障",
                "仓库调拨",
                "质量控制",
                "维修手册",
            ],
        ),
        (
            "ms",
            [
                "penyelenggaraan",
                "penyaman udara",
                "nombor pesanan",
                "pembekal",
                "penghantaran",
                "peralatan",
                "pemeriksaan",
                "gudang",
                "pembelian",
                "jualan",
            ],
        ),
        (
            "en",
            [
                "compressor warranty",
                "daily maintenance",
                "calibration schedule",
                "purchase approval",
                "delivery note",
                "field inspection",
                "tool inventory",
                "shipping manifest",
                "replacement parts",
                "invoice register",
            ],
        ),
    ]:
        path = f"Purchasing/{group.upper()} team notes.docx"
        doc = Document()
        for i, q in enumerate(words):
            doc.add_paragraph(f"{q}   /   Service desk     REF-{group}-{i + 1:03}")
            add(q, path, f"Paragraph {i + 1}", group)
        doc.save(root / path)
    for i in range(10):
        data, lines = receipt(i)
        name = f"Receipts/Depot voucher {i + 1:02}." + ("png" if i < 8 else "pdf")
        if i < 8:
            (root / name).write_bytes(data)
        else:
            with fitz.open() as doc:
                page = doc.new_page(width=520, height=310)
                page.insert_image(page.rect, stream=data)
                doc.save(root / name)
        add(str(71020 + i), name, "Scan" if i < 8 else "Page 1", "ocr", lines)
    (root / "Finance/Payroll/Benefits.txt").write_text(
        "Confidential payroll code PAYROLLORCHID", encoding="utf8"
    )
    (root / "Finance/PayrollOld/Public.txt").write_text("Public filing reference OPENFOLDER", encoding="utf8")
    for name in ["Calibration guide", "Calibration copy"]:
        (root / ("Operations/" + name + ".txt")).write_text(
            "Calibration register for electrical instruments. Copied reference.", encoding="utf8"
        )
    # Less specific search terms with a designated target document and location.
    for q, group, i in [
        ("maintenance", "EN", 2),
        ("inspection", "EN", 6),
        ("purchase", "EN", 4),
        ("register", "EN", 10),
        ("采购", "ZH", 2),
        ("交货", "ZH", 4),
        ("仓库", "ZH", 8),
        ("penyaman", "MS", 2),
        ("pesanan", "MS", 3),
        ("gudang", "MS", 8),
    ]:
        add(q, f"Purchasing/{group} team notes.docx", f"Paragraph {i}", "partial")
    n = sum(1 for p in root.rglob("*") if p.is_file())
    for i in range(count - n):
        folder = root / "Operations" / f"Batch {i // 500:02}"
        folder.mkdir(exist_ok=True)
        (folder / f"Service order {i:05}.txt").write_text(
            f"Work order SKU-{i:06} / Fitting assembly / Depot {i % 41}. Record INV-2026-{i + 100:04}.\n"
            f"Location KL-{i % 61}. Pressure audit, filter replacement, purchase log. Semakan stok. 工单编号 {i}.",
            encoding="utf8",
        )
    (root.parent / "ground_truth.json").write_text(
        json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf8"
    )
    return truth


if __name__ == "__main__":
    generate(
        Path(sys.argv[1]) if len(sys.argv) > 1 else Path("demo-data/sme_shared_drive"),
        int(sys.argv[2]) if len(sys.argv) > 2 else 40,
    )
