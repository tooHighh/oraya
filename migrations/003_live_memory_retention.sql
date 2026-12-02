-- Additive upgrade AFTER 002. Apply once manually; MySQL DDL implicitly commits.
-- No image/video tables or original provenance changed. No cleanup is run by this migration.
ALTER TABLE live_sessions ADD COLUMN expires_at_utc DATETIME(6) NULL;
-- Legacy sessions never had a persistent recovery credential. Bound them from original creation.
UPDATE live_sessions SET expires_at_utc=DATE_ADD(created_at_utc,INTERVAL 24 HOUR) WHERE expires_at_utc IS NULL;
ALTER TABLE live_sessions MODIFY COLUMN expires_at_utc DATETIME(6) NOT NULL,
 ADD KEY ix_live_expiry(expires_at_utc,session_identity);
-- owner_digest remains a unique SHA-256 digest. New sessions derive it from a random
-- 256-bit HttpOnly cookie, never a browser session ID or the shared room token.
