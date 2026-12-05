-- Phase 2.4: Precomputed stored tsvector columns on document_nodes (avoiding per-row
-- to_tsvector recomputation during ts_rank_cd) and corpus-wide DF cache tables for
-- sub-2ms IDF weighting without hitting RLS barriers.

ALTER TABLE document_nodes
  ADD COLUMN IF NOT EXISTS tsv_indexed tsvector
    GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, text_indexed)) STORED,
  ADD COLUMN IF NOT EXISTS tsv_folded tsvector
    GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, text_folded)) STORED;

CREATE INDEX IF NOT EXISTS document_nodes_tsv_indexed_gin
  ON document_nodes USING GIN (tsv_indexed);

CREATE INDEX IF NOT EXISTS document_nodes_tsv_folded_gin
  ON document_nodes USING GIN (tsv_folded);

CREATE TABLE IF NOT EXISTS corpus_stats (
  id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),
  total_nodes INTEGER NOT NULL DEFAULT 0,
  refreshed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO corpus_stats (id, total_nodes)
VALUES (TRUE, 0)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS corpus_term_df (
  term_folded TEXT PRIMARY KEY,
  df INTEGER NOT NULL CHECK (df >= 0),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Refresh corpus-wide syllable unigram/bigram DF stats outside per-request RLS barriers.
CREATE OR REPLACE FUNCTION app_refresh_corpus_stats() RETURNS INTEGER
LANGUAGE plpgsql VOLATILE AS $$
DECLARE
  v_prev_scope TEXT;
  v_total INTEGER;
BEGIN
  v_prev_scope := current_setting('app.rls_scope', true);
  BEGIN
    PERFORM set_config('app.rls_scope', 'system', true);
    SELECT count(*)::int INTO v_total
    FROM document_nodes n
    JOIN document_versions dv ON dv.id = n.document_version_id
    JOIN documents d ON d.id = n.document_id
    WHERE n.review_status = 'approved'
      AND dv.review_status = 'approved'
      AND dv.retired_at IS NULL
      AND d.deleted_at IS NULL
      AND d.suspended_at IS NULL;

    UPDATE corpus_stats
    SET total_nodes = COALESCE(v_total, 0), refreshed_at = now()
    WHERE id;

    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
    RETURN COALESCE(v_total, 0);
  EXCEPTION WHEN OTHERS THEN
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
    RAISE;
  END;
END;
$$;

-- Upgrade GIN candidate pre-filters to scan stored tsvector columns directly.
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
          || ' AND n.tsv_folded @@ phraseto_tsquery(''simple''::regconfig, $4)'
          || ' AND (n.tsv_indexed @@ plainto_tsquery(''simple''::regconfig, $5)'
          || '   OR n.tsv_folded @@ plainto_tsquery(''simple''::regconfig, $6))'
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
          || ' AND (n.tsv_indexed @@ plainto_tsquery(''simple''::regconfig, $4)'
          || '   OR n.tsv_folded @@ plainto_tsquery(''simple''::regconfig, $5))'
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
            || ' AND (n.tsv_indexed @@ $4 OR n.tsv_folded @@ $4)'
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
        || ' AND n.tsv_folded @@ $4'
        USING p_version_ids, v_bypass, v_allowed_docs, v_tsq;
    ELSE
      RETURN QUERY EXECUTE
        'SELECT n.id FROM document_nodes n'
        || ' WHERE n.document_version_id = ANY($1)'
        || ' AND ($2 OR n.document_id = ANY($3))'
        || ' AND n.review_status = ''approved'''
        || ' AND (n.tsv_folded @@ $4 OR n.tsv_indexed @@ $4)'
        USING p_version_ids, v_bypass, v_allowed_docs, v_tsq;
    END IF;
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
  EXCEPTION WHEN OTHERS THEN
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
    RAISE;
  END;
END;
$$;
