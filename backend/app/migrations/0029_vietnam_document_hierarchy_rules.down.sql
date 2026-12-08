-- Rollback 0029_vietnam_document_hierarchy_rules.sql

DELETE FROM legal_authority_rules
WHERE rule_code IN (
  'constitution_national_assembly',
  'decree_law_president',
  'joint_resolution_central',
  'order_president',
  'resolution_supreme_court_council',
  'circular_judicial_audit',
  'decision_state_audit',
  'telegram_prime_minister',
  'telegram_fallback_ambiguous',
  'conclusion_fallback_ambiguous',
  'regulation_fallback_ambiguous',
  'statute_fallback_ambiguous',
  'charter_fallback_ambiguous'
);
