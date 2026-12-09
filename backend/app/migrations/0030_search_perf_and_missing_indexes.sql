-- Performance & scaling indexes for corpora >= 700 documents:
-- 1. Drop redundant expression GIN indexes from 0006 superseded by stored tsvector
--    GIN indexes in 0026 (document_nodes_tsv_indexed_gin / document_nodes_tsv_folded_gin).
-- 2. Add missing FK & filter indexes for recursive node tree traversal, review tasks,
--    amendment lookups, audit log filtering, and publication_date queries.

DROP INDEX IF EXISTS document_nodes_search_word_gin;
DROP INDEX IF EXISTS document_nodes_search_folded_gin;

CREATE INDEX IF NOT EXISTS document_nodes_parent_id_idx
  ON document_nodes (parent_id)
  WHERE parent_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS curator_review_tasks_version_status_idx
  ON curator_review_tasks (document_version_id, status);

CREATE INDEX IF NOT EXISTS node_amendments_source_node_idx
  ON node_amendments (source_node_id)
  WHERE superseded_by IS NULL;

CREATE INDEX IF NOT EXISTS node_amendments_target_node_idx
  ON node_amendments (target_node_id)
  WHERE target_node_id IS NOT NULL AND superseded_by IS NULL;

CREATE INDEX IF NOT EXISTS document_versions_pub_date_approved_idx
  ON document_versions (publication_date)
  WHERE review_status = 'approved' AND retired_at IS NULL AND publication_date IS NOT NULL;

CREATE INDEX IF NOT EXISTS audit_events_action_occurred_idx
  ON audit_events (action, occurred_at DESC);

CREATE INDEX IF NOT EXISTS audit_events_principal_occurred_idx
  ON audit_events (principal_id, occurred_at DESC)
  WHERE principal_id IS NOT NULL;
