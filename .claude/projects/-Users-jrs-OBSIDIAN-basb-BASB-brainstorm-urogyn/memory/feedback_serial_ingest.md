---
name: Serial ingestion only
description: Never ingest PDFs in parallel — always one at a time, sequentially
type: feedback
---

Never run ingest in parallel. Always process one PDF at a time, sequentially.

**Why:** Papers may cover the same topic. Parallel ingestion could cause interference when writing/updating the same wiki concept articles simultaneously, leading to data loss or conflicts.

**How to apply:** Never launch parallel ingest agents. Let `hopper-watch.sh` handle ingestion — it serializes processing (one claude session per PDF). If manually ingesting, do one at a time and wait for compile to finish before starting the next.
