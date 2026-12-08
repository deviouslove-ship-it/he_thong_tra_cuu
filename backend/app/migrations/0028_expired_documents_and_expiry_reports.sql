-- Partial indexes for fast default exclusion of wholly expired documents/clauses
-- (repealed, replaced), open-ended terminal attestations, and user expiry reports.

CREATE INDEX IF NOT EXISTS document_effective_intervals_expired_idx
  ON document_effective_intervals (snapshot_revision_id, document_id, valid_from, valid_to)
  WHERE effective_status IN ('repealed', 'replaced');

CREATE INDEX IF NOT EXISTS node_effective_intervals_expired_idx
  ON node_effective_intervals (snapshot_revision_id, node_id, valid_from, valid_to)
  WHERE effective_status = 'repealed';

CREATE INDEX IF NOT EXISTS effectivity_snapshot_revisions_active_idx
  ON effectivity_snapshot_revisions (id)
  WHERE is_active;

-- Allow open-ended attestations (valid_for_to IS NULL) for terminating statuses
-- (repealed, replaced, suspended) so a document marked expired stays expired from
-- valid_for_from onwards until explicitly revoked.
ALTER TABLE effectivity_attestations
  ALTER COLUMN valid_for_to DROP NOT NULL;

ALTER TABLE effectivity_attestations
  DROP CONSTRAINT IF EXISTS effectivity_attestations_check;

ALTER TABLE effectivity_attestations
  ADD CONSTRAINT effectivity_attestations_valid_range_check CHECK (
    (valid_for_to IS NULL AND result IN ('repealed', 'replaced', 'suspended'))
    OR (valid_for_to IS NOT NULL AND valid_for_to >= valid_for_from)
  );

-- User-submitted proposals reporting that a document has expired in full.
-- Never changes axis A until a REVIEWER or SYS_ADMIN explicitly approves it.
CREATE TABLE IF NOT EXISTS effectivity_expiry_reports (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  proposed_result TEXT NOT NULL CHECK (proposed_result IN ('repealed', 'replaced')),
  effective_from DATE NOT NULL,
  reason TEXT NOT NULL CHECK (length(btrim(reason)) > 0),
  replacing_document_number TEXT,
  reported_by UUID NOT NULL REFERENCES users(id),
  reported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
  reviewed_by UUID REFERENCES users(id),
  reviewed_at TIMESTAMPTZ,
  review_note TEXT,
  attestation_id UUID REFERENCES effectivity_attestations(id)
);

CREATE INDEX IF NOT EXISTS effectivity_expiry_reports_pending_idx
  ON effectivity_expiry_reports (status, reported_at DESC)
  WHERE status = 'pending';

CREATE INDEX IF NOT EXISTS effectivity_expiry_reports_doc_idx
  ON effectivity_expiry_reports (document_id, reported_at DESC);
