-- Allow stage='report' timeout up to 120s (matching MAX_STAGE_TIMEOUT_SECONDS)
-- while keeping ocr up to 300s and interactive stages capped at 30s.
ALTER TABLE stage_policies DROP CONSTRAINT IF EXISTS stage_policies_timeout_seconds_check;
ALTER TABLE stage_policies ADD CONSTRAINT stage_policies_timeout_seconds_check
  CHECK (timeout_seconds IS NULL OR (timeout_seconds > 0 AND (
    (stage = 'ocr' AND timeout_seconds <= 300)
    OR (stage = 'report' AND timeout_seconds <= 120)
    OR (stage NOT IN ('ocr', 'report') AND timeout_seconds <= 30)
  )));
