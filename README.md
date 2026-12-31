# DocFind

[![CI](https://github.com/weide0619/docfind/actions/workflows/ci.yml/badge.svg)](https://github.com/weide0619/docfind/actions/workflows/ci.yml)

Find the page, spreadsheet cell or receipt line that answers a question across an English, Chinese and Malay shared drive. The index, OCR model and preview stay on the local machine.

![From a PDF hit to the underlying evidence](docs/demo.gif)

## Follow a result back to its source

1. Open the bundled 40-file drive as Staff. Search `INV-2026-041` and check the highlight on page 17. Try `AX-850-B` to inspect Sheet3!B42 in a 5 × 5 grid.
2. Look up `71020`. The red outline in the [receipt preview](docs/scan.png) comes from a stored OCR block. Try `空调保养` and `penyelenggaraan`.
3. Search `PAYROLLORCHID` as Staff. Check for zero results, then select Finance and repeat. The selector supplies a demo identity. A network deployment would need a trusted identity provider.
4. **Recovery drill** — With the app running, add a UTF-8 text file under `demo-data/sme_shared_drive/Operations` with a unique term. Edit the term and repeat the search. Stop the app, rename the file, then restart. Startup reconciliation removes the stale path and indexes the new one.

## Run the local demo

Use Python 3.12, uv and Node 22. From the repository root run

```sh
uv sync --frozen
npm --prefix frontend ci
npm --prefix frontend run build
uv run python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8430
```

Open [the workstation](http://127.0.0.1:8430/). For local checks use the same build and run

```sh
uv run ruff check backend tests scripts
uv run pytest --cov=backend/app --cov-fail-under=85
cd frontend
npx playwright install chromium
uv run --project .. npm test
```

Windows browser tests use installed Chrome. Linux CI uses Chromium. [Architecture](docs/architecture.md) · [Decision record](docs/engineering-decisions.md) · [Mobile view](docs/mobile.png)

The first launch builds the local index in `data/library.db`. Initial model loading can take a few seconds. Local verification passed 13 Python tests with 94.75% statement coverage and one browser workflow with all external requests blocked.

## Measured search quality

[Three local runs](docs/benchmark.json) on Windows 11, Python 3.12.14 and 12 logical CPUs. Each size uses the same 70 labeled questions with one designated file and location each. The corpus includes ten native PDFs, a workbook, three DOCX files, eight PNG receipts and two scanned PDFs. Growth comes from short text documents.

| Files | Index s | Docs/s | DB MiB | Peak RSS MiB | Fresh connection p50 / p95 / p99 ms | Warm p50 / p95 / p99 ms | Direct update ms | Watch to search ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 10.06 | 99.42 | 1.25 | 455.66 | 1.304 / 1.767 / 5.29 | 0.257 / 0.511 / 3.887 | 2.24 | 1071.36 |
| 5,000 | 15.77 | 317.09 | 5.36 | 456.59 | 1.543 / 2.035 / 31.074 | 0.287 / 0.679 / 37.866 | 7.1 | 1068.14 |
| 10,000 | 24.96 | 400.59 | 10.53 | 456.16 | 1.807 / 2.439 / 79.292 | 0.327 / 0.669 / 74.42 | 7.17 | 1080.66 |

All three runs returned the target in the first five locations on **70/70** queries (Recall@5 100%, MRR@5 0.9905). The first result matched both file and location for **69/70** (98.57%). For `register` two calibration documents rank ahead of the expected purchasing paragraph. Before lowering file-name weight, spreadsheet cells crowded that paragraph out of the [first five](docs/before-ranking.json).

OCR character errors were 0/490 and word errors 0/80 on ten clean generated receipts after whitespace normalization. The [earlier OCR run](docs/baseline.json) dropped spaces. Its search set contained only 60 questions. These fixtures do not measure noisy phone photos. Cold queries include opening a connection without flushing OS caches. Warm queries use three repetitions per question. Timings cover local search including count and ranking, excluding HTTP and preview rendering. Each size measures one direct update and one file watcher event. Peak RSS is the benchmark process peak working set.

To regenerate all sizes from the repository root in PowerShell run

```powershell
$env:PYTHONPATH = "backend"
uv run python scripts/evaluate_and_benchmark.py
```

[MIT](LICENSE) covers the original application code. Dependencies including PyMuPDF and bundled fonts retain their own licenses.
