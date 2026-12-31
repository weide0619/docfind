import sqlite3
from pathlib import Path

from .tokenizer import match


def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=NORMAL")
    return db


def initialize(path, root):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = connect(path)
    db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8-sig"))
    with db:
        root = str(Path(root).resolve())
        existing = db.execute("SELECT root FROM workspaces WHERE id=1").fetchone()
        if existing and existing[0] != root:
            raise ValueError("Use a separate index for each workspace")
        if not existing:
            db.execute("INSERT INTO workspaces VALUES(1,?)", (root,))
            for role in ("staff", "finance", "admin"):
                db.execute("INSERT INTO users VALUES(?,?)", (role, role))
                db.execute("INSERT INTO acl_rules VALUES(1,'',?,'ALLOW')", (role,))
            db.execute("INSERT INTO acl_rules VALUES(1,'finance/payroll','staff','DENY')")
    return db


# Exact directory boundaries. Any matching deny wins, then most specific allow.
ACCESS = """(SELECT a.effect FROM acl_rules a JOIN users u ON u.role=a.role
 WHERE u.id=:user AND a.workspace_id=d.workspace_id AND
 (a.relative_dir_prefix='' OR d.acl_tag_dir=a.relative_dir_prefix OR
 substr(d.acl_tag_dir,1,length(a.relative_dir_prefix)+1)=a.relative_dir_prefix||'/')
 ORDER BY (a.effect='DENY') DESC,length(a.relative_dir_prefix) DESC LIMIT 1)='ALLOW'"""
FIELDS = "l.id,l.loc_type,l.loc_label,l.raw_text,d.rel_path,d.sha256,d.ocr_status"
JOIN = "doc_locations l JOIN documents d ON l.document_id=d.id"


def search(db, user, q, limit=50):
    expr = match(q)
    if not expr:
        return {"total": 0, "hits": []}
    params = dict(user=user, expr=expr, limit=limit)
    src = f"FROM fts_locations JOIN {JOIN} WHERE l.id=fts_locations.rowid AND fts_locations MATCH :expr AND {ACCESS}"
    total = db.execute("SELECT count(*) " + src, params).fetchone()[0]
    rows = db.execute(
        f"SELECT {FIELDS} " + src + " ORDER BY bm25(fts_locations,1.0,0.2),l.id LIMIT :limit", params
    )
    hits = []
    for r in rows:
        hit = dict(r)
        raw = hit.pop("raw_text")
        offset = max(0, raw.casefold().find(q.casefold()) - 60)
        hit["snippet"] = raw[offset : offset + 200]
        hits.append(hit)
    return dict(total=total, hits=hits)


def location(db, user, key):
    return db.execute(
        f"SELECT {FIELDS} FROM {JOIN} WHERE l.id=:id AND {ACCESS}", dict(user=user, id=key)
    ).fetchone()


def inventory(db, user):
    rows = db.execute(
        f"SELECT d.rel_path,d.sha256,d.ocr_status FROM documents d WHERE {ACCESS} ORDER BY d.rel_path",
        dict(user=user),
    )
    return [dict(r) for r in rows]
