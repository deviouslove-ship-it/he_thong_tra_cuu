UPDATE stage_policies
SET timeout_seconds = 30
WHERE stage = 'report' AND timeout_seconds > 30;

ALTER TABLE stage_policies DROP CONSTRAINT IF EXISTS stage_policies_timeout_seconds_check;
ALTER TABLE stage_policies ADD CONSTRAINT stage_policies_timeout_seconds_check
  CHECK (timeout_seconds IS NULL OR (timeout_seconds > 0 AND (
    (stage = 'ocr' AND timeout_seconds <= 300)
    OR (stage <> 'ocr' AND timeout_seconds <= 30)
  )));
