-- Rollback 0024_rls_search_performance.sql

DROP FUNCTION IF EXISTS app_search_concept_node_ids(UUID[], TEXT[], TEXT);
DROP FUNCTION IF EXISTS app_search_matched_node_ids(
  UUID[], TEXT, TEXT, TEXT[], TEXT, TEXT, TEXT, TEXT, BOOLEAN
);

DROP POLICY IF EXISTS source_spans_read_policy ON source_spans;
CREATE POLICY source_spans_read_policy ON source_spans FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM source_pages sp
      JOIN document_versions dv ON dv.id = sp.document_version_id
      WHERE sp.id = page_id AND app_document_readable(dv.document_id)
    )
  );

DROP POLICY IF EXISTS source_pages_read_policy ON source_pages;
CREATE POLICY source_pages_read_policy ON source_pages FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM document_versions dv
      WHERE dv.id = document_version_id AND app_document_readable(dv.document_id)
    )
  );

DROP POLICY IF EXISTS document_nodes_read_policy ON document_nodes;
CREATE POLICY document_nodes_read_policy ON document_nodes FOR SELECT
  USING (app_rls_bypass_allowed() OR app_document_readable(document_id));

DROP POLICY IF EXISTS document_versions_read_policy ON document_versions;
CREATE POLICY document_versions_read_policy ON document_versions FOR SELECT
  USING (app_rls_bypass_allowed() OR app_document_readable(document_id));

DROP FUNCTION IF EXISTS app_readable_document_ids();

DROP INDEX IF EXISTS document_categories_category_doc_idx;
DROP INDEX IF EXISTS source_spans_page_idx;
DROP INDEX IF EXISTS document_nodes_document_approved_idx;
DROP INDEX IF EXISTS document_nodes_version_approved_idx;
