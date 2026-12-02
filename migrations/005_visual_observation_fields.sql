-- Additive extension to the existing authorized live observation record.
-- Apply manually AFTER 002, 003 and 004. Existing OCR/image rows remain intact.
ALTER TABLE live_observations
 ADD COLUMN scene_description MEDIUMTEXT NULL,
 ADD COLUMN visual_objects JSON NULL,
 ADD COLUMN visual_sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
 ADD COLUMN visual_saved_at_utc DATETIME(6) NULL,
 ADD COLUMN visual_model VARCHAR(100) NULL,
 ADD CONSTRAINT ck_live_visual_bundle CHECK (
  (scene_description IS NULL AND visual_objects IS NULL AND visual_sha256 IS NULL AND visual_saved_at_utc IS NULL AND visual_model IS NULL)
  OR
  (scene_description IS NOT NULL AND CHAR_LENGTH(scene_description) BETWEEN 1 AND 4000
   AND visual_objects IS NOT NULL AND JSON_TYPE(visual_objects)='ARRAY' AND visual_sha256 IS NOT NULL
   AND visual_saved_at_utc IS NOT NULL)
 );
