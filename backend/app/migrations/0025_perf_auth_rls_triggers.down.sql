-- Rollback 0025_perf_auth_rls_triggers.sql

DROP TRIGGER IF EXISTS document_lookup_categories_change ON categories;
DROP TRIGGER IF EXISTS document_lookup_document_categories_change ON document_categories;

DROP POLICY IF EXISTS documents_read_policy ON documents;
CREATE POLICY documents_read_policy ON documents FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR app_document_row_readable(
      id,
      deleted_at,
      suspended_at,
      classification_state::text,
      classification_rank,
      explicit_acl_only
    )
  );

CREATE OR REPLACE FUNCTION app_readable_document_ids() RETURNS SETOF UUID
LANGUAGE sql STABLE AS $$
  SELECT d.id FROM documents d;
$$;

DROP INDEX IF EXISTS documents_active_rank_idx;
DROP INDEX IF EXISTS category_acl_user_query_idx;
DROP INDEX IF EXISTS document_acl_user_query_idx;
DROP INDEX IF EXISTS auth_sessions_active_token_idx;
