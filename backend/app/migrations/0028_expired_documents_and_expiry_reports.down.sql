DROP TABLE IF EXISTS effectivity_expiry_reports;

ALTER TABLE effectivity_attestations
  DROP CONSTRAINT IF EXISTS effectivity_attestations_valid_range_check;

UPDATE effectivity_attestations
SET valid_for_to = GREATEST(valid_for_from, CURRENT_DATE)
WHERE valid_for_to IS NULL;

ALTER TABLE effectivity_attestations
  ALTER COLUMN valid_for_to SET NOT NULL;

ALTER TABLE effectivity_attestations
  ADD CONSTRAINT effectivity_attestations_check CHECK (valid_for_to >= valid_for_from);

DROP INDEX IF EXISTS effectivity_snapshot_revisions_active_idx;
DROP INDEX IF EXISTS node_effective_intervals_expired_idx;
DROP INDEX IF EXISTS document_effective_intervals_expired_idx;
