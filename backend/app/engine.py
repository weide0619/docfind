import hashlib
import json
import logging
import time
from functools import cache
from importlib.metadata import version
from io import BytesIO
from itertools import groupby
from pathlib import Path
from queue import Queue
from threading import Thread

import pymupdf as fitz
from docx import Document
from openpyxl import load_workbook
from PIL import Image
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .store import connect
from .tokenizer import tokens

TYPES = {".txt", ".pdf", ".docx", ".xlsx", ".png", ".jpg", ".jpeg"}
OCR_VERSION = version("rapidocr-onnxruntime") + "-layout1"


@cache
def reader():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def recover_spacing(pic, box, text):
    # Only separate Latin glyphs when the image and recognition agree on their count.
    if not text.isascii() or " " in text:
        return text
    xs, ys = zip(*box, strict=True)
    crop = pic.crop((min(xs), min(ys), max(xs), max(ys)))
    columns = crop.point(lambda p: 255 if p < 140 else 0).getprojection()[0]
    runs = [(ink, len(list(group))) for ink, group in groupby(columns)]
    if sum(ink for ink, _ in runs) != len(text):
        return text
    letters = iter(text)
    return "".join(
        next(letters) if ink else (" " if width > crop.height * 0.36 else "") for ink, width in runs
    ).strip()


def ocr(db, image):
    digest = hashlib.sha256(image).hexdigest()
    row = db.execute(
        "SELECT * FROM ocr_cache WHERE image_sha256=? AND engine_version=?", (digest, OCR_VERSION)
    ).fetchone()
    if row:
        return row["ocr_text"], json.loads(row["blocks_json"])
    with Image.open(BytesIO(image)) as pic:
        w, h = pic.size
        gray = pic.convert("L")
    result, _ = reader()(image)
    blocks = [
        (recover_spacing(gray, box, text), float(score), json.dumps(box), w, h)
        for box, text, score in result or []
    ]
    text = "\n".join(b[0] for b in blocks)
    db.execute(
        "INSERT OR REPLACE INTO ocr_cache VALUES(?,?,?,?,?,?,?)",
        (digest, text, json.dumps(blocks), w, h, OCR_VERSION, int(time.time())),
    )
    return text, blocks


def extract(db, ext, data):
    if ext == ".pdf":
        with fitz.open(stream=data, filetype="pdf") as doc:
            for i, page in enumerate(doc, 1):
                text = page.get_text().strip()
                if len(text) < 30 and page.get_images():
                    yield "pdf_ocr_page", f"Page {i}", *ocr(db, page.get_pixmap(dpi=200).tobytes("png"))
                else:
                    yield "pdf_page", f"Page {i}", text, []
    elif ext == ".xlsx":
        book = load_workbook(BytesIO(data), read_only=True, data_only=True)
        try:
            for sheet in book:
                for row in sheet:
                    for cell in row:
                        if cell.value is not None:
                            yield "excel_cell", sheet.title + "!" + cell.coordinate, str(cell.value), []
        finally:
            book.close()
    elif ext in {".jpg", ".png", ".jpeg"}:
        yield "image_ocr", "Scan", *ocr(db, data)
    else:
        lines = (
            [p.text for p in Document(BytesIO(data)).paragraphs]
            if ext == ".docx"
            else data.decode("utf-8-sig").splitlines()
        )
        for i, s in enumerate(lines, 1):
            if s.strip():
                yield "docx_para" if ext == ".docx" else "text", f"Paragraph {i}", s, []


def index_file(db, root, path):
    rel = path.relative_to(root).as_posix()
    if path.suffix.lower() not in TYPES or path.name.startswith("~$"):
        return 0
    old = db.execute("SELECT * FROM documents WHERE workspace_id=1 AND rel_path=?", (rel,)).fetchone()
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        if old:
            with db:
                db.execute("DELETE FROM documents WHERE id=?", (old["id"],))
        return int(bool(old))
    st = path.stat()
    if old and (old["mtime_ns"], old["size_bytes"]) == (st.st_mtime_ns, st.st_size):
        return 0
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with db:
        if old and old["sha256"] == digest:
            db.execute("UPDATE documents SET mtime_ns=? WHERE id=?", (st.st_mtime_ns, old["id"]))
            return 0
        locations = list(extract(db, path.suffix.lower(), data))
        if old:
            db.execute("DELETE FROM documents WHERE id=?", (old["id"],))
        status = "OCR" if any("ocr" in r[0] for r in locations) else "TEXT"
        key = db.execute(
            "INSERT INTO documents(workspace_id,rel_path,sha256,mtime_ns,size_bytes,acl_tag_dir,ocr_status) VALUES(1,?,?,?,?,?,?)",
            (rel, digest, st.st_mtime_ns, st.st_size, rel.rpartition("/")[0].casefold(), status),
        ).lastrowid
        name = " ".join(tokens(path.stem))
        for kind, label, text, blocks in locations:
            loc = db.execute(
                "INSERT INTO doc_locations(document_id,loc_type,loc_label,raw_text,tokenized_text,file_name_tokens) VALUES(?,?,?,?,?,?)",
                (key, kind, label, text, " ".join(tokens(text)), name),
            ).lastrowid
            db.executemany(
                "INSERT INTO ocr_blocks(location_id,text,confidence,bbox_json,image_width,image_height) VALUES(?,?,?,?,?,?)",
                [(loc, *b) for b in blocks],
            )
    return 1


def sync(db, root):
    known = {r[0] for r in db.execute("SELECT rel_path FROM documents")}
    changed = 0
    for path in root.rglob("*"):
        if path.suffix.lower() not in TYPES:
            continue
        known.discard(path.relative_to(root).as_posix())
        changed += index_file(db, root, path)
    for rel in known:
        changed += index_file(db, root, root / rel)
    return changed


class Watch(FileSystemEventHandler):
    def __init__(self, db_path, root):
        self.root = root
        self.db_path = db_path
        self.observer = Observer()
        self.events = Queue()
        self.worker = Thread(target=self.consume, daemon=True)

    def on_any_event(self, event):
        if event.event_type not in {"modified", "moved", "deleted", "created"}:
            return
        if event.is_directory and event.event_type == "modified":
            return
        for value in [event.src_path, event.dest_path]:
            if value:
                self.events.put(Path(value))

    def consume(self):
        db = connect(self.db_path)
        try:
            while (path := self.events.get()) is not None:
                time.sleep(0.06)
                try:
                    if path.is_dir() or path.suffix.lower() not in TYPES:
                        prefix = path.relative_to(self.root).as_posix() + "/"
                        for r in db.execute(
                            "SELECT rel_path FROM documents WHERE substr(rel_path,1,?)=?",
                            (len(prefix), prefix),
                        ).fetchall():
                            index_file(db, self.root, self.root / r[0])
                        if path.is_dir():
                            for p in path.rglob("*"):
                                index_file(db, self.root, p)
                    else:
                        index_file(db, self.root, path)
                except Exception:
                    logging.exception("Cannot index %s", path)
        finally:
            db.close()

    def __enter__(self):
        self.observer.schedule(self, str(self.root), recursive=True)
        self.observer.start()
        self.worker.start()
        return self

    def __exit__(self, *args):
        self.observer.stop()
        self.observer.join()
        self.events.put(None)
        self.worker.join()
