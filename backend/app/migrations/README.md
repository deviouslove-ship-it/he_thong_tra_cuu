# Database migrations

Migrations target PostgreSQL with `pgcrypto` and `pgvector`. A fresh database needs
these two extensions created once by a superuser or database owner:

```powershell
$env:DATABASE_URL = "postgresql://postgres:...@127.0.0.1:5432/evidence"
python scripts/bootstrap_extensions.py
```

The application role may then run the migrations as a normal non-superuser role; the
runner detects missing extensions early and prints `DB_EXTENSIONS_REQUIRED` with this
command instead of failing inside `0001_core.sql`.

The backend applies them
on startup through `runner.py`: files `NNNN_*.sql` run in name order, each in its own
transaction, recorded in `schema_migrations` with the SHA-256 of the SQL text. A file
changed after it was applied stops startup (`MIGRATION_CHANGED_AFTER_APPLY`) instead of
being re-applied. Migrations do not create databases, move business data, or install
PostgreSQL.

| Up | Down | Purpose |
|---|---|---|
| `0001_core.sql` | `0001_core.down.sql` | Core schema, ACL views |
| `0002_auth_admin.sql` | `0002_auth_admin.down.sql` | Accounts, roles, sessions |
| `0003_source_integrity.sql` | `0003_source_integrity.down.sql` | Page text, audit order, span re-validation |
| `0004_ai_runtime.sql` | `0004_ai_runtime.down.sql` | Model profile parameters |
| `0005_pdf_content_fingerprint.sql` | `0005_pdf_content_fingerprint.down.sql` | Content duplicate signal |
| `0006_search_index.sql` | `0006_search_index.down.sql` | Search v1 GIN expression indexes |
| `0007_normalization_revision.sql` | `0007_normalization_revision.down.sql` | Normalization revision stamp |
| `0008_source_format.sql` | `0008_source_format.down.sql` | Upload format and hash of Word/TXT sources |
| `0009_node_structure.sql` | `0009_node_structure.down.sql` | Page-by-page source spans, citation label, `node_source_text_valid` |
| `0010_ai_policy.sql` | `0010_ai_policy.down.sql` | AI stage policies and runtime settings |
| `0011_effectivity.sql` | `0011_effectivity.down.sql` | Effectivity relations, reviews and snapshots |
| `0012_comprehensive_search.sql` | `0012_comprehensive_search.down.sql` | Comprehensive search and flexible vector dimensions |
| `0013_content_groups.sql` | `0013_content_groups.down.sql` | Content groups and labeling rules |
| `0014_embedding_jobs.sql` | `0014_embedding_jobs.down.sql` | Background embedding rebuild jobs, index states `paused`/`failed` |
| `0015_ocr_page_review.sql` | `0015_ocr_page_review.down.sql` | OCR page diagnostics and the reviewer who confirmed a page against the scan |
| `0016_document_management.sql` | `0016_document_management.down.sql` | Versioned metadata, OCR edits, lookup availability and cache revision |
| `0017_ocr_ai_proposals.sql` | `0017_ocr_ai_proposals.down.sql` | On-demand OCR AI page jobs and curator edit proposals (`ocr_ai_jobs`, `ocr_ai_proposals`) |
| `0018_legal_hierarchy_and_conflict_reviews.sql` | `0018_legal_hierarchy_and_conflict_reviews.down.sql` | Legal authority hierarchy rules (23 seeded VBQPPL rules), background conflict review runs and findings (`legal_authority_rules`, `conflict_review_runs`, `conflict_findings`) |
| `0019_local_only_cleanup.sql` | `0019_local_only_cleanup.down.sql` | Remove external API/public profiles, escalation, cost caps, `secret_ref`, and `remote_ai`/`remote_processing` columns; lock `LOCAL` mode and `internal`/`restricted` privacy zones |
| `0020_classification_and_clearance.sql` | `0020_classification_and_clearance.down.sql` | Add 4-level document classification (`THUONG`/`MAT`/`TOI_MAT`/`TUYET_MAT`), user clearance (`clearance_rank`, `clearance_expires_at`, `all_categories`), ACL expiration, envelope encryption metadata (`enc_*`), `node_embeddings.classification_rank` sync trigger, and lookup-revision triggers |
| `0021_rls_and_security_audit.sql` | `0021_rls_and_security_audit.down.sql` | Create `app_current_user_id()` and `app_document_readable()`, update `authorized_nodes`, and enforce PostgreSQL `ENABLE/FORCE ROW LEVEL SECURITY` across core document/node/analysis tables |
| `0022_authorized_categories_all_categories.sql` | `0022_authorized_categories_all_categories.down.sql` | Extend `authorized_categories` view to include all non-deleted categories for accounts with `all_categories = TRUE` (keeping `users.all_categories` `DEFAULT FALSE` from `0020`, `explicit_acl_only` exceptions, and `REVIEWER` `review_category_ids`) |
| `0023_admin_safeguards.sql` | `0023_admin_safeguards.down.sql` | Release soft-deleted category codes via partial unique index `categories_code_active_uidx` (`WHERE deleted_at IS NULL`) and add `users.lock_kind` (`'admin_locked'` \| `'disabled'`) |
| `0024_rls_search_performance.sql` | `0024_rls_search_performance.down.sql` | Add partial/lookup indexes on `document_nodes`, `source_spans`, and `document_categories`; optimize child-table RLS policies via `app_readable_document_ids()`; add authorized GIN search helpers `app_search_matched_node_ids()` and `app_search_concept_node_ids()` |
| `0025_perf_auth_rls_triggers.sql` | `0025_perf_auth_rls_triggers.down.sql` | Add covering/lookup indexes for single-query `resolve_token`, RLS `app_readable_document_ids()` fast paths, and `bump_document_lookup_revision()` trigger efficiency |
| `0026_search_tsvector_and_df_cache.sql` | `0026_search_tsvector_and_df_cache.down.sql` | Add stored generated `tsvector` columns + GIN indexes on `document_nodes` (`tsv_indexed`, `tsv_folded`) and `corpus_term_df` / `app_refresh_corpus_stats()` IDF cache for relevance scoring |
| `0027_corpus_term_df_refresh.sql` | `0027_corpus_term_df_refresh.down.sql` | Populate `corpus_term_df` (unigrams & adjacent bigrams on `text_folded`) inside `app_refresh_corpus_stats()` with advisory-lock concurrency safety so IDF cache hits instead of falling back to live counts |
| `0028_expired_documents_and_expiry_reports.sql` | `0028_expired_documents_and_expiry_reports.down.sql` | Add partial indexes for expired documents/clauses (`document_effective_intervals_expired_idx`, `node_effective_intervals_expired_idx`, `effectivity_snapshot_revisions_active_idx`), allow open-ended `valid_for_to IS NULL` on `effectivity_attestations` for `repealed`/`replaced`/`suspended`, and create `effectivity_expiry_reports` for user-submitted expiry proposals |
| `0029_vietnam_document_hierarchy_rules.sql` | `0029_vietnam_document_hierarchy_rules.down.sql` | Seed 13 additional Vietnamese `legal_authority_rules` (Constitution, Decree-Law, Presidential Order, Joint Resolution, Supreme People's Court / Procuracy / State Audit, Telegrams, Conclusions, Regulations, Statutes, Charters — 36 rules total) |
| `0030_search_perf_and_missing_indexes.sql` | `0030_search_perf_and_missing_indexes.down.sql` | Drop redundant `0006` expression GIN indexes (`document_nodes_search_word_gin`, `document_nodes_search_folded_gin`) in favor of `0026` stored `tsv_indexed`/`tsv_folded` GIN indexes and add missing supporting indexes (`document_nodes(parent_id)`, `curator_review_tasks(document_version_id, status)`, `node_amendments(source_node_id/target_node_id)`, `document_versions(publication_date)`, `audit_events(action/principal_id, occurred_at DESC)`) |
| `0031_report_stage_timeout.sql` | `0031_report_stage_timeout.down.sql` | Relax `stage_policies_timeout_seconds_check` so `stage = 'report'` accepts timeouts up to `120` s (matching `MAX_STAGE_TIMEOUT_SECONDS`), while keeping `ocr <= 300` s and interactive stages capped at `<= 30` s |

Currently there are **31** forward/rollback migration pairs (`0001`–`0031`). Migrations `0016`, `0017`, `0018`, `0020`, `0021`, `0022`, `0023`, `0024`, `0025`, `0026`, `0027`, `0028`, `0029`, `0030`, and `0031` are additive/non-destructive to document history and preserve existing documents, versions, hashes, nodes, and pgvector embeddings (`0018` and `0029` seed default authority rules with `ON CONFLICT DO NOTHING`, `0020` normalizes classification levels/ranks in place, `0030` only drops redundant `0006` expression indexes replaced by `0026` stored tsvector GIN indexes, and `0031` only widens the `stage_policies.timeout_seconds` check constraint for `stage = 'report'`). Migration `0019` removes external API/public model rows and drops the obsolete API/secret/escalation/cost columns.
The down migration works on an unused schema and refuses to drop management data in `0016`–`0018` once present. Preserve an encrypted pre-upgrade backup for a binary rollback.

Every up file needs a matching `.down.sql` (`scripts/validate_migrations.py`). Do not add
a b-tree index on `document_nodes(document_version_id)` without re-running the search
benchmark: the planner prefers it over the GIN indexes (ADR-006 §2.3).

Production acceptance additionally requires:

1. pgvector extension and exact vector query verified on the target Windows host.
2. Migration up/down tested against a clean test database.
3. ACL leakage tests for category and document grants.
4. Backup encrypted and restored to a clean host, followed by the deletion ledger replay.
