-- Rollback 0027: restore 0026's app_refresh_corpus_stats() definition (total_nodes only).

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
