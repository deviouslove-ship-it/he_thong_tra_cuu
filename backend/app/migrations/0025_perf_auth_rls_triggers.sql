-- Phase 1.3 & 1.4: Set-based RLS readability, lookup revision triggers on categories,
-- and targeted indexes for high-concurrency authentication and ACL evaluation.

CREATE INDEX IF NOT EXISTS auth_sessions_active_token_idx
  ON auth_sessions (token_hash)
  WHERE revoked_at IS NULL;

CREATE INDEX IF NOT EXISTS document_acl_user_query_idx
  ON document_acl (user_id, document_id)
  WHERE can_query;

CREATE INDEX IF NOT EXISTS category_acl_user_query_idx
  ON category_acl (user_id, category_id)
  WHERE can_query;

CREATE INDEX IF NOT EXISTS documents_active_rank_idx
  ON documents (classification_rank, id)
  WHERE deleted_at IS NULL
    AND suspended_at IS NULL
    AND classification_state <> 'recalled';

-- Set-based readable document IDs evaluated once per statement (no per-row PL/pgSQL).
-- Safe under both non-superuser RLS and superuser dev/test connections.
CREATE OR REPLACE FUNCTION app_readable_document_ids() RETURNS SETOF UUID
LANGUAGE sql STABLE AS $$
  WITH ctx AS (
    SELECT app_current_user_id() AS uid,
           app_effective_clearance(app_current_user_id()) AS eff
  ),
  actor AS (
    SELECT c.uid,
           c.eff,
           COALESCE(
             (SELECT u.all_categories
              FROM users u
              WHERE u.id = c.uid AND u.disabled_at IS NULL),
             FALSE
           ) AS all_cats
    FROM ctx c
  )
  SELECT d.id
  FROM documents d
  CROSS JOIN actor a
  WHERE a.uid IS NOT NULL
    AND a.eff >= 0
    AND d.deleted_at IS NULL
    AND d.suspended_at IS NULL
    AND d.classification_state <> 'recalled'
    AND d.classification_rank <= a.eff
    AND (
      CASE WHEN d.explicit_acl_only THEN
        EXISTS (
          SELECT 1
          FROM document_acl da
          WHERE da.document_id = d.id
            AND da.user_id = a.uid
            AND da.can_query
            AND (da.expires_at IS NULL OR da.expires_at > now())
        )
      ELSE (
        a.all_cats
        OR EXISTS (
          SELECT 1
          FROM document_acl da
          WHERE da.document_id = d.id
            AND da.user_id = a.uid
            AND da.can_query
            AND (da.expires_at IS NULL OR da.expires_at > now())
        )
        OR EXISTS (
          SELECT 1
          FROM document_categories dc
          JOIN categories c ON c.id = dc.category_id AND c.deleted_at IS NULL
          JOIN category_acl ca ON ca.category_id = c.id
          WHERE dc.document_id = d.id
            AND ca.user_id = a.uid
            AND ca.can_query
            AND (ca.expires_at IS NULL OR ca.expires_at > now())
        )
      )
      END
    );
$$;

-- Replace per-row PL/pgSQL policy on documents with an InitPlan-friendly SQL expression.
DROP POLICY IF EXISTS documents_read_policy ON documents;
CREATE POLICY documents_read_policy ON documents FOR SELECT
  USING (
    app_rls_bypass_allowed()
    OR (
      deleted_at IS NULL
      AND suspended_at IS NULL
      AND classification_state <> 'recalled'
      AND app_current_user_id() IS NOT NULL
      AND app_effective_clearance(app_current_user_id()) >= 0
      AND classification_rank <= app_effective_clearance(app_current_user_id())
      AND (
        CASE WHEN explicit_acl_only THEN
          EXISTS (
            SELECT 1
            FROM document_acl da
            WHERE da.document_id = documents.id
              AND da.user_id = app_current_user_id()
              AND da.can_query
              AND (da.expires_at IS NULL OR da.expires_at > now())
          )
        ELSE (
          EXISTS (
            SELECT 1
            FROM users u
            WHERE u.id = app_current_user_id()
              AND u.disabled_at IS NULL
              AND u.all_categories
          )
          OR EXISTS (
            SELECT 1
            FROM document_acl da
            WHERE da.document_id = documents.id
              AND da.user_id = app_current_user_id()
              AND da.can_query
              AND (da.expires_at IS NULL OR da.expires_at > now())
          )
          OR EXISTS (
            SELECT 1
            FROM document_categories dc
            JOIN categories c ON c.id = dc.category_id AND c.deleted_at IS NULL
            JOIN category_acl ca ON ca.category_id = c.id
            WHERE dc.document_id = documents.id
              AND ca.user_id = app_current_user_id()
              AND ca.can_query
              AND (ca.expires_at IS NULL OR ca.expires_at > now())
          )
        )
        END
      )
    )
  );

-- Complete lookup revision invalidation coverage for category mappings and soft-deletes.
DROP TRIGGER IF EXISTS document_lookup_document_categories_change ON document_categories;
CREATE TRIGGER document_lookup_document_categories_change
  AFTER INSERT OR UPDATE OR DELETE
  ON document_categories FOR EACH STATEMENT
  EXECUTE FUNCTION bump_document_lookup_revision();

DROP TRIGGER IF EXISTS document_lookup_categories_change ON categories;
CREATE TRIGGER document_lookup_categories_change
  AFTER UPDATE OF deleted_at OR DELETE
  ON categories FOR EACH STATEMENT
  EXECUTE FUNCTION bump_document_lookup_revision();
