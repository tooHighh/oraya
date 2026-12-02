-- Additive derived observation index; apply manually AFTER 002 and 003.
-- No existing observations, still images, video records or released migrations changed.
CREATE TABLE live_embedding_models (
 model_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 model_identifier VARCHAR(200) NOT NULL, model_revision VARCHAR(128) NOT NULL,
 vector_dimension SMALLINT UNSIGNED NOT NULL, normalization VARCHAR(8) CHARACTER SET ascii NOT NULL,
 identity_json JSON NOT NULL, created_at_utc DATETIME(6) NOT NULL,
 PRIMARY KEY(model_key), UNIQUE KEY uq_live_embedding_dimension(model_key,vector_dimension),
 CONSTRAINT ck_live_embedding_dimension CHECK(vector_dimension BETWEEN 1 AND 1024 AND normalization='l2')
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE TABLE live_observation_embeddings (
 session_identity CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 observation_identity CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 model_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 vector_dimension SMALLINT UNSIGNED NOT NULL, text_sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 chunk_count SMALLINT UNSIGNED NOT NULL, chunk_ranges JSON NOT NULL,
 vectors MEDIUMBLOB NOT NULL, indexed_at_utc DATETIME(6) NOT NULL,
 PRIMARY KEY(session_identity,observation_identity,model_key),
 KEY ix_live_embedding_model(model_key,session_identity),
 CONSTRAINT fk_live_embedding_observation FOREIGN KEY(session_identity,observation_identity)
  REFERENCES live_observations(session_identity,observation_identity) ON DELETE CASCADE,
 CONSTRAINT fk_live_embedding_model FOREIGN KEY(model_key,vector_dimension)
  REFERENCES live_embedding_models(model_key,vector_dimension),
 CONSTRAINT ck_live_embedding_chunks CHECK(chunk_count BETWEEN 1 AND 128),
 CONSTRAINT ck_live_embedding_bytes CHECK(OCTET_LENGTH(vectors)=chunk_count*vector_dimension*4 AND OCTET_LENGTH(vectors)<=524288)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
-- Queries/vectors for queries have no table/column. Deleting an observation cascades
-- its derived vectors, including old model versions; retention checks still precede reads.
