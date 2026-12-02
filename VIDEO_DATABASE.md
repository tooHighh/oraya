# Saved-video MySQL integration

Implementation and verification have been **offline only**. No connection,
migration, or live import has been performed. Existing still-image tables and
scripts are unchanged. These tools import saved JSON and reference saved images;
they do not import RapidOCR, Tesseract, ONNX Runtime, or OpenCV.

## Tables and identity

`video_sources` identifies source content by its SHA-256. One source can have
many `video_processing_runs`; each run has many `video_frame_observations`.
There is no uniqueness constraint on image content or dHash. Identical imagery
at different frame indices/times remains separate, including across runs.

Schema-1 results do not contain an explicit run ID, so the importer uses the
generated run folder basename, such as `20261104T141631_624524Z_14da05a1`.
Keep that basename when moving a run within the project. A different generated
folder name is a different identity; do not rename folders to bypass a conflict.
Genuinely new processing runs must keep their own generated identities.

The exact input file bytes are SHA-256 hashed before database access. Same run
identity and same file hash: explicit no-op, without INSERT/UPDATE statements.
Same identity and different hash: conflict, with no overwrite. Even a whitespace
edit changes the hash. Files from previous successful imports should be retained.
Moving an identical run to another project-contained location is still a no-op;
existing database paths are retained, not rewritten to the new location.

Each import uses a single InnoDB write transaction. A failure attempts rollback
of source/run/observation changes. Unique keys also protect concurrent imports.
A duplicate-key race is resolved by rolling back our writes, then reading the
winning committed run's hash; there is no automatic write retry. A disconnect
during commit/rollback can leave the client unsure of the server outcome: check
counts and retry the exact same file. Auto-increment gaps do not mean extra rows.

The first-seen filename/path stays on the source row when the same video hash
has another filename in a later run. Each run's full original source metadata,
configuration, models, environment, diagnostics, and OCR remain in
`provenance_json`. `configuration_json` and `models_json` provide direct access
to settings and model details. UTC DATETIME(6) processing/import times are separate
from DOUBLE video-relative seconds. Region order, Unicode, multiline recognized
text, and raw model scores are preserved. Scores are not correctness probabilities.

## Paths and validation

Relative `--results` paths resolve from the project root, regardless of the
current working directory. The results JSON must be inside this project, in a
folder whose name matches the generated run identity format. Custom pipeline
output locations **within the project** are supported.

Image references resolve from the results file's folder. Absolute image paths
and paths resolving outside that folder (including symlinks/junctions) are
rejected. Stored image paths are project-relative, forward-slash paths. Images
must exist and be nonempty; the importer does not decode them or rerun OCR.
It references the existing files and makes no image copies. Retain the run folder.

The source access path must remain within the current project. New pipeline runs
write project-relative source paths when the video is inside the project. Existing
files are streamed through SHA-256 verification without decoding or loading OCR.
Unmapped in-project source media may still be archived/missing (historical policy).

For historical manifests only, the importer recognizes one explicit alias:
`C:\Users\LENOVO\Desktop\Oraya` -> the current script project root (`E:\Oraya`).
The relative suffix is preserved; `..`, outside-root paths and resolving links
outside the project are rejected. Mapped sources MUST exist and match the recorded
source SHA-256. No other former root is accepted automatically. Original JSON bytes,
source path, hashes and run identity remain unchanged in provenance. The computed
project-relative access path locates the current file; it does not rewrite old DB
paths or historical manifests. An identical import remains a no-op; modified results
remain a conflict. Existing DB paths from before a move may need a separate reviewed
maintenance task; this compatibility fix does not update live records.

Only complete schema-1 runs with consistent counts, successful/empty OCR,
finished UTC processing times, and finite numeric values are accepted. Failed
or partial runs are rejected. JSON duplicate keys, duplicate frame IDs/indices,
inconsistent boxes/scores/text order, and invalid image references are rejected.
All original JSON fields are retained in provenance, including unknown fields.

Search uses parameterized `LOCATE`, so `%` and `_` are literal characters,
not wildcards. Tables use `utf8mb4_0900_ai_ci`: matching is case/accent insensitive;
stored and displayed recognized text is unchanged, including OCR mistakes.
Time filters use inclusive `>=`/`<=` with unrounded video seconds. Results sort
by processing start descending, run identity, video time, frame index, then row ID.
Limits are 1-200, default 20. Substring matching can scan candidate text; run/time
indexes reduce candidates. No full-text semantics or correction is added.

## Offline checks (safe to run now)

```powershell
$dbPython = 'E:\Oraya\.venv\Scripts\python.exe'
& $dbPython -B 'E:\Oraya\import_video_run.py' --results 'data/video_runs/20261104T141631_624524Z_14da05a1/results.json' --dry-run
& $dbPython -B -m unittest discover -s 'E:\Oraya\tests' -p test_video_database_offline.py -v
```

Run the test command with the Oraya project as the working directory so its
integration modules can be imported. Test fixtures use isolated temporary
directories and are cleaned up. Transaction tests use doubles: they are **not
proof** of MySQL syntax, constraints, locking, privilege, or collation behavior.

## Later live test — not executed yet

Use an administrator with CREATE privileges for the migration. The example uses
`root`; replace that account if your administrator account differs. Passwords
are prompted, never supplied on the command line. Import/search defaults are
`127.0.0.1:3306`, `oraya_app`, database `oraya`; override with `--host`, `--port`,
`--user`, and `--database`. No grants are changed automatically. The application
account needs SELECT and INSERT on the three new tables, plus UPDATE(id) on
`video_sources` for its existing-source upsert. Verify grants together before
the first live import; existing still-image grants may not cover new tables.

```powershell
Set-Location 'E:\Oraya'
$mysqlClient = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe'
$dbPython = 'E:\Oraya\.venv\Scripts\python.exe'
$resultsFile = 'data/video_runs/20261104T141631_624524Z_14da05a1/results.json'
$runIdentity = '20261104T141631_624524Z_14da05a1'

# 1. Apply once as an administrator. MySQL DDL commits implicitly.
& $mysqlClient --host=127.0.0.1 --port=3306 --user=root --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/001_video_runs.sql"

# 2. Check application grants (read-only).
& $mysqlClient --host=127.0.0.1 --port=3306 --user=oraya_app --password --database=oraya --execute="SHOW GRANTS"

# 3. First import: expect one source, one run, six observations.
& $dbPython -B '.\import_video_run.py' --results $resultsFile
& $mysqlClient --host=127.0.0.1 --port=3306 --user=oraya_app --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/verify_video_import.sql"

# 4. Identical retry: expect NO-OP, then the same 1 / 1 / 6 counts.
& $dbPython -B '.\import_video_run.py' --results $resultsFile
& $mysqlClient --host=127.0.0.1 --port=3306 --user=oraya_app --password --database=oraya --default-character-set=utf8mb4 --execute="SOURCE E:/Oraya/migrations/verify_video_import.sql"

# 5. Search stored recognized text, scoped to this run.
& $dbPython -B '.\search_video_frames.py' --keyword ThinkBook --run $runIdentity
& $dbPython -B '.\search_video_frames.py' --keyword Perla --run $runIdentity
& $dbPython -B '.\search_video_frames.py' --keyword Perla --run $runIdentity --from-seconds 8 --to-seconds 9
```

The verification SQL contains only SELECT statements. For this saved run, expect
ThinkBook at ~1.031s; Perla at ~6.002s and ~8.504s; and one Perla observation
at ~8.504s within the inclusive 8-9s filter. Multiple Perla regions in one image
still produce one observation row. Misspellings such as `Pernia` are retained.

Do not blindly reapply the migration if it fails partway: CREATE TABLE is not
transactional, and this migration intentionally stops on preexisting table names.
Inspect the new-table state before continuing. Live server syntax, real uniqueness
and transaction semantics, concurrent behavior, privileges, Unicode/collation,
and exact search results remain unverified until the joint live test.

## Relocation verification — 24 November 2026

The old 22/23 result was caused by a valid historical absolute source path being
checked directly against the new project root. All original 23 tests now pass
without weakening their assertions or changing their fixture. Five new relocation
tests cover access mapping, missing files, containment/traversal and SHA mismatch.
The saved six-frame run dry-run passes, with original results SHA-256:
`bbd60776098156a0b4b476e324e162f23c4f0280fec6600bc8e4a9a643df8a49`.
No saved JSON, video, image or database record was rewritten.

```powershell
& 'E:\Oraya\.venv\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\tests' -p test_video_relocation.py
& 'E:\Oraya\.venv-ocr\Scripts\python.exe' -B -m unittest discover -s 'E:\Oraya\tests' -p test_video_pipeline.py
```

The pipeline suite needs .venv-ocr for its existing RapidOCR imports; the database
and relocation suites use .venv. The database interpreter intentionally does not
contain RapidOCR. Tests use synthetic fixtures; no real video processing occurs.
