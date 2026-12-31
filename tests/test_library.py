import shutil
import time

import pytest
from app import main
from app.engine import Watch, index_file, sync
from app.store import initialize, search
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def api(tmp_path_factory):
    folder = tmp_path_factory.mktemp("api")
    demo = main.DRIVE
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(main, "DB", folder / "db.sqlite")
        root = folder / "demo"
        for name in [
            "Engineering/Service manual 40.pdf",
            "Receipts/Depot voucher 01.png",
            "Receipts/Depot voucher 09.pdf",
            "Operations/Parts register.xlsx",
            "Purchasing/EN team notes.docx",
            "Purchasing/ZH team notes.docx",
            "Purchasing/MS team notes.docx",
            "Finance/Payroll/Benefits.txt",
            "Finance/PayrollOld/Public.txt",
            "Operations/Calibration copy.txt",
            "Operations/Calibration guide.txt",
        ]:
            (root / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(demo / name, root / name)
        patch.setattr(main, "DRIVE", root)
        with TestClient(main.app) as client:
            yield client


def lookup(api, q, user="staff"):
    return api.get("/api/search", params={"q": q, "user": user}).json()


@pytest.mark.parametrize(
    ("q", "label"),
    [
        ("INV-2026-041", "Page 17"),
        ("AX-850-B", "Sheet3!B42"),
        ("71020", "Scan"),
        ("71028", "Page 1"),
        ("空调保养", "Paragraph 1"),
        ("penyelenggaraan", "Paragraph 1"),
        ("compressor warranty", "Paragraph 1"),
    ],
)
def test_locations(api, q, label):
    hit = lookup(api, q)["hits"][0]
    assert hit["loc_label"] == label
    key = hit["id"]
    path = f"/api/preview/{key}"
    data = api.get(path, params={"q": q}).json()
    assert q.casefold() in data["text"].casefold()
    if label == "Sheet3!B42":
        assert len(data["grid"]) == len(data["grid"][0]) == 5
        assert data["grid"][2][1] == {"name": "B42", "value": q}
    elif label != "Paragraph 1":
        x, y, w, h = data["boxes"][0]
        assert 0 <= x < x + w <= 1.001 and 0 <= y < y + h <= 1.001
        assert api.get(path, params={"q": q, "image": True}).content.startswith(b"\x89PNG")


def test_permissions(api):
    keyword = "PAYROLLORCHID"
    assert lookup(api, keyword) == {"hits": [], "total": 0}
    assert lookup(api, "OPENFOLDER")["total"] == 1
    key = lookup(api, keyword, "finance")["hits"][0]["id"]
    assert lookup(api, keyword, "admin")["total"] == 1
    assert api.get(f"/api/preview/{key}?q=x").status_code == 404
    assert keyword not in api.get("/api/export?q=" + keyword).text
    assert keyword in api.get("/api/export?q=" + keyword + "&user=admin").text
    assert api.get("/api/library").json()["count"] == 10
    assert len(api.get("/api/library").json()["duplicates"]) == 1
    assert lookup(api, "INV-2026-0410")["total"] == 0
    assert lookup(api, "!")["total"] == 0


def test_incremental_and_live(tmp_path):
    root = tmp_path / "drive"
    root.mkdir()
    for i in range(100):
        (root / f"{i}.txt").write_text("record")
    db = initialize(tmp_path / "db", root)
    assert sync(db, root) == 100
    assert sync(db, root) == 0
    path = root / "42.txt"
    path.write_text("空调保养 penyaman service", encoding="utf8")
    assert sync(db, root) == 1
    assert search(db, "staff", "空调保养 penyaman service")["total"] == 1
    path.touch()
    assert sync(db, root) == 0
    with Watch(tmp_path / "db", root):
        time.sleep(0.2)
        path.write_text("newcontent")
        for _ in range(150):
            if search(db, "staff", "newcontent")["total"]:
                break
            time.sleep(0.02)
        assert search(db, "staff", "newcontent")["total"] == 1
    path.unlink()
    assert sync(db, root) == 1
    db.close()


def test_deny_overrides_specific_allow(tmp_path):
    db = initialize(tmp_path / "db", tmp_path)
    sub = tmp_path / "Finance/Payroll/HR"
    sub.mkdir(parents=True)
    p = sub / "record.txt"
    p.write_text("sensitive")
    db.execute("INSERT INTO acl_rules VALUES(1,'finance/payroll/hr','staff','ALLOW')")
    index_file(db, tmp_path, p)
    assert search(db, "staff", "sensitive")["total"] == 0
    db.close()


def test_access_after_revocation(api):
    q = "INV-2026-041"
    key = lookup(api, q)["hits"][0]["id"]
    url = f"/api/preview/{key}?q={q}&image=true"
    assert api.get(url).status_code == 200
    db = main.connect(main.DB)
    try:
        with db:
            db.execute("INSERT INTO acl_rules VALUES(1,'engineering','staff','DENY')")
        assert lookup(api, q)["total"] == 0
        assert api.get(url).status_code == 404
        assert q not in api.get("/api/export?q=" + q).text
        assert lookup(api, q, "admin")["total"] == 1
    finally:
        with db:
            db.execute("DELETE FROM acl_rules WHERE relative_dir_prefix='engineering' AND role='staff'")
        db.close()
