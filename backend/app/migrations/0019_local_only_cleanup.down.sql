-- Reverse local-only schema tightening. Deleted API/public rows are not recreated.
ALTER TABLE model_profiles DROP CONSTRAINT IF EXISTS model_profiles_privacy_zone_check;
ALTER TABLE stage_policies DROP CONSTRAINT IF EXISTS stage_policies_mode_check;
ALTER TABLE stage_routes DROP CONSTRAINT IF EXISTS stage_routes_mode_check;

ALTER TABLE stage_routes ADD CONSTRAINT stage_routes_mode_check CHECK (mode IN ('API', 'LOCAL'));
ALTER TABLE stage_policies ADD CONSTRAINT stage_policies_mode_check CHECK (mode IN ('API', 'LOCAL'));

ALTER TABLE ai_usage_events
  ADD COLUMN IF NOT EXISTS escalated BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS estimated_cost NUMERIC;

ALTER TABLE model_profiles
  ADD COLUMN IF NOT EXISTS secret_ref TEXT,
  ADD COLUMN IF NOT EXISTS input_price_per_mtok NUMERIC CHECK (input_price_per_mtok IS NULL OR input_price_per_mtok >= 0),
  ADD COLUMN IF NOT EXISTS output_price_per_mtok NUMERIC CHECK (output_price_per_mtok IS NULL OR output_price_per_mtok >= 0),
  ADD COLUMN IF NOT EXISTS daily_cost_limit NUMERIC CHECK (daily_cost_limit IS NULL OR daily_cost_limit >= 0),
  ADD COLUMN IF NOT EXISTS monthly_cost_limit NUMERIC CHECK (monthly_cost_limit IS NULL OR monthly_cost_limit >= 0);

ALTER TABLE stage_routes ADD COLUMN IF NOT EXISTS escalation_profile_id UUID REFERENCES model_profiles(id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS remote_ai_allowed BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE categories ADD COLUMN IF NOT EXISTS remote_processing_allowed BOOLEAN NOT NULL DEFAULT FALSE;
