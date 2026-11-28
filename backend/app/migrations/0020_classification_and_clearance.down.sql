-- Revert 0020_classification_and_clearance.

DROP TRIGGER IF EXISTS document_lookup_document_acl_change ON document_acl;
DROP TRIGGER IF EXISTS document_lookup_category_acl_change ON category_acl;
DROP TRIGGER IF EXISTS document_lookup_user_change ON users;
DROP TRIGGER IF EXISTS document_lookup_document_change ON documents;
CREATE TRIGGER document_lookup_document_change
  AFTER UPDATE OF deleted_at, suspended_at, title, doc_type, document_number, issuing_body
  ON documents FOR EACH ROW
  WHEN (OLD IS DISTINCT FROM NEW)
  EXECUTE FUNCTION bump_document_lookup_revision();

ALTER TABLE conflict_review_runs
  DROP COLUMN IF EXISTS max_classification_rank;

DROP TRIGGER IF EXISTS sync_node_embedding_classification_on_doc_update ON documents;
DROP FUNCTION IF EXISTS sync_node_embedding_classification_on_doc_update();
DROP TRIGGER IF EXISTS fill_node_embedding_classification_on_insert ON node_embeddings;
DROP FUNCTION IF EXISTS fill_node_embedding_classification();
DROP INDEX IF EXISTS node_embeddings_index_rank_idx;
ALTER TABLE node_embeddings DROP COLUMN IF EXISTS classification_rank;

ALTER TABLE document_versions
  DROP COLUMN IF EXISTS enc_nonce,
  DROP COLUMN IF EXISTS enc_dek_wrapped,
  DROP COLUMN IF EXISTS enc_key_id,
  DROP COLUMN IF EXISTS enc_version;

ALTER TABLE auth_sessions
  DROP COLUMN IF EXISTS clearance_rank_snapshot,
  DROP COLUMN IF EXISTS last_activity_at;

ALTER TABLE document_acl
  DROP COLUMN IF EXISTS grant_reason,
  DROP COLUMN IF EXISTS expires_at,
  DROP COLUMN IF EXISTS granted_by;

ALTER TABLE category_acl
  DROP COLUMN IF EXISTS grant_reason,
  DROP COLUMN IF EXISTS expires_at;

ALTER TABLE users
  DROP COLUMN IF EXISTS all_categories,
  DROP COLUMN IF EXISTS clearance_note,
  DROP COLUMN IF EXISTS clearance_granted_by,
  DROP COLUMN IF EXISTS clearance_expires_at,
  DROP COLUMN IF EXISTS clearance_rank;

DROP INDEX IF EXISTS documents_classification_active_idx;
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_classification_match;
ALTER TABLE documents
  DROP COLUMN IF EXISTS explicit_acl_only,
  DROP COLUMN IF EXISTS classification_note,
  DROP COLUMN IF EXISTS declassified_at,
  DROP COLUMN IF EXISTS declassified_by,
  DROP COLUMN IF EXISTS classified_at,
  DROP COLUMN IF EXISTS classified_by,
  DROP COLUMN IF EXISTS protect_until,
  DROP COLUMN IF EXISTS secret_registry_no,
  DROP COLUMN IF EXISTS classification_state,
  DROP COLUMN IF EXISTS classification_rank,
  ALTER COLUMN classification_level SET DEFAULT 'internal';

UPDATE documents SET classification_level = 'internal' WHERE classification_level = 'THUONG';
