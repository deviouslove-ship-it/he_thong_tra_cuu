-- Admin safeguards (L04, L35).
--
-- 1) A soft-deleted category must release its code so the code can be reused, while
--    active categories stay unique.  The inline UNIQUE from 0001_core.sql is named
--    categories_code_key; DROP IF EXISTS keeps this migration re-runnable on a
--    database that was edited by hand.
-- 2) "Khóa" (temporary administrator lock) and "Vô hiệu hóa" (permanent disable) both
--    used disabled_at, so login could not tell them apart.  lock_kind records which
--    action produced the state; existing rows default to 'disabled'.

ALTER TABLE categories DROP CONSTRAINT IF EXISTS categories_code_key;
CREATE UNIQUE INDEX IF NOT EXISTS categories_code_active_uidx
  ON categories (code) WHERE deleted_at IS NULL;

ALTER TABLE users ADD COLUMN IF NOT EXISTS lock_kind TEXT;
UPDATE users SET lock_kind = 'disabled' WHERE lock_kind IS NULL;
ALTER TABLE users ALTER COLUMN lock_kind SET DEFAULT 'disabled';
ALTER TABLE users ALTER COLUMN lock_kind SET NOT NULL;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'users_lock_kind_check'
  ) THEN
    ALTER TABLE users ADD CONSTRAINT users_lock_kind_check
      CHECK (lock_kind IN ('admin_locked', 'disabled'));
  END IF;
END $$;
