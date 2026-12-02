-- Read-only verification queries for the later live test.
-- Run before and after the second import; the three counts should not change.
-- These are scoped to this source/run, so other legitimate imports do not skew them.

SELECT COUNT(*) AS source_rows_expected_1
FROM video_sources
WHERE source_sha256 = '414384e9a9fc0f40afd882c890e91a77cd406d5a447e4f55ae459292b1d87831';

SELECT COUNT(*) AS run_rows_expected_1
FROM video_processing_runs
WHERE run_identity = '20261104T141631_624524Z_14da05a1';

SELECT r.run_identity, r.results_sha256, COUNT(o.id) AS observations_expected_6
FROM video_processing_runs AS r
LEFT JOIN video_frame_observations AS o ON o.processing_run_id = r.id
WHERE r.run_identity = '20261104T141631_624524Z_14da05a1'
GROUP BY r.id, r.run_identity, r.results_sha256;

SELECT o.frame_index, o.video_relative_seconds, o.raw_ocr_text AS recognized_text,
       o.image_project_path
FROM video_frame_observations AS o
JOIN video_processing_runs AS r ON r.id = o.processing_run_id
WHERE r.run_identity = '20261104T141631_624524Z_14da05a1'
ORDER BY o.video_relative_seconds, o.frame_index, o.id;

-- Exactly one observation in the supplied run currently contains Perla in 8-9s.
SELECT o.frame_index, o.video_relative_seconds, o.raw_ocr_text AS recognized_text
FROM video_frame_observations AS o
JOIN video_processing_runs AS r ON r.id = o.processing_run_id
WHERE r.run_identity = '20261104T141631_624524Z_14da05a1'
  AND LOCATE('Perla', o.raw_ocr_text) > 0
  AND o.video_relative_seconds >= 8
  AND o.video_relative_seconds <= 9
ORDER BY o.video_relative_seconds, o.frame_index, o.id;
