import csv
import hashlib
import json
import os
from contextlib import asynccontextmanager, closing
from io import BytesIO, StringIO
from pathlib import Path
from typing import Annotated, Literal

import pymupdf as fitz
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import coordinate_to_tuple

from .engine import Watch, sync
from .store import connect, initialize, inventory, location, search

ROOT = Path(__file__).resolve().parents[2]
DRIVE = (ROOT / "demo-data/sme_shared_drive").resolve()
DB = Path(os.environ.get("DOCFIND_DB", ROOT / "data/library.db"))
Role = Literal["staff", "finance", "admin"]
Term = Annotated[str, Query(max_length=120)]


@asynccontextmanager
async def lifespan(app):
    with closing(initialize(DB, DRIVE)) as db:
        sync(db, DRIVE)
    with Watch(DB, DRIVE):
        yield


app = FastAPI(title="DocFind", lifespan=lifespan)


@app.get("/api/search")
def find(q: Term, user: Role = "staff"):
    with closing(connect(DB)) as db, db:
        db.execute("BEGIN")
        return search(db, user, q.strip())


@app.get("/api/library")
def library(user: Role = "staff"):
    with closing(connect(DB)) as db:
        files = inventory(db, user)
    groups = {}
    for f in files:
        groups.setdefault(f["sha256"], []).append(f["rel_path"])
    return dict(count=len(files), duplicates=[g for g in groups.values() if len(g) > 1])


@app.get("/api/export")
def export(q: Term, user: Role = "staff"):
    with closing(connect(DB)) as db:
        hits = search(db, user, q.strip(), -1)["hits"]
    out = StringIO()
    writer = csv.writer(out)
    writer.writerow(["File", "Location", "SHA-256", "Excerpt"])
    for hit in hits:
        writer.writerow(
            [
                ("'" + v if v.lstrip().startswith(("=", "+", "@", "-")) else v)
                for v in [hit["rel_path"], hit["loc_label"], hit["sha256"], hit["snippet"]]
            ]
        )
    return Response(
        out.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="docfind.csv"'},
    )


def source(db, user, key):
    item = location(db, user, key)
    if not item:
        raise HTTPException(404, "Not found")
    path = DRIVE / item["rel_path"]
    if not path.resolve().is_relative_to(DRIVE) or not path.is_file():
        raise HTTPException(404, "Not found")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise HTTPException(409, "File changed. Search again.")
    return item, data


def grid(data, label):
    sheet, coord = label.rsplit("!", 1)
    row, col = coordinate_to_tuple(coord)
    y, x = max(1, row - 2), max(1, col - 2)
    book = load_workbook(BytesIO(data), read_only=True, data_only=True)
    try:
        cells = list(
            book[sheet].iter_rows(min_row=y, max_row=y + 4, min_col=x, max_col=x + 4, values_only=True)
        )
        return [
            [
                {
                    "name": get_column_letter(x + j) + str(y + i),
                    "value": str(cells[i][j]) if i < len(cells) and cells[i][j] is not None else "",
                }
                for j in range(5)
            ]
            for i in range(5)
        ]
    finally:
        book.close()


@app.get("/api/preview/{key}")
def preview(key: int, q: Term, user: Role = "staff", image: bool = False):
    with closing(connect(DB)) as db:
        item, data = source(db, user, key)
        kind = item["loc_type"]
        result = {"text": item["raw_text"], "boxes": [], "grid": []}
        if kind == "excel_cell":
            result["grid"] = grid(data, item["loc_label"])
        if kind in ("pdf_ocr_page", "image_ocr"):
            for block in db.execute("SELECT * FROM ocr_blocks WHERE location_id=?", (key,)):
                if q.casefold().replace(" ", "") in block["text"].casefold().replace(" ", ""):
                    xs, ys = zip(*json.loads(block["bbox_json"]), strict=True)
                    w, h = block["image_width"], block["image_height"]
                    result["boxes"].append(
                        [min(xs) / w, min(ys) / h, (max(xs) - min(xs)) / w, (max(ys) - min(ys)) / h]
                    )
            if kind == "image_ocr" and image:
                return Response(
                    data,
                    media_type="image/png" if data.startswith(b"\x89PNG") else "image/jpeg",
                    headers={"Cache-Control": "no-store"},
                )
        if kind in ("pdf_page", "pdf_ocr_page"):
            with fitz.open(stream=data, filetype="pdf") as doc:
                page = doc[int(item["loc_label"].split()[-1]) - 1]
                if image:
                    return Response(
                        page.get_pixmap(dpi=130).tobytes("png"),
                        media_type="image/png",
                        headers={"Cache-Control": "no-store"},
                    )
                if kind == "pdf_page":
                    for rect in page.search_for(q):
                        rect = rect * page.rotation_matrix
                        result["boxes"].append(
                            [
                                rect.x0 / page.rect.width,
                                rect.y0 / page.rect.height,
                                rect.width / page.rect.width,
                                rect.height / page.rect.height,
                            ]
                        )
        return result


if (ROOT / "frontend/dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True))
