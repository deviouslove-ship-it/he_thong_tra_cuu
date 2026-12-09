-- Rollback 0030_search_perf_and_missing_indexes.sql

DROP INDEX IF EXISTS audit_events_principal_occurred_idx;
DROP INDEX IF EXISTS audit_events_action_occurred_idx;
DROP INDEX IF EXISTS document_versions_pub_date_approved_idx;
DROP INDEX IF EXISTS node_amendments_target_node_idx;
DROP INDEX IF EXISTS node_amendments_source_node_idx;
DROP INDEX IF EXISTS curator_review_tasks_version_status_idx;
DROP INDEX IF EXISTS document_nodes_parent_id_idx;

CREATE INDEX IF NOT EXISTS document_nodes_search_word_gin
  ON document_nodes
  USING GIN (to_tsvector('simple'::regconfig, text_indexed));

CREATE INDEX IF NOT EXISTS document_nodes_search_folded_gin
  ON document_nodes
  USING GIN (to_tsvector('simple'::regconfig, text_folded));
