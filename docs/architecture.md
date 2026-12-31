# DocFind architecture

```mermaid
flowchart LR
  A[Startup reconciliation] --> B[Single file indexer]
  C[Watchdog queue] --> B
  B --> D[Page / cell / paragraph extraction]
  D --> E[RapidOCR and cache]
  E --> F[(SQLite WAL)]
  D --> F
  F --> G[FTS5 triggers]
  G --> H[Search with ACL predicate]
  F --> I[Authorized preview and duplicate groups]
  H --> J[React workspace]
  I --> J
```

One database identifies one resolved workspace. Startup compares relative paths, modification times and sizes. Events enter one worker. A changed file is hashed before extraction. The replacement transaction includes old location deletion, cascading OCR blocks, new locations and FTS updates. A failed extraction rolls back changes. Identical content shares OCR cache entries keyed by image digest and checked against the engine version.

The API uses a consistent read for count and hits. Preview looks up an authorized location and verifies the current path and content digest before rendering. The user selector is a demo input. The API is intended for localhost. See the [SQL schema](../backend/app/schema.sql) and [query implementation](../backend/app/store.py).
