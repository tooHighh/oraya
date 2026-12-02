-- Manual, READ-ONLY verification after setting the current displayed session UUID.
-- Replace the placeholder locally; never use a browser-supplied ID as API authorization.
SET @live_session = 'PASTE_CURRENT_MEMORY_SESSION_UUID';
SELECT session_identity,created_at_utc,cleared_at_utc,expires_at_utc FROM live_sessions WHERE session_identity=@live_session;
SELECT COUNT(*) AS observations,COALESCE(SUM(image_bytes),0) AS image_bytes,
 COALESCE(SUM(ocr_status='empty'),0) AS empty_observations
 FROM live_observations WHERE session_identity=@live_session;
SELECT observation_identity,browser_capture_at_utc,server_received_at_utc,ocr_status,
 width,height,image_bytes,image_reference,CHAR_LENGTH(raw_ocr_text) AS text_characters,
 JSON_EXTRACT(engine_json,'$.versions') AS engine_versions
 FROM live_observations WHERE session_identity=@live_session
 ORDER BY server_received_at_utc,observation_identity;
SELECT COUNT(*) AS literal_room_matches FROM live_observations
 WHERE session_identity=@live_session AND LOCATE('ROOM',raw_ocr_text)>0;
-- Receipt-time equality is inclusive on both boundaries.
SET @edge = (SELECT MAX(server_received_at_utc) FROM live_observations WHERE session_identity=@live_session);
SELECT COUNT(*) AS inclusive_edge_matches FROM live_observations
 WHERE session_identity=@live_session AND server_received_at_utc>=@edge AND server_received_at_utc<=@edge;
-- Optional existing-table count snapshots for before/after comparison; no changes.
SELECT COUNT(*) AS still_frames FROM frames;
SELECT COUNT(*) AS video_observations FROM video_frame_observations;

-- Read-only retention backlog; no credential digests or recognized text printed.
SELECT COUNT(*) AS expired_sessions FROM live_sessions WHERE expires_at_utc<=UTC_TIMESTAMP(6);
SELECT session_identity,created_at_utc,expires_at_utc FROM live_sessions
 WHERE session_identity=@live_session;
