-- PostgreSQL Row-Level Security (RLS), centralized document readability function,
-- and updated authorized_categories / authorized_nodes views enforcing classification_rank.

CREATE FUNCTION app_current_user_id() RETURNS UUID LANGUAGE plpgsql STABLE AS $$
DECLARE
  raw_id TEXT;
BEGIN
  raw_id := NULLIF(btrim(COALESCE(current_setting('app.user_id', true), '')), '');
  IF raw_id IS NULL THEN
    RETURN NULL;
  END IF;
  RETURN raw_id::uuid;
EXCEPTION WHEN invalid_text_representation THEN
  RETURN NULL;
END;
$$;

CREATE FUNCTION app_effective_clearance(uid UUID) RETURNS SMALLINT LANGUAGE plpgsql STABLE AS $$
DECLARE
  user_rank SMALLINT;
  ctx_raw TEXT;
  ctx_rank SMALLINT;
BEGIN
  IF uid IS NULL THEN
    RETURN -1;
  END IF;
  SELECT u.clearance_rank
    INTO user_rank
  FROM users u
  WHERE u.id = uid
    AND u.disabled_at IS NULL
    AND (u.clearance_expires_at IS NULL OR u.clearance_expires_at > now());
  IF user_rank IS NULL THEN
    RETURN -1;
  END IF;
  ctx_raw := NULLIF(btrim(COALESCE(current_setting('app.clearance_rank', true), '')), '');
  IF ctx_raw IS NOT NULL THEN
    ctx_rank := ctx_raw::smallint;
    IF ctx_rank < user_rank THEN
      user_rank := ctx_rank;
    END IF;
  END IF;
  RETURN user_rank;
EXCEPTION WHEN invalid_text_representation THEN
  RETURN -1;
END;
$$;

CREATE FUNCTION app_rls_bypass_allowed() RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
  SELECT COALESCE(NULLIF(current_setting('app.rls_scope', true), ''), 'user')
         IN ('system', 'admin_staff');
$$;

CREATE FUNCTION app_document_row_readable(
  doc_id UUID,
  doc_deleted_at TIMESTAMPTZ,
  doc_suspended_at TIMESTAMPTZ,
  doc_classification_state TEXT,
  doc_classification_rank SMALLINT,
  doc_explicit_acl_only BOOLEAN
) RETURNS BOOLEAN LANGUAGE plpgsql STABLE AS $$
DECLARE
  uid UUID;
  eff SMALLINT;
BEGIN
  IF doc_id IS NULL
     OR doc_deleted_at IS NOT NULL
     OR doc_suspended_at IS NOT NULL
     OR doc_classification_state = 'recalled' THEN
    RETURN FALSE;
  END IF;
  uid := app_current_user_id();
  IF uid IS NULL THEN
    RETURN FALSE;
  END IF;
  eff := app_effective_clearance(uid);
  IF eff < 0 OR doc_classification_rank > eff THEN
    RETURN FALSE;
  END IF;
  IF doc_explicit_acl_only THEN
    RETURN EXISTS (
      SELECT 1
      FROM document_acl da
      WHERE da.document_id = doc_id
        AND da.user_id = uid
        AND da.can_query
        AND (da.expires_at IS NULL OR da.expires_at > now())
    );
  END IF;
  RETURN (
    EXISTS (
      SELECT 1
      FROM users u
      WHERE u.id = uid
        AND u.disabled_at IS NULL
        AND u.all_categories
    )
    OR EXISTS (
      SELECT 1
      FROM document_acl da
      WHERE da.document_id = doc_id
        AND da.user_id = uid
        AND da.can_query
        AND (da.expires_at IS NULL OR da.expires_at > now())
    )
    OR EXISTS (
      SELECT 1
      FROM document_categories dc
      JOIN categories c ON c.id = dc.category_id AND c.deleted_at IS NULL
      JOIN category_acl ca ON ca.category_id = c.id
      WHERE dc.document_id = doc_id
        AND ca.user_id = uid
        AND ca.can_query
        AND (ca.expires_at IS NULL OR ca.expires_at > now())
    )
  );
END;
$$;

CREATE FUNCTION app_document_readable(doc_id UUID) RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN doc_id IS NULL THEN FALSE ELSE EXISTS (
    SELECT 1
    FROM documents d
    WHERE d.id = doc_id
      AND app_document_row_readable(
        d.id,
        d.deleted_at,
        d.suspended_at,
        d.classification_state::text,
        d.classification_rank,
        d.explicit_acl_only
      )
  ) END;
$$;

CREATE OR REPLACE VIEW authorized_categories AS
SELECT ca.category_id, ca.user_id
FROM category_acl ca
JOIN categories c ON c.id = ca.category_id
JOIN users u ON u.id = ca.user_id
WHERE ca.can_query
  AND (ca.expires_at IS NULL OR ca.expires_at > now())
  AND c.deleted_at IS NULL
  AND u.disabled_at IS NULL
  AND app_current_user_id() IS NOT NULL
  AND ca.user_id = app_current_user_id();

CREATE OR REPLACE VIEW authorized_nodes AS
SELECT n.id, n.document_id, n.document_version_id, n.parent_id,
       n.node_type, n.label_original, n.path, n.text_original, n.text_indexed,
       n.text_normalized, n.text_folded, n.page_start, n.page_end, n.source_span_id,
       n.parse_confidence, n.review_status, n.node_effective_from, n.node_effective_to,
       n.applicability_id, n.created_at
FROM document_nodes n
JOIN document_versions dv
  ON dv.id = n.document_version_id
 AND dv.review_status = 'approved'
 AND dv.retired_at IS NULL
JOIN documents d
  ON d.id = n.document_id
 AND app_document_readable(d.id)
WHERE n.review_status = 'approved';

-- Enable and force RLS across document/content/analysis relations.
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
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
CREATE POLICY documents_write_policy ON documents FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY document_versions_read_policy ON document_versions FOR SELECT
  USING (app_rls_bypass_allowed() OR app_document_readable(document_id));
CREATE POLICY document_versions_write_policy ON document_versions FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE document_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_nodes FORCE ROW LEVEL SECURITY;
CREATE POLICY document_nodes_read_policy ON document_nodes FOR SELECT
  USING (app_rls_bypass_allowed() OR app_document_readable(document_id));
CREATE POLICY document_nodes_write_policy ON document_nodes FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE source_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE source_pages FORCE ROW LEVEL SECURITY;
CREATE POLICY source_pages_read_policy ON source_pages FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM document_versions dv
      WHERE dv.id = document_version_id AND app_document_readable(dv.document_id)
    )
  );
CREATE POLICY source_pages_write_policy ON source_pages FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE source_spans ENABLE ROW LEVEL SECURITY;
ALTER TABLE source_spans FORCE ROW LEVEL SECURITY;
CREATE POLICY source_spans_read_policy ON source_spans FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM source_pages sp
      JOIN document_versions dv ON dv.id = sp.document_version_id
      WHERE sp.id = page_id AND app_document_readable(dv.document_id)
    )
  );
CREATE POLICY source_spans_write_policy ON source_spans FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE node_embeddings ENABLE ROW LEVEL SECURITY;
ALTER TABLE node_embeddings FORCE ROW LEVEL SECURITY;
CREATE POLICY node_embeddings_read_policy ON node_embeddings FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM document_nodes dn
      WHERE dn.id = document_node_id AND app_document_readable(dn.document_id)
    )
  );
CREATE POLICY node_embeddings_write_policy ON node_embeddings FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE node_amendments ENABLE ROW LEVEL SECURITY;
ALTER TABLE node_amendments FORCE ROW LEVEL SECURITY;
CREATE POLICY node_amendments_read_policy ON node_amendments FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR (
      EXISTS (
        SELECT 1 FROM document_nodes dn
        WHERE dn.id = source_node_id AND app_document_readable(dn.document_id)
      )
      AND (target_document_id IS NULL OR app_document_readable(target_document_id))
    )
  );
CREATE POLICY node_amendments_write_policy ON node_amendments FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE document_ocr_edits ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_ocr_edits FORCE ROW LEVEL SECURITY;
CREATE POLICY document_ocr_edits_read_policy ON document_ocr_edits FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM document_versions dv
      WHERE dv.id = document_version_id AND app_document_readable(dv.document_id)
    )
  );
CREATE POLICY document_ocr_edits_write_policy ON document_ocr_edits FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());

ALTER TABLE conflict_review_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE conflict_review_runs FORCE ROW LEVEL SECURITY;
CREATE POLICY conflict_review_runs_read_policy ON conflict_review_runs FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR (
      requested_by = app_current_user_id()
      AND max_classification_rank <= app_effective_clearance(app_current_user_id())
    )
  );
CREATE POLICY conflict_review_runs_write_policy ON conflict_review_runs FOR ALL
  USING (
    app_rls_bypass_allowed()
    OR (
      requested_by = app_current_user_id()
      AND max_classification_rank <= app_effective_clearance(app_current_user_id())
    )
  )
  WITH CHECK (
    app_rls_bypass_allowed()
    OR (
      requested_by = app_current_user_id()
      AND max_classification_rank <= app_effective_clearance(app_current_user_id())
    )
  );

ALTER TABLE conflict_findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE conflict_findings FORCE ROW LEVEL SECURITY;
CREATE POLICY conflict_findings_read_policy ON conflict_findings FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR (app_document_readable(document_a_id) AND app_document_readable(document_b_id))
  );
CREATE POLICY conflict_findings_write_policy ON conflict_findings FOR ALL
  USING (app_rls_bypass_allowed())
  WITH CHECK (app_rls_bypass_allowed());
