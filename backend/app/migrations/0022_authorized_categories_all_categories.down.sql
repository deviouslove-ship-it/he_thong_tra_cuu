-- Revert 0022_authorized_categories_all_categories to 0021 authorized_categories definition.

CREATE OR REPLACE VIEW authorized_categories AS
SELECT ca.category_id, ca.user_id
FROM category_acl ca
JOIN categories c ON c.id = ca.category_id
JOIN users u ON u.id = ca.user_id
WHERE ca.can_query
  AND (ca.expires_at IS NULL OR ca.expires_at > now())
  AND c.deleted_at IS NULL
  AND u.disabled_at IS NULL
  AND app_current_user_id() IS NOT NULL
  AND ca.user_id = app_current_user_id();
