-- Revert 0021_rls_and_security_audit.

DROP POLICY IF EXISTS conflict_findings_write_policy ON conflict_findings;
DROP POLICY IF EXISTS conflict_findings_read_policy ON conflict_findings;
ALTER TABLE conflict_findings NO FORCE ROW LEVEL SECURITY;
ALTER TABLE conflict_findings DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS conflict_review_runs_write_policy ON conflict_review_runs;
DROP POLICY IF EXISTS conflict_review_runs_read_policy ON conflict_review_runs;
ALTER TABLE conflict_review_runs NO FORCE ROW LEVEL SECURITY;
ALTER TABLE conflict_review_runs DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS document_ocr_edits_write_policy ON document_ocr_edits;
DROP POLICY IF EXISTS document_ocr_edits_read_policy ON document_ocr_edits;
ALTER TABLE document_ocr_edits NO FORCE ROW LEVEL SECURITY;
ALTER TABLE document_ocr_edits DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS node_amendments_write_policy ON node_amendments;
DROP POLICY IF EXISTS node_amendments_read_policy ON node_amendments;
ALTER TABLE node_amendments NO FORCE ROW LEVEL SECURITY;
ALTER TABLE node_amendments DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS node_embeddings_write_policy ON node_embeddings;
DROP POLICY IF EXISTS node_embeddings_read_policy ON node_embeddings;
ALTER TABLE node_embeddings NO FORCE ROW LEVEL SECURITY;
ALTER TABLE node_embeddings DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS source_spans_write_policy ON source_spans;
DROP POLICY IF EXISTS source_spans_read_policy ON source_spans;
ALTER TABLE source_spans NO FORCE ROW LEVEL SECURITY;
ALTER TABLE source_spans DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS source_pages_write_policy ON source_pages;
DROP POLICY IF EXISTS source_pages_read_policy ON source_pages;
ALTER TABLE source_pages NO FORCE ROW LEVEL SECURITY;
ALTER TABLE source_pages DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS document_nodes_write_policy ON document_nodes;
DROP POLICY IF EXISTS document_nodes_read_policy ON document_nodes;
ALTER TABLE document_nodes NO FORCE ROW LEVEL SECURITY;
ALTER TABLE document_nodes DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS document_versions_write_policy ON document_versions;
DROP POLICY IF EXISTS document_versions_read_policy ON document_versions;
ALTER TABLE document_versions NO FORCE ROW LEVEL SECURITY;
ALTER TABLE document_versions DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS documents_write_policy ON documents;
DROP POLICY IF EXISTS documents_read_policy ON documents;
ALTER TABLE documents NO FORCE ROW LEVEL SECURITY;
ALTER TABLE documents DISABLE ROW LEVEL SECURITY;

CREATE OR REPLACE VIEW authorized_categories AS
SELECT ca.category_id, ca.user_id
FROM category_acl ca
JOIN categories c ON c.id = ca.category_id
JOIN users u ON u.id = ca.user_id
WHERE ca.can_query
  AND c.deleted_at IS NULL
  AND u.disabled_at IS NULL
  AND current_setting('app.user_id', true) <> ''
  AND ca.user_id = current_setting('app.user_id', true)::uuid;

CREATE OR REPLACE VIEW authorized_nodes AS
SELECT DISTINCT n.id, n.document_id, n.document_version_id, n.parent_id,
       n.node_type, n.label_original, n.path, n.text_original, n.text_indexed,
       n.text_normalized, n.text_folded, n.page_start, n.page_end, n.source_span_id,
       n.parse_confidence, n.review_status, n.node_effective_from, n.node_effective_to,
       n.applicability_id, n.created_at
FROM document_nodes n
JOIN document_versions dv ON dv.id = n.document_version_id AND dv.review_status = 'approved'
  AND dv.retired_at IS NULL
JOIN documents d ON d.id = n.document_id AND d.deleted_at IS NULL
  AND d.suspended_at IS NULL
JOIN document_categories dc ON dc.document_id = d.id
JOIN authorized_categories ac ON ac.category_id = dc.category_id
WHERE current_setting('app.user_id', true) <> ''
  AND ac.user_id = current_setting('app.user_id', true)::uuid
  AND n.review_status = 'approved'
UNION
SELECT DISTINCT n.id, n.document_id, n.document_version_id, n.parent_id,
       n.node_type, n.label_original, n.path, n.text_original, n.text_indexed,
       n.text_normalized, n.text_folded, n.page_start, n.page_end, n.source_span_id,
       n.parse_confidence, n.review_status, n.node_effective_from, n.node_effective_to,
       n.applicability_id, n.created_at
FROM document_nodes n
JOIN document_versions dv ON dv.id = n.document_version_id AND dv.review_status = 'approved'
  AND dv.retired_at IS NULL
JOIN documents d ON d.id = n.document_id AND d.deleted_at IS NULL
  AND d.suspended_at IS NULL
JOIN document_acl da ON da.document_id = d.id
JOIN users u ON u.id = da.user_id AND u.disabled_at IS NULL
WHERE da.can_query
  AND da.user_id = current_setting('app.user_id', true)::uuid
  AND n.review_status = 'approved';

DROP FUNCTION IF EXISTS app_document_readable(UUID);
DROP FUNCTION IF EXISTS app_document_row_readable(UUID, TIMESTAMPTZ, TIMESTAMPTZ, TEXT, SMALLINT, BOOLEAN);
DROP FUNCTION IF EXISTS app_rls_bypass_allowed();
DROP FUNCTION IF EXISTS app_effective_clearance(UUID);
DROP FUNCTION IF EXISTS app_current_user_id();
