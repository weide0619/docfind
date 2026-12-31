import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from time import perf_counter

import psutil
from app.engine import Watch, index_file, sync
from app.store import connect, initialize, search
from generate_corpus import generate


def distance(left, right):
    row = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        nxt = [i]
        for j, b in enumerate(right, 1):
            nxt.append(min(row[j] + 1, nxt[-1] + 1, row[j - 1] + (a != b)))
        row = nxt
    return row[-1]


def pct(data):
    samples = sorted(data)
    return [round(samples[math.ceil(len(samples) * p / 100) - 1], 3) for p in (50, 95, 99)]


def evaluate(root, n):
    truth = generate(root, n)
    dbfile = root.parent / "bench.db"
    start = perf_counter()
    db = initialize(dbfile, root)
    indexed = sync(db, root)
    elapsed = perf_counter() - start
    assert indexed == n
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    size = dbfile.stat().st_size
    cold = []
    hot = []
    misses = []
    ranks = []
    correct = 0
    for t in truth:
        start = perf_counter()
        conn = connect(dbfile)
        hits = search(conn, "staff", t["query"], 5)["hits"]
        cold.append(1000 * (perf_counter() - start))
        conn.close()
        for _ in range(3):
            start = perf_counter()
            search(db, "staff", t["query"], 5)
            hot.append(1000 * (perf_counter() - start))
        ranks.append(next((1 / i for i, h in enumerate(hits, 1) if h["rel_path"] == t["file"]), 0))
        if not ranks[-1]:
            misses.append({"query": t["query"], "target": t["file"], "top5": [h["rel_path"] for h in hits]})
        correct += int(bool(hits and (hits[0]["rel_path"], hits[0]["loc_label"]) == (t["file"], t["label"])))
    ce = we = nc = nw = 0
    for t in truth:
        if t["kind"] != "ocr":
            continue
        actual = db.execute(
            "SELECT raw_text FROM doc_locations JOIN documents ON documents.id=document_id WHERE rel_path=?",
            (t["file"],),
        ).fetchone()[0]
        actual = " ".join(actual.split())
        ref = " ".join(t["reference"])
        ce += distance(ref, actual)
        nc += len(ref)
        we += distance(ref.split(), actual.split())
        nw += len(ref.split())
    file = root / "Operations/Calibration copy.txt"
    file.write_text("Maintenance log liveupdate001", encoding="utf8")
    start = perf_counter()
    assert index_file(db, root, file) == 1
    delta = (perf_counter() - start) * 1000
    with Watch(dbfile, root):
        time.sleep(0.15)
        start = perf_counter()
        file.write_text("Maintenance log freshtoken0097", encoding="utf8")
        while not search(db, "staff", "freshtoken0097")["total"]:
            if perf_counter() - start > 12:
                raise RuntimeError("Watcher timeout")
            time.sleep(0.01)
        fresh = (perf_counter() - start) * 1000
    db.close()
    mem = psutil.Process().memory_info()
    return dict(
        documents=indexed,
        misses=misses,
        questions=len(truth),
        recall5=sum(r > 0 for r in ranks) / len(truth),
        mrr=sum(ranks) / len(truth),
        location_accuracy=correct / len(truth),
        cer=ce / nc,
        wer=we / nw,
        ocr_char_errors=ce,
        ocr_chars=nc,
        ocr_word_errors=we,
        ocr_words=nw,
        index_seconds=round(elapsed, 2),
        docs_per_second=round(indexed / elapsed, 2),
        database_bytes=size,
        peak_rss_bytes=mem.peak_wset
        if os.name == "nt"
        else __import__("resource").getrusage(0).ru_maxrss * 1024,
        cold_ms=pct(cold),
        hot_ms=pct(hot),
        update_ms=round(delta, 2),
        freshness_ms=round(fresh, 2),
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        n = int(sys.argv[1])
        with tempfile.TemporaryDirectory() as folder:
            print(json.dumps(evaluate(Path(folder) / "workspace", n)))
    else:
        results = {
            "system": platform.platform(),
            "python": platform.python_version(),
            "logical_cpus": os.cpu_count(),
            "runs": [],
        }
        for n in (1000, 5000, 10000):
            result = subprocess.check_output([sys.executable, __file__, str(n)], text=True)
            print(result, flush=True)
            results["runs"].append(json.loads(result.splitlines()[-1]))
            Path("docs/benchmark.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")
