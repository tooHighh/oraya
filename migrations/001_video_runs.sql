-- Additive MySQL 8.0 migration. Run against the existing oraya database.
-- Does not read, alter, or reference the still-image frames table.
-- MySQL DDL commits implicitly; apply with an account allowed to CREATE tables.
-- Intentionally no IF NOT EXISTS: an unexpected existing table must be reviewed.

CREATE TABLE video_sources (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    source_filename VARCHAR(255) NOT NULL,
    source_project_path VARCHAR(1024) NOT NULL,
    first_imported_at_utc DATETIME(6) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_video_source_sha256 (source_sha256)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE TABLE video_processing_runs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_video_id BIGINT UNSIGNED NOT NULL,
    run_identity VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    results_sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    results_project_path VARCHAR(1024) NOT NULL,
    schema_version INT UNSIGNED NOT NULL,
    run_status VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    processing_started_at_utc DATETIME(6) NOT NULL,
    processing_finished_at_utc DATETIME(6) NOT NULL,
    imported_at_utc DATETIME(6) NOT NULL,
    configuration_json JSON NOT NULL,
    models_json JSON NOT NULL,
    provenance_json JSON NOT NULL COMMENT 'Full saved results document, including original OCR output',
    PRIMARY KEY (id),
    UNIQUE KEY uq_video_processing_run_identity (run_identity),
    KEY ix_video_run_source_time (source_video_id, processing_started_at_utc, id),
    CONSTRAINT fk_video_run_source FOREIGN KEY (source_video_id) REFERENCES video_sources(id),
    CONSTRAINT ck_video_run_complete CHECK (run_status = 'complete'),
    CONSTRAINT ck_video_run_utc_order CHECK (processing_finished_at_utc >= processing_started_at_utc)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE TABLE video_frame_observations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    processing_run_id BIGINT UNSIGNED NOT NULL,
    frame_identity VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    frame_index BIGINT UNSIGNED NOT NULL,
    video_relative_seconds DOUBLE NOT NULL,
    interval_start_seconds DOUBLE NOT NULL,
    interval_end_seconds DOUBLE NOT NULL,
    timestamp_source VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    image_project_path VARCHAR(1024) NOT NULL,
    width INT UNSIGNED NOT NULL,
    height INT UNSIGNED NOT NULL,
    sharpness DOUBLE NOT NULL,
    brightness DOUBLE NOT NULL,
    dhash_hex CHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    dhash_distance_from_previous TINYINT UNSIGNED NULL,
    ocr_status VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    raw_ocr_text LONGTEXT NULL COMMENT 'Recognized text, including mistakes and line breaks',
    regions_json JSON NOT NULL,
    model_scores_json JSON NOT NULL COMMENT 'Model scores; not correctness probabilities',
    inference_seconds DOUBLE NULL,
    ocr_error_json JSON NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_video_observation_identity (processing_run_id, frame_identity),
    UNIQUE KEY uq_video_observation_frame (processing_run_id, frame_index),
    KEY ix_video_observation_run_time (processing_run_id, video_relative_seconds, frame_index),
    KEY ix_video_observation_time (video_relative_seconds, processing_run_id, frame_index),
    CONSTRAINT fk_video_observation_run FOREIGN KEY (processing_run_id) REFERENCES video_processing_runs(id),
    CONSTRAINT ck_video_observation_time CHECK (
        interval_start_seconds >= 0 AND interval_end_seconds > interval_start_seconds
        AND video_relative_seconds >= interval_start_seconds AND video_relative_seconds < interval_end_seconds),
    CONSTRAINT ck_video_observation_size CHECK (width > 0 AND height > 0),
    CONSTRAINT ck_video_observation_quality CHECK (sharpness >= 0 AND brightness BETWEEN 0 AND 255),
    CONSTRAINT ck_video_observation_distance CHECK (dhash_distance_from_previous BETWEEN 0 AND 64),
    CONSTRAINT ck_video_observation_ocr_status CHECK (ocr_status IN ('ok', 'empty', 'error', 'not_processed')),
    CONSTRAINT ck_video_observation_inference CHECK (inference_seconds >= 0)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
