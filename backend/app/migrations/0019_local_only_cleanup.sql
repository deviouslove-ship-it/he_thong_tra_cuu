-- Local-AI-only cleanup (method B): remove API/public data, drop API/cost/secret columns,
-- and lock mode and privacy_zone constraints to local-only operation.

-- 1. Remove any API routes, API stage policies, and escalation links before deleting public profiles.
UPDATE stage_routes SET escalation_profile_id = NULL WHERE escalation_profile_id IS NOT NULL;
DELETE FROM stage_routes WHERE mode = 'API';
DELETE FROM stage_policies WHERE mode = 'API';
DELETE FROM stage_routes
WHERE profile_id IN (SELECT id FROM model_profiles WHERE privacy_zone = 'public');
DELETE FROM model_profiles WHERE privacy_zone = 'public';

-- 2. Drop remote/API, secret store, escalation, and pricing/cost columns.
ALTER TABLE categories DROP COLUMN IF EXISTS remote_processing_allowed;
ALTER TABLE users DROP COLUMN IF EXISTS remote_ai_allowed;
ALTER TABLE stage_routes DROP COLUMN IF EXISTS escalation_profile_id;
ALTER TABLE model_profiles
  DROP COLUMN IF EXISTS secret_ref,
  DROP COLUMN IF EXISTS input_price_per_mtok,
  DROP COLUMN IF EXISTS output_price_per_mtok,
  DROP COLUMN IF EXISTS daily_cost_limit,
  DROP COLUMN IF EXISTS monthly_cost_limit;
ALTER TABLE ai_usage_events
  DROP COLUMN IF EXISTS escalated,
  DROP COLUMN IF EXISTS estimated_cost;

-- 3. Enforce LOCAL mode and non-public privacy zones at the schema level.
DO $$
DECLARE item RECORD;
BEGIN
  FOR item IN SELECT conname FROM pg_constraint
              WHERE conrelid = 'stage_routes'::regclass AND contype = 'c'
                AND pg_get_constraintdef(oid) LIKE '%mode%'
  LOOP
    EXECUTE format('ALTER TABLE stage_routes DROP CONSTRAINT %I', item.conname);
  END LOOP;
  FOR item IN SELECT conname FROM pg_constraint
              WHERE conrelid = 'stage_policies'::regclass AND contype = 'c'
                AND pg_get_constraintdef(oid) LIKE '%mode%'
  LOOP
    EXECUTE format('ALTER TABLE stage_policies DROP CONSTRAINT %I', item.conname);
  END LOOP;
  FOR item IN SELECT conname FROM pg_constraint
              WHERE conrelid = 'model_profiles'::regclass AND contype = 'c'
                AND pg_get_constraintdef(oid) LIKE '%privacy_zone%'
  LOOP
    EXECUTE format('ALTER TABLE model_profiles DROP CONSTRAINT %I', item.conname);
  END LOOP;
END $$;

ALTER TABLE stage_routes ADD CONSTRAINT stage_routes_mode_check CHECK (mode = 'LOCAL');
ALTER TABLE stage_policies ADD CONSTRAINT stage_policies_mode_check CHECK (mode = 'LOCAL');
ALTER TABLE model_profiles ADD CONSTRAINT model_profiles_privacy_zone_check
  CHECK (privacy_zone IN ('internal', 'restricted'));
