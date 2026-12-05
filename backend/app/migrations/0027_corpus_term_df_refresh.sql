-- Populate corpus_term_df (unigrams + adjacent bigrams on text_folded) inside
-- app_refresh_corpus_stats() so storage/relevance.py IDF cache hits instead of
-- falling back to live per-request PostgreSQL scans.

CREATE OR REPLACE FUNCTION app_refresh_corpus_stats() RETURNS INTEGER
LANGUAGE plpgsql VOLATILE AS $$
DECLARE
  v_prev_scope TEXT;
  v_total INTEGER;
BEGIN
  v_prev_scope := current_setting('app.rls_scope', true);
  BEGIN
    PERFORM set_config('app.rls_scope', 'system', true);
    PERFORM pg_advisory_xact_lock(724918231);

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

    DELETE FROM corpus_term_df;

    WITH active_nodes AS (
      SELECT
        n.id,
        array_remove(
          regexp_split_to_array(lower(COALESCE(n.text_folded, '')), '[^0-9a-z]+'),
          ''
        ) AS toks
      FROM document_nodes n
      JOIN document_versions dv ON dv.id = n.document_version_id
      JOIN documents d ON d.id = n.document_id
      WHERE n.review_status = 'approved'
        AND dv.review_status = 'approved'
        AND dv.retired_at IS NULL
        AND d.deleted_at IS NULL
        AND d.suspended_at IS NULL
    ),
    node_terms AS (
      SELECT DISTINCT an.id AS node_id, tok AS term_folded
      FROM active_nodes an
      CROSS JOIN LATERAL unnest(an.toks) AS tok
      WHERE length(tok) > 0 AND length(tok) <= 64
      UNION
      SELECT DISTINCT an.id AS node_id, (an.toks[i] || ' ' || an.toks[i + 1]) AS term_folded
      FROM active_nodes an
      CROSS JOIN LATERAL generate_series(
        1,
        GREATEST(0, COALESCE(array_length(an.toks, 1), 0) - 1)
      ) AS i
      WHERE length(an.toks[i]) > 0
        AND length(an.toks[i + 1]) > 0
        AND (length(an.toks[i]) + length(an.toks[i + 1]) + 1) <= 128
    )
    INSERT INTO corpus_term_df (term_folded, df, updated_at)
    SELECT term_folded, count(*)::int, now()
    FROM node_terms
    GROUP BY term_folded;

    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
    RETURN COALESCE(v_total, 0);
  EXCEPTION WHEN OTHERS THEN
    PERFORM set_config('app.rls_scope', COALESCE(NULLIF(v_prev_scope, ''), 'user'), true);
    RAISE;
  END;
END;
$$;
