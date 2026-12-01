-- Optimize RLS evaluation and allow GIN full-text search indexes to run under user RLS
-- without bypassing document readability, clearance rank, or ACL enforcement.

CREATE INDEX IF NOT EXISTS document_nodes_version_approved_idx
  ON document_nodes (document_version_id, id)
  WHERE review_status = 'approved';

CREATE INDEX IF NOT EXISTS document_nodes_document_approved_idx
  ON document_nodes (document_id)
  WHERE review_status = 'approved';

CREATE INDEX IF NOT EXISTS source_spans_page_idx
  ON source_spans (page_id);

CREATE INDEX IF NOT EXISTS document_categories_category_doc_idx
  ON document_categories (category_id, document_id);

-- Single-shot STABLE helper returning readable document IDs for the current user.
-- Evaluated once per query as a Hashed SubPlan instead of re-executing PL/pgSQL per row.
CREATE OR REPLACE FUNCTION app_readable_document_ids() RETURNS SETOF UUID
LANGUAGE sql STABLE AS $$
  SELECT d.id FROM documents d;
$$;

-- Replace per-row PL/pgSQL RLS checks on child tables with InitPlan-friendly subqueries
-- while keeping identical authorization semantics via documents_read_policy.
DROP POLICY IF EXISTS document_versions_read_policy ON document_versions;
CREATE POLICY document_versions_read_policy ON document_versions FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR document_id IN (SELECT app_readable_document_ids())
  );

DROP POLICY IF EXISTS document_nodes_read_policy ON document_nodes;
CREATE POLICY document_nodes_read_policy ON document_nodes FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR document_id IN (SELECT app_readable_document_ids())
  );

DROP POLICY IF EXISTS source_pages_read_policy ON source_pages;
CREATE POLICY source_pages_read_policy ON source_pages FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM document_versions dv
      WHERE dv.id = document_version_id
        AND dv.document_id IN (SELECT app_readable_document_ids())
    )
  );

DROP POLICY IF EXISTS source_spans_read_policy ON source_spans;
CREATE POLICY source_spans_read_policy ON source_spans FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR EXISTS (
      SELECT 1 FROM source_pages sp
      JOIN document_versions dv ON dv.id = sp.document_version_id
      WHERE sp.id = page_id
        AND dv.document_id IN (SELECT app_readable_document_ids())
    )
  );

-- Authorized GIN full-text candidate pre-filter:
-- PostgreSQL cannot push non-LEAKPROOF to_tsvector/@@ predicates below an RLS barrier
-- into GIN indexes, which caused topic search to scan document_nodes_stale_normalization
-- and nested-loop seq-scan versions/documents.  This helper enforces the exact same
-- user readability set first (via app_readable_document_ids), then executes the GIN
-- lookup strictly intersected with those authorized document IDs and restores rls_scope.
CREATE OR REPLACE FUNCTION app_search_matched_node_ids(
  p_version_ids UUID[],
  p_phrase TEXT,
  p_phrase_folded TEXT,
  p_any_terms TEXT[],
  p_terms_indexed TEXT,
  p_terms_folded TEXT,
  p_doc_number TEXT,
  p_kind TEXT,
  p_require_span BOOLEAN DEFAULT FALSE
) RETURNS TABLE (node_id UUID)
LANGUAGE plpgsql VOLATILE AS $$
DECLARE
  v_bypass BOOLEAN;
  v_allowed_docs UUID[];
  v_prev_scope TEXT;
  v_any_tsq tsquery;
  v_span_sql TEXT;
BEGIN
  IF p_version_ids IS NULL OR COALESCE(array_length(p_version_ids, 1), 0) = 0 THEN
    RETURN;
  END IF;
  v_bypass := app_rls_bypass_allowed();
  IF NOT v_bypass THEN
    SELECT ARRAY(SELECT app_readable_document_ids()) INTO v_allowed_docs;
    IF v_allowed_docs IS NULL OR COALESCE(array_length(v_allowed_docs, 1), 0) = 0 THEN
      RETURN;
    END IF;
  END IF;
  v_span_sql := CASE WHEN p_require_span THEN ' AND n.source_span_id IS NOT NULL' ELSE '' END;
  v_prev_scope := current_setting('app.rls_scope', true);
  BEGIN
    PERFORM set_config('app.rls_scope', 'system', true);
    IF p_kind = 'phrase' THEN
      IF COALESCE(p_doc_number, '') <> '' THEN
        RETURN QUERY EXECUTE
          'SELECT n.id FROM document_nodes n'
          || ' WHERE n.document_version_id = ANY($1)'
          || ' AND ($2 OR n.document_id = ANY($3))'
          || ' AND n.review_status = ''approved'''
          || v_span_sql
          USING p_version_ids, v_bypass, v_allowed_docs;
      ELSIF COALESCE(p_phrase, '') <> '' AND COALESCE(p_phrase_folded, '') <> '' THEN
        RETURN QUERY EXECUTE
          'SELECT n.id FROM document_nodes n'
          || ' WHERE n.document_version_id = ANY($1)'
          || ' AND ($2 OR n.document_id = ANY($3))'
          || ' AND n.review_status = ''approved'''
          || v_span_sql
          || ' AND to_tsvector(''simple''::regconfig, n.text_folded)'
          || '     @@ phraseto_tsquery(''simple''::regconfig, $4)'
          || ' AND (to_tsvector(''simple''::regconfig, n.text_indexed)'
          || '      @@ plainto_tsquery(''simple''::regconfig, $5)'
          || '   OR to_tsvector(''simple''::regconfig, n.text_folded)'
          || '      @@ plainto_tsquery(''simple''::regconfig, $6))'
          USING p_version_ids, v_bypass, v_allowed_docs,
                p_phrase_folded, p_terms_indexed, p_terms_folded;
      END IF;
    ELSIF p_kind = 'terms' THEN
      IF COALESCE(p_doc_number, '') <> '' THEN
        RETURN QUERY EXECUTE
          'SELECT n.id FROM document_nodes n'
          || ' WHERE n.document_version_id = ANY($1)'
          || ' AND ($2 OR n.document_id = ANY($3))'
          || ' AND n.review_status = ''approved'''
          || v_span_sql
          USING p_version_ids, v_bypass, v_allowed_docs;
      ELSE
        RETURN QUERY EXECUTE
          'SELECT n.id FROM document_nodes n'
          || ' WHERE n.document_version_id = ANY($1)'
          || ' AND ($2 OR n.document_id = ANY($3))'
          || ' AND n.review_status = ''approved'''
          || v_span_sql
          || ' AND (to_tsvector(''simple''::regconfig, n.text_indexed)'
          || '      @@ plainto_tsquery(''simple''::regconfig, $4)'
          || '   OR to_tsvector(''simple''::regconfig, n.text_folded)'
          || '      @@ plainto_tsquery(''simple''::regconfig, $5))'
          USING p_version_ids, v_bypass, v_allowed_docs, p_terms_indexed, p_terms_folded;
      END IF;
    ELSIF p_kind = 'approximate' THEN
      IF p_any_terms IS NOT NULL AND COALESCE(array_length(p_any_terms, 1), 0) > 0 THEN
        SELECT to_tsquery('simple'::regconfig, string_agg(quote_literal(t), ' | '))
          INTO v_any_tsq
          FROM unnest(p_any_terms) AS t
          WHERE t IS NOT NULL AND t <> '';
        IF v_any_tsq IS NOT NULL THEN
          RETURN QUERY EXECUTE
            'SELECT n.id FROM document_nodes n'
            || ' WHERE n.document_version_id = ANY($1)'
            || ' AND ($2 OR n.document_id = ANY($3))'
            || ' AND n.review_status = ''approved'''
            || v_span_sql
            || ' AND (to_tsvector(''simple''::regconfig, n.text_indexed) @@ $4'
            || '   OR to_tsvector(''simple''::regconfig, n.text_folded) @@ $4)'
            USING p_version_ids, v_bypass, v_allowed_docs, v_any_tsq;
        END IF;
      END IF;
    END IF;
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
  EXCEPTION WHEN OTHERS THEN
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
    RAISE;
  END;
END;
$$;

CREATE OR REPLACE FUNCTION app_search_concept_node_ids(
  p_version_ids UUID[],
  p_phrases TEXT[],
  p_mode TEXT
) RETURNS TABLE (node_id UUID)
LANGUAGE plpgsql VOLATILE AS $$
DECLARE
  v_bypass BOOLEAN;
  v_allowed_docs UUID[];
  v_prev_scope TEXT;
  v_tsq tsquery;
BEGIN
  IF p_version_ids IS NULL OR COALESCE(array_length(p_version_ids, 1), 0) = 0
     OR p_phrases IS NULL OR COALESCE(array_length(p_phrases, 1), 0) = 0 THEN
    RETURN;
  END IF;
  v_bypass := app_rls_bypass_allowed();
  IF NOT v_bypass THEN
    SELECT ARRAY(SELECT app_readable_document_ids()) INTO v_allowed_docs;
    IF v_allowed_docs IS NULL OR COALESCE(array_length(v_allowed_docs, 1), 0) = 0 THEN
      RETURN;
    END IF;
  END IF;
  IF p_mode = 'phrase' THEN
    SELECT to_tsquery(
             'simple'::regconfig,
             string_agg(phraseto_tsquery('simple'::regconfig, phrase)::text, ' | ')
           )
      INTO v_tsq
      FROM unnest(p_phrases) AS phrase
      WHERE phrase IS NOT NULL AND btrim(phrase) <> '';
  ELSE
    SELECT to_tsquery(
             'simple'::regconfig,
             string_agg(plainto_tsquery('simple'::regconfig, phrase)::text, ' | ')
           )
      INTO v_tsq
      FROM unnest(p_phrases) AS phrase
      WHERE phrase IS NOT NULL AND btrim(phrase) <> '';
  END IF;
  IF v_tsq IS NULL THEN
    RETURN;
  END IF;
  v_prev_scope := current_setting('app.rls_scope', true);
  BEGIN
    PERFORM set_config('app.rls_scope', 'system', true);
    IF p_mode = 'phrase' THEN
      RETURN QUERY EXECUTE
        'SELECT n.id FROM document_nodes n'
        || ' WHERE n.document_version_id = ANY($1)'
        || ' AND ($2 OR n.document_id = ANY($3))'
        || ' AND n.review_status = ''approved'''
        || ' AND to_tsvector(''simple''::regconfig, n.text_folded) @@ $4'
        USING p_version_ids, v_bypass, v_allowed_docs, v_tsq;
    ELSE
      RETURN QUERY EXECUTE
        'SELECT n.id FROM document_nodes n'
        || ' WHERE n.document_version_id = ANY($1)'
        || ' AND ($2 OR n.document_id = ANY($3))'
        || ' AND n.review_status = ''approved'''
        || ' AND (to_tsvector(''simple''::regconfig, n.text_folded) @@ $4'
        || '   OR to_tsvector(''simple''::regconfig, n.text_indexed) @@ $4)'
        USING p_version_ids, v_bypass, v_allowed_docs, v_tsq;
    END IF;
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
  EXCEPTION WHEN OTHERS THEN
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
    RAISE;
  END;
END;
$$;
