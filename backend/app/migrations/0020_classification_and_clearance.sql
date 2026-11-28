-- Classification levels (0..3), user security clearance, ACL expiry, encrypted source metadata,
-- embedding classification partition column, and lookup invalidation triggers.

UPDATE documents
SET classification_level = CASE upper(btrim(coalesce(classification_level, '')))
  WHEN 'MAT' THEN 'MAT'
  WHEN 'TOI_MAT' THEN 'TOI_MAT'
  WHEN 'TUYET_MAT' THEN 'TUYET_MAT'
  ELSE 'THUONG'
END;

ALTER TABLE documents
  ALTER COLUMN classification_level SET DEFAULT 'THUONG',
  ADD COLUMN classification_rank SMALLINT NOT NULL DEFAULT 0
    CHECK (classification_rank BETWEEN 0 AND 3),
  ADD COLUMN classification_state TEXT NOT NULL DEFAULT 'active'
    CHECK (classification_state IN ('active', 'extended', 'declassified', 'recalled')),
  ADD COLUMN secret_registry_no TEXT,
  ADD COLUMN protect_until DATE,
  ADD COLUMN classified_by UUID REFERENCES users(id),
  ADD COLUMN classified_at TIMESTAMPTZ,
  ADD COLUMN declassified_by UUID REFERENCES users(id),
  ADD COLUMN declassified_at TIMESTAMPTZ,
  ADD COLUMN classification_note TEXT,
  ADD COLUMN explicit_acl_only BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE documents
SET classification_rank = CASE classification_level
  WHEN 'MAT' THEN 1
  WHEN 'TOI_MAT' THEN 2
  WHEN 'TUYET_MAT' THEN 3
  ELSE 0
END;

ALTER TABLE documents
  ADD CONSTRAINT documents_classification_match CHECK (
    (classification_level = 'THUONG' AND classification_rank = 0)
    OR (classification_level = 'MAT' AND classification_rank = 1)
    OR (classification_level = 'TOI_MAT' AND classification_rank = 2)
    OR (classification_level = 'TUYET_MAT' AND classification_rank = 3)
  );

CREATE INDEX documents_classification_active_idx
  ON documents (classification_rank)
  WHERE deleted_at IS NULL AND suspended_at IS NULL;

ALTER TABLE users
  ADD COLUMN clearance_rank SMALLINT NOT NULL DEFAULT 0
    CHECK (clearance_rank BETWEEN 0 AND 3),
  ADD COLUMN clearance_expires_at TIMESTAMPTZ,
  ADD COLUMN clearance_granted_by UUID REFERENCES users(id),
  ADD COLUMN clearance_note TEXT,
  ADD COLUMN all_categories BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE category_acl
  ADD COLUMN expires_at TIMESTAMPTZ,
  ADD COLUMN grant_reason TEXT;

ALTER TABLE document_acl
  ADD COLUMN granted_by UUID REFERENCES users(id),
  ADD COLUMN expires_at TIMESTAMPTZ,
  ADD COLUMN grant_reason TEXT;

ALTER TABLE auth_sessions
  ADD COLUMN last_activity_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  ADD COLUMN clearance_rank_snapshot SMALLINT NOT NULL DEFAULT 0
    CHECK (clearance_rank_snapshot BETWEEN 0 AND 3);

ALTER TABLE document_versions
  ADD COLUMN enc_version SMALLINT NOT NULL DEFAULT 0,
  ADD COLUMN enc_key_id TEXT,
  ADD COLUMN enc_dek_wrapped BYTEA,
  ADD COLUMN enc_nonce BYTEA;

ALTER TABLE node_embeddings
  ADD COLUMN classification_rank SMALLINT NOT NULL DEFAULT 0
    CHECK (classification_rank BETWEEN 0 AND 3);

UPDATE node_embeddings ne
SET classification_rank = d.classification_rank
FROM document_nodes dn
JOIN documents d ON d.id = dn.document_id
WHERE dn.id = ne.document_node_id;

CREATE INDEX node_embeddings_index_rank_idx
  ON node_embeddings (embedding_index_id, classification_rank);

CREATE FUNCTION fill_node_embedding_classification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  SELECT d.classification_rank
    INTO NEW.classification_rank
  FROM document_nodes dn
  JOIN documents d ON d.id = dn.document_id
  WHERE dn.id = NEW.document_node_id;
  NEW.classification_rank := COALESCE(NEW.classification_rank, 0);
  RETURN NEW;
END;
$$;

CREATE TRIGGER fill_node_embedding_classification_on_insert
  BEFORE INSERT ON node_embeddings
  FOR EACH ROW
  EXECUTE FUNCTION fill_node_embedding_classification();

CREATE FUNCTION sync_node_embedding_classification_on_doc_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE node_embeddings ne
     SET classification_rank = NEW.classification_rank
    FROM document_nodes dn
   WHERE dn.id = ne.document_node_id
     AND dn.document_id = NEW.id
     AND ne.classification_rank IS DISTINCT FROM NEW.classification_rank;
  RETURN NULL;
END;
$$;

CREATE TRIGGER sync_node_embedding_classification_on_doc_update
  AFTER UPDATE OF classification_rank ON documents
  FOR EACH ROW
  WHEN (OLD.classification_rank IS DISTINCT FROM NEW.classification_rank)
  EXECUTE FUNCTION sync_node_embedding_classification_on_doc_update();

ALTER TABLE conflict_review_runs
  ADD COLUMN max_classification_rank SMALLINT NOT NULL DEFAULT 0
    CHECK (max_classification_rank BETWEEN 0 AND 3);

DROP TRIGGER IF EXISTS document_lookup_document_change ON documents;
CREATE TRIGGER document_lookup_document_change
  AFTER UPDATE OF deleted_at, suspended_at, title, doc_type, document_number, issuing_body,
                  classification_rank, classification_level, classification_state, explicit_acl_only
  ON documents FOR EACH ROW
  WHEN (OLD IS DISTINCT FROM NEW)
  EXECUTE FUNCTION bump_document_lookup_revision();

CREATE TRIGGER document_lookup_user_change
  AFTER UPDATE OF clearance_rank, clearance_expires_at, all_categories, disabled_at
  ON users FOR EACH ROW
  WHEN (OLD IS DISTINCT FROM NEW)
  EXECUTE FUNCTION bump_document_lookup_revision();

CREATE TRIGGER document_lookup_category_acl_change
  AFTER INSERT OR UPDATE OR DELETE
  ON category_acl FOR EACH STATEMENT
  EXECUTE FUNCTION bump_document_lookup_revision();

CREATE TRIGGER document_lookup_document_acl_change
  AFTER INSERT OR UPDATE OR DELETE
  ON document_acl FOR EACH STATEMENT
  EXECUTE FUNCTION bump_document_lookup_revision();
