-- Rollback 0026_search_tsvector_and_df_cache.sql

DROP FUNCTION IF EXISTS app_refresh_corpus_stats();
DROP TABLE IF EXISTS corpus_term_df;
DROP TABLE IF EXISTS corpus_stats;
DROP INDEX IF EXISTS document_nodes_tsv_folded_gin;
DROP INDEX IF EXISTS document_nodes_tsv_indexed_gin;
ALTER TABLE document_nodes
  DROP COLUMN IF EXISTS tsv_folded,
  DROP COLUMN IF EXISTS tsv_indexed;
