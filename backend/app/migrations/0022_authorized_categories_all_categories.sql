-- Include all non-deleted categories in authorized_categories when user has all_categories = TRUE.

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
  AND ca.user_id = app_current_user_id()
UNION
SELECT c.id AS category_id, u.id AS user_id
FROM categories c
JOIN users u ON u.all_categories = TRUE
WHERE c.deleted_at IS NULL
  AND u.disabled_at IS NULL
  AND app_current_user_id() IS NOT NULL
  AND u.id = app_current_user_id();
