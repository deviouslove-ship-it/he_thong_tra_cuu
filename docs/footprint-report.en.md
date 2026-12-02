**Language / Ngôn ngữ:** [Tiếng Việt](footprint-report.md) · English

English counterpart of `docs/footprint-report.md`. The Vietnamese file is the original.

# Footprint report

There is no measurement on the target machine yet. Do not publish an estimate before measuring.

When an approved install manifest exists, report these separately:

1. Core Pack: frontend, backend, parser, client, dependency runtime;
2. Model Pack: each model id, revision, SHA-256, license, RAM/disk;
3. PostgreSQL and pgvector;
4. Data Pack: PDFs, source pages, vectors, logs, and backups.

`tools/measure-footprint/measure_footprint.py` accepts CLI paths and prints on-disk byte totals (`{"components": [{"path", "exists", "bytes"}]}`); it does not run a clean install itself. Final installer/footprint proof must be measured on an actual packaged build or clean install under the configured root rather than from the source tree size.
