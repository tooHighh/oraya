"""Select frames from a local recorded video, run CPU OCR, and write a local report."""

import argparse
import hashlib
import json
import math
import os
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from html import escape
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import perf_counter
from urllib.parse import quote
from uuid import uuid4

import cv2

from analyze_video_change import difference_hash
from ocr_engine import OCREngine, describe_error
from select_video_frames import measure_quality, write_image

PROJECT_DIR = Path(__file__).resolve().parent


def project_path(value):
    path = Path(value)
    return (path if path.is_absolute() else PROJECT_DIR / path).resolve()


def positive_number(value):
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a positive, finite number") from error
    if not math.isfinite(number) or number <= 0 or not math.isfinite(1 / number):
        raise argparse.ArgumentTypeError("must be a positive, finite number with a finite reciprocal")
    return number


def atomic_text(path, text):
    """Replace only this run's checkpoint after its complete UTF-8 write succeeds."""
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as output:
            output.write(text)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def checkpoint(run_dir, data):
    atomic_text(run_dir / "results.json", json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


@contextmanager
def timed(data, name):
    start = perf_counter()
    try:
        yield
    finally:
        data["durations_seconds"][name] = perf_counter() - start


def positive_metadata(capture, property_id):
    number = capture.get(property_id)
    return float(number) if math.isfinite(number) and number > 0 else None


def initial_results(video, interval_seconds, sample_fps):
    packages = {}
    for name in ("rapidocr", "onnxruntime", "numpy", "Pillow", "opencv-python-headless", "omegaconf"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    return {
        "schema_version": 1, "status": "running", "phase": "starting",
        "run_started_at_utc": datetime.now(timezone.utc).isoformat(),
        "run_finished_at_utc": None,
        "source_video": {"filename": video.name, "path": video.relative_to(PROJECT_DIR).as_posix() if video.is_relative_to(PROJECT_DIR) else str(video), "sha256": None},
        "video_metadata": {},
        "timestamps": {"convention": "Approximate video-relative seconds; not wall-clock capture dates",
                       "source": "video_timestamps", "fallback_events": []},
        "environment": {"python": sys.version, "interpreter": sys.executable,
                        "packages": packages, "cv2_version": cv2.__version__},
        "parameters": {"interval_seconds": interval_seconds, "sample_fps": sample_fps,
                       "sample_interval_seconds": 1 / sample_fps,
                       "quality_measurement_width": 640,
                       "selection": "Highest Laplacian variance per nonempty interval; earlier sample wins ties",
                       "sharpness": "Variance of CV_64F Laplacian on width-640 grayscale copy, aspect ratio preserved",
                       "brightness": "Mean grayscale value of the same measurement copy, scale 0-255",
                       "dhash": "64-bit, grayscale 9x8, each pixel > its right neighbor; diagnostic only",
                       "blur_cutoff": None, "dhash_rejection": False},
        "counts": {"decoded": 0, "sampled": 0, "selected": 0, "successful_ocr": 0,
                   "empty_ocr": 0, "failed_ocr": 0, "not_processed_ocr": 0},
        "durations_seconds": {}, "ocr_engine_instances": 0, "ocr_engine": None,
        "decode_incomplete": False, "warnings": [], "errors": [], "frames": [],
    }


def select_frames(video, run_dir, data):
    """Sequential decode; retain one winning image, plus metadata for saved intervals."""
    capture = cv2.VideoCapture(str(video))
    saved = {}
    active_interval = None
    winner = None
    winning_image = None
    sampling_interval = data["parameters"]["sample_interval_seconds"]
    interval_seconds = data["parameters"]["interval_seconds"]

    def flush_winner():
        nonlocal winner, winning_image
        if winner is not None:
            write_image(run_dir / winner["image_path"], winning_image)
            saved[active_interval] = winner
            data["frames"] = [saved[key] for key in sorted(saved)]
            data["counts"]["selected"] = len(saved)
            data["counts"]["not_processed_ocr"] = len(saved)
            checkpoint(run_dir, data)
        winner = winning_image = None

    try:
        if not capture.isOpened():
            raise ValueError(f"OpenCV could not open video: {video}")
        metadata = {
            "reported_width": positive_metadata(capture, cv2.CAP_PROP_FRAME_WIDTH),
            "reported_height": positive_metadata(capture, cv2.CAP_PROP_FRAME_HEIGHT),
            "reported_fps": positive_metadata(capture, cv2.CAP_PROP_FPS),
            "reported_frame_count": positive_metadata(capture, cv2.CAP_PROP_FRAME_COUNT),
            "estimated_duration_seconds": None,
        }
        fps, count = metadata["reported_fps"], metadata["reported_frame_count"]
        if fps is not None and count is not None:
            duration = count / fps
            if math.isfinite(duration):
                metadata["estimated_duration_seconds"] = duration
        for key, value in metadata.items():
            if value is None:
                data["warnings"].append(f"{key} is unavailable or invalid.")
        data["video_metadata"] = metadata
        previous_timestamp = None
        use_fps = False
        next_sample_time = 0.0
        last_sample_index = None
        while True:
            success, frame = capture.read()
            if not success:
                break
            frame_index = data["counts"]["decoded"]
            if frame is None or frame.size == 0:
                raise ValueError(f"Decoder returned an empty image at frame {frame_index}")
            data["counts"]["decoded"] += 1
            if frame_index == 0:
                metadata["first_decoded_width"] = int(frame.shape[1])
                metadata["first_decoded_height"] = int(frame.shape[0])
            if not use_fps:
                timestamp = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
                if (not math.isfinite(timestamp) or timestamp < 0
                        or (previous_timestamp is not None and timestamp <= previous_timestamp)):
                    if fps is None:
                        raise ValueError("Video timestamps unavailable/non-increasing and FPS invalid; cannot sample in video time")
                    use_fps = True
                    data["timestamps"]["source"] = (
                        "frame_index_over_fps" if previous_timestamp is None
                        else "video_timestamps_then_frame_index_over_fps")
                    event = {"frame_index": frame_index, "reason": "unavailable or non-increasing video timestamp",
                             "previous_valid_video_seconds": previous_timestamp,
                             "fallback_video_seconds": frame_index / fps}
                    data["timestamps"]["fallback_events"].append(event)
                    print(f"Timestamp fallback at frame {frame_index}: using frame_index / FPS.", flush=True)
                    next_sample_time = (last_sample_index / fps + sampling_interval
                                        if last_sample_index is not None else 0.0)
                else:
                    previous_timestamp = timestamp
            if use_fps:
                timestamp = frame_index / fps
            if not math.isfinite(timestamp):
                raise ValueError("Cannot represent a finite video-relative timestamp")
            if timestamp + 1e-9 < next_sample_time:
                continue

            data["counts"]["sampled"] += 1
            interval = math.floor(timestamp / interval_seconds)
            if active_interval is not None and interval != active_interval:
                flush_winner()
            active_interval = interval
            sharpness, brightness = measure_quality(frame)
            # A clock fallback can revisit a previously saved interval. Only its
            # metadata is retained; update its image if a better sample arrives.
            existing = winner if winner is not None else saved.get(interval)
            if existing is None or sharpness > existing["sharpness"]:
                frame_id = f"interval_{interval:06d}"
                winner = {
                    "id": frame_id, "frame_index": frame_index,
                    "video_relative_time_seconds": timestamp,
                    "timestamp_source": "frame_index_over_fps" if use_fps else "video_timestamps",
                    "interval_start_video_seconds": interval * interval_seconds,
                    "interval_end_video_seconds": (interval + 1) * interval_seconds,
                    "image_path": f"frames/{frame_id}.png",
                    "width": int(frame.shape[1]), "height": int(frame.shape[0]),
                    "sharpness": sharpness, "brightness": brightness,
                    "dhash_hex": f"{difference_hash(frame):016x}",
                    "dhash_distance_from_previous_selected": None,
                    "ocr": {"status": "not_processed", "raw_text": None, "regions": [],
                            "model_scores": [], "inference_seconds": None, "error": None},
                }
                winning_image = frame
            last_sample_index = frame_index
            slots = math.floor((timestamp - next_sample_time) / sampling_interval) + 1
            next_sample_time += max(1, slots) * sampling_interval

        if not data["counts"]["decoded"]:
            raise ValueError("No video frames could be decoded")
        flush_winner()  # Include the final occupied interval even if it is partial.
        if count is not None and count > data["counts"]["decoded"] + 1:
            data["decode_incomplete"] = True
            data["warnings"].append(
                f"Decoding stopped after {data['counts']['decoded']} frames; metadata reports {count:g}. "
                "Possible early decode failure or inaccurate metadata; run is marked partial.")
        elif count is None:
            data["warnings"].append("End of decoding cannot be checked against a reported frame count.")
    finally:
        capture.release()
        previous_hash = None
        for record in data["frames"]:
            current_hash = int(record["dhash_hex"], 16)
            record["dhash_distance_from_previous_selected"] = (
                (current_hash ^ previous_hash).bit_count() if previous_hash is not None else None)
            previous_hash = current_hash


def run_ocr(run_dir, data):
    with timed(data, "ocr_initialization"):
        engine = OCREngine()
        data["ocr_engine_instances"] += 1
        data["ocr_engine"] = engine.details
    with timed(data, "ocr_images_wall_clock"):
        for record in data["frames"]:
            record["ocr"] = engine.read_image(run_dir / record["image_path"])
            status = record["ocr"]["status"]
            data["counts"]["not_processed_ocr"] -= 1
            if status in ("ok", "empty"):
                data["counts"]["successful_ocr"] += 1
                data["counts"]["empty_ocr"] += status == "empty"
            else:
                data["counts"]["failed_ocr"] += 1
            print(f"{record['id']} | video-relative {record['video_relative_time_seconds']:.3f}s | "
                  f"OCR {status}: {record['ocr']['raw_text']!r}", flush=True)
            checkpoint(run_dir, data)


def render_report(data):
    """All dynamic text and attributes are escaped; images use local relative URLs."""
    def e(value):
        return escape(str(value), quote=True)

    def pretty(value):
        return e(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))

    cards = []
    for frame in data["frames"]:
        ocr = frame["ocr"]
        label = {"ok": "Text detected", "empty": "Successful OCR: no text detected",
                 "error": "OCR failed", "not_processed": "OCR not processed"}.get(ocr["status"], ocr["status"])
        regions = "".join(
            f"<tr><td>{e(region['text'])}</td><td>{e(f'{region['model_score']:.4f}')}</td>"
            f"<td>{e(json.dumps(region['bounding_box']))}</td></tr>" for region in ocr["regions"])
        cards.append(f"""<article>
<h2>Video-relative ~{e(f"{frame['video_relative_time_seconds']:.3f}")} s</h2>
<a href="{e(quote(frame['image_path'], safe='/'))}"><img src="{e(quote(frame['image_path'], safe='/'))}"
 alt="{e(frame['id'])}" loading="lazy"></a>
<p>{e(frame['id'])} · frame {e(frame['frame_index'])} · {e(frame['width'])} × {e(frame['height'])}<br>
Interval [{e(frame['interval_start_video_seconds'])}, {e(frame['interval_end_video_seconds'])}) video seconds<br>
Sharpness {e(f"{frame['sharpness']:.3f}")} · brightness {e(f"{frame['brightness']:.2f}")} / 255<br>
dHash distance from previous: {e(frame['dhash_distance_from_previous_selected'])}</p>
<strong>{e(label)}</strong><pre>{e(ocr['raw_text'] if ocr['raw_text'] is not None else '[No OCR result]')}</pre>
<p>Inference seconds: {e(ocr['inference_seconds'])}</p>
{f'<pre class="error">{pretty(ocr["error"])}</pre>' if ocr['error'] else ''}
<details><summary>Regions and recognition model scores</summary><table>
<tr><th>Raw text</th><th>Model score</th><th>Box (original pixels)</th></tr>{regions}</table></details>
</article>""")
    problems = "".join(f"<li>{e(message)}</li>" for message in data["warnings"])
    problems += "".join(f"<li class='error'>{e(message)}</li>" for message in data["errors"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Oraya video report — {e(data['source_video']['filename'])}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f1f4f7;color:#172637;font:15px/1.5 system-ui,sans-serif}}
main{{max-width:1200px;margin:auto;padding:24px}}header,article,section{{background:white;border:1px solid #d7e0e8;border-radius:10px;padding:18px;margin-bottom:18px}}
h1{{font-size:26px;margin:0}}h2{{font-size:18px;margin:0 0 12px}}p{{margin:10px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px}}article{{min-width:0;margin:0}}
img{{display:block;width:100%;height:280px;object-fit:contain;background:#eaf0f4}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f6f8;padding:10px;border-radius:5px}}
table{{border-collapse:collapse;width:100%;font-size:12px;table-layout:fixed}}td,th{{border:1px solid #d7e0e8;padding:6px;text-align:left;overflow-wrap:anywhere}}
.error{{color:#9b2431}}summary{{cursor:pointer}}.muted{{color:#526477}}a{{color:#155e9b}}
</style></head><body><main><header>
<h1>Oraya · recorded-video report</h1>
<p><strong>{e(data['source_video']['filename'])}</strong> · status: <strong>{e(data['status'])}</strong> · phase: {e(data['phase'])}</p>
<p>Processing run started (UTC): {e(data['run_started_at_utc'])}<br>
All frame times below are <strong>video-relative</strong>, not wall-clock capture dates.</p>
<p>Decoded {e(data['counts']['decoded'])} · sampled {e(data['counts']['sampled'])} · selected {e(data['counts']['selected'])}<br>
OCR successful {e(data['counts']['successful_ocr'])} (empty {e(data['counts']['empty_ocr'])}) · failed {e(data['counts']['failed_ocr'])} · not processed {e(data['counts']['not_processed_ocr'])}</p>
<details><summary>Video metadata, provenance, and timings</summary>
<pre>{pretty(data['video_metadata'])}</pre><p>Source SHA-256: {e(data['source_video']['sha256'])}</p>
<pre>{pretty(data['timestamps'])}</pre><pre>{pretty(data['durations_seconds'])}</pre></details>
<p><a href="results.json">Machine-readable results.json</a></p>
{f'<ul>{problems}</ul>' if problems else ''}</header>
<section><h2>Selector and limitations</h2>
<p>Sample approximately {e(data['parameters']['sample_fps'])} times per video second. Keep the sharpest sample in each consecutive
{e(data['parameters']['interval_seconds'])}-second interval; ties keep the earlier sample. Include the final occupied interval.</p>
<p>Sharpness measures width-640 grayscale Laplacian variance. Scene texture can dominate the score; a winner can still be blurred or mid-move.
No blur cutoff or dHash rejection is applied. A low dHash distance does not guarantee identical content or text.
OCR can miss small text and return wrong words. Confidence values are model scores, not probabilities of correctness. Raw output order is preserved.</p>
<details><summary>CPU models, settings, and package versions</summary><pre>{pretty(data['ocr_engine'])}</pre><pre>{pretty(data['environment'])}</pre></details></section>
<div class="grid">{''.join(cards)}</div></main></body></html>"""


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=project_path)
    parser.add_argument("--interval-seconds", default=2.0, type=positive_number)
    parser.add_argument("--sample-fps", default=2.0, type=positive_number)
    parser.add_argument("--output-dir", default=project_path("data/video_runs"), type=project_path)
    args = parser.parse_args(argv)
    run_dir = data = None
    start = perf_counter()
    try:
        if not args.video.is_file():
            raise FileNotFoundError(f"Video not found: {args.video}")
        if args.video.stat().st_size == 0:
            raise ValueError(f"Video is empty: {args.video}")
        data = initial_results(args.video, args.interval_seconds, args.sample_fps)
        run_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ") + "_" + uuid4().hex[:8]
        run_dir = args.output_dir / run_name
        run_dir.mkdir(parents=True, exist_ok=False)
        (run_dir / "frames").mkdir()
        print(f"Run folder: {run_dir}", flush=True)
        checkpoint(run_dir, data)
        data["phase"] = "source_hash"
        with timed(data, "source_hash"):
            digest = hashlib.sha256()
            with args.video.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
            data["source_video"]["sha256"] = digest.hexdigest()
        data["phase"] = "selection"
        with timed(data, "selection"):
            select_frames(args.video, run_dir, data)
        checkpoint(run_dir, data)
        print(f"Decoded {data['counts']['decoded']}; sampled {data['counts']['sampled']}; selected {data['counts']['selected']}.", flush=True)
        data["phase"] = "ocr"
        run_ocr(run_dir, data)
        data["status"] = "partial" if data["counts"]["failed_ocr"] or data["decode_incomplete"] else "complete"
        data["phase"] = "finished"
        data["run_finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        with timed(data, "report"):
            atomic_text(run_dir / "report.html", render_report(data))
        data["durations_seconds"]["total_through_report"] = perf_counter() - start
        # Finalize JSON only after a full report write. Atomic replacement keeps
        # the previous 'running' checkpoint valid if finalization fails.
        atomic_text(run_dir / "report.html", render_report(data))
        checkpoint(run_dir, data)
        print(f"Status: {data['status']}; OCR successful {data['counts']['successful_ocr']}; failed {data['counts']['failed_ocr']}.")
        print(f"Timings (seconds): {data['durations_seconds']}")
        print(f"Results: {run_dir / 'results.json'}\nReport: {run_dir / 'report.html'}")
        return 0 if data["status"] == "complete" else 1
    except (Exception, KeyboardInterrupt) as error:
        message = describe_error(error)
        print(f"Error: {message}", flush=True)
        if data is not None and run_dir is not None and run_dir.is_dir():
            data["status"] = "partial" if data["counts"]["selected"] else "failed"
            data["errors"].append(message)
            data["run_finished_at_utc"] = datetime.now(timezone.utc).isoformat()
            data["durations_seconds"]["total_until_failure"] = perf_counter() - start
            for record in data["frames"]:
                if record["ocr"]["status"] == "not_processed":
                    record["ocr"]["error"] = {"type": "RunIncomplete", "message": message}
            # Each file is replaced atomically; an output-device failure can
            # leave an older running checkpoint, never truncated complete JSON.
            for path, text in (
                (run_dir / "results.json", json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"),
                (run_dir / "report.html", render_report(data)),
            ):
                try:
                    atomic_text(path, text)
                except OSError as write_error:
                    print(f"Could not save failure state to {path}: {write_error}", flush=True)
            print(f"Incomplete run folder: {run_dir}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
