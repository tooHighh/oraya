-- Additive MySQL 8.0.44 migration. No existing image/video tables touched.
-- Apply once manually. DDL commits implicitly; inspect partial failures.
CREATE TABLE live_sessions (
 session_identity CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 owner_digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 created_at_utc DATETIME(6) NOT NULL, cleared_at_utc DATETIME(6) NULL,
 PRIMARY KEY(session_identity), UNIQUE KEY uq_live_owner(owner_digest)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE TABLE live_observations (
 id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
 session_identity CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 observation_identity CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 browser_capture_at_utc DATETIME(6) NOT NULL COMMENT 'Browser-reported untrusted clock',
 server_received_at_utc DATETIME(6) NOT NULL COMMENT 'Trusted server receipt clock',
 saved_at_utc DATETIME(6) NOT NULL,
 image_reference VARCHAR(255) NOT NULL,
 image_sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 payload_sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 image_bytes INT UNSIGNED NOT NULL, mime_type VARCHAR(16) CHARACTER SET ascii NOT NULL,
 width INT UNSIGNED NOT NULL, height INT UNSIGNED NOT NULL,
 ocr_status VARCHAR(8) CHARACTER SET ascii NOT NULL, raw_ocr_text MEDIUMTEXT NOT NULL,
 inference_seconds DOUBLE NOT NULL, engine_json JSON NOT NULL,
 PRIMARY KEY(id), UNIQUE KEY uq_live_observation(session_identity,observation_identity),
 KEY ix_live_received(session_identity,server_received_at_utc,observation_identity),
 KEY ix_live_capture(session_identity,browser_capture_at_utc),
 CONSTRAINT fk_live_session FOREIGN KEY(session_identity) REFERENCES live_sessions(session_identity),
 CONSTRAINT ck_live_dimensions CHECK(width BETWEEN 1 AND 4096 AND height BETWEEN 1 AND 4096 AND width*height<=4000000),
 CONSTRAINT ck_live_size CHECK(image_bytes BETWEEN 1 AND 2097152),
 CONSTRAINT ck_live_status CHECK(ocr_status IN ('ok','empty') AND (ocr_status<>'empty' OR raw_ocr_text='')),
 CONSTRAINT ck_live_inference CHECK(inference_seconds>=0)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
