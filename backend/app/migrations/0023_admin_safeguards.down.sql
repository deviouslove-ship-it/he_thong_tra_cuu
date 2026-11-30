-- Rollback for 0023_admin_safeguards.sql.
-- Re-adding the global UNIQUE on categories(code) is impossible once a code has been
-- reused after a soft delete, so that step is skipped with a notice instead of
-- breaking the rollback; the partial index is dropped either way.

DROP INDEX IF EXISTS categories_code_active_uidx;

DO $$
DECLARE
  duplicate_codes INTEGER;
BEGIN
  SELECT count(*) - count(DISTINCT code) INTO duplicate_codes FROM categories;
  IF duplicate_codes = 0 THEN
    ALTER TABLE categories ADD CONSTRAINT categories_code_key UNIQUE (code);
  ELSE
    RAISE NOTICE 'Skipping categories_code_key: % duplicated code(s) exist',
      duplicate_codes;
  END IF;
END $$;

ALTER TABLE users DROP COLUMN IF EXISTS lock_kind;
