#!/usr/bin/env python3
"""Run with python3 server.py. No third-party dependencies or network services."""
import argparse
import csv
import json
import math
import mimetypes
import re
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from drillx import exports
from drillx.config import PROCESS_DEFAULTS
from drillx.corrections import apply, finite, preview, rehearse, run  # noqa: F401  (finite kept for existing importers)
from drillx.errors import DataError
from drillx.exports import audit, changes_csv, issues_csv, spectrum_csv, table_csv, xyz_bytes
from drillx.fault_injection import ERROR_TYPES, run_trial  # noqa: F401
from drillx.ingest import parse_measurements, set_gr_factor
from drillx.replay import build_timeline
from drillx.readers import CURVES, attach_spectra, parse_csv, parse_tfd  # noqa: F401

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / ".drillx" / "datasets"
TEST_RUNS_DIR = ROOT / ".drillx" / "test-runs"  # testing mode output, kept apart from field datasets
STATIC_DIR = ROOT / "static"
# Public URL -> file below static/. The short legacy URLs remain available.
STATIC_FILES = {"/": "index.html", "/index.html": "index.html",
                "/js/app.js": "js/app.js", "/css/styles.css": "css/styles.css",
                "/js/preview.js": "js/preview.js", "/js/waterfall.js": "js/waterfall.js",
                "/css/workspace.css": "css/workspace.css",
                "/js/log-view.js": "js/log-view.js", "/js/notice.js": "js/notice.js",
                "/css/review.css": "css/review.css",
                "/js/correct.js": "js/correct.js", "/css/correct.css": "css/correct.css",
                "/js/trial.js": "js/trial.js", "/css/trial.css": "css/trial.css",
                "/images/ridge.webp": "images/ridge.webp",
                "/fonts/geist-latin.woff2": "fonts/geist-latin.woff2",
                "/images/favicon.svg": "images/favicon.svg",
                "/app.js": "js/app.js", "/styles.css": "css/styles.css", "/favicon.svg": "images/favicon.svg"}
MAX_UPLOAD = 50 * 1024 * 1024
LOCK = threading.RLock()


def dataset_path(dataset_id):
    if not re.fullmatch(r"[a-f0-9]{32}", dataset_id):
        raise DataError("Invalid dataset ID.")
    return DATA_DIR / dataset_id


def save(dataset):
    folder = dataset_path(dataset["id"])
    folder.mkdir(parents=True, exist_ok=True)
    pending = folder / "dataset.tmp"
    pending.write_text(json.dumps(dataset, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    pending.replace(folder / "dataset.json")


def load(dataset_id):
    path = dataset_path(dataset_id) / "dataset.json"
    if not path.is_file():
        raise DataError("This dataset was not found. Upload the file again or open the sample.")
    return upgrade(json.loads(path.read_text(encoding="utf-8")))


def restore_origin(dataset):
    """Provenance for datasets saved before it was read from the file.

    An earlier draft labelled every upload "field". The declaration is read
    again from the stored original file; nothing on disk is rewritten.
    """
    meta = dataset["metadata"]
    if meta.get("data_origin_source"):
        return dataset
    if meta.get("format") == "TFD":
        meta.update(data_origin="field", data_origin_source="TFD acquisition file")
        return dataset
    original = dataset_path(dataset["id"]) / "original.csv" if dataset.get("id") else None
    if original is None or not original.is_file():
        meta.update(data_origin="unknown", data_origin_source="not recorded when this dataset was saved")
        return dataset
    try:
        parsed = parse_csv(original.read_bytes(), meta.get("filename", "original.csv"))
    except DataError:
        meta.update(data_origin="unknown", data_origin_source="original file could not be re-read")
        return dataset
    meta.update(data_origin=parsed["metadata"]["data_origin"], data_origin_source=parsed["metadata"]["data_origin_source"])
    by_sample = {r["sample"]: r.get("data_origin") for r in parsed["raw"]}
    for row in dataset["raw"]:
        if by_sample.get(row["sample"]):
            row["data_origin"] = by_sample[row["sample"]]
    return dataset


def upgrade(dataset):
    """Bring a dataset saved by an earlier version up to date, in memory only.

    The saved file is not rewritten until the user applies a change. The
    processed view is recomputed from the stored source rows and settings.
    """
    if not dataset["metadata"].get("data_origin_source"):
        restore_origin(dataset)
        if "issues" in dataset and "approvals" in dataset:
            return reapply(dataset)  # carry row origins into the processed view
    if "issues" in dataset and "approvals" in dataset:
        return dataset
    # Old datasets may have despike=true, which used to replace values without
    # review. It now only enables the preview, so nothing changes silently.
    options = {k: v for k, v in (dataset.get("options") or {}).items() if k in PROCESS_DEFAULTS}
    rows, options, edits, extra = run(dataset, options, dataset.get("edits"), [])
    dataset.setdefault("history", [])
    dataset.update(processed=rows, options=options, edits=edits, approvals=[], issues=extra["issues"],
                   checks=extra["checks"], changes=extra["changes"])
    return dataset


def reapply(dataset):
    """Recompute with the stored settings (for example after attaching spectra)."""
    try:
        rows, options, edits, extra = run(dataset, dataset.get("options"), dataset.get("edits"),
                                          dataset.get("approvals"))
    except DataError:  # an approval no longer matches: keep edits, drop stale approvals
        rows, options, edits, extra = run(dataset, dataset.get("options"), dataset.get("edits"), [])
    dataset.update(processed=rows, options=options, edits=edits, approvals=extra["approvals"],
                   issues=extra["issues"], checks=extra["checks"], changes=extra["changes"])
    return dataset


def create(data, filename, gr_factor=None):
    dataset = parse_measurements(data, filename)
    set_gr_factor(dataset, gr_factor)
    suffix = Path(filename).suffix.lower()
    dataset["id"] = uuid.uuid4().hex
    dataset["history"] = []
    # Provenance comes from the file (TFD = field; CSV = its data_origin column,
    # otherwise "unknown"). It is never assumed here.
    dataset["metadata"].setdefault("data_origin", "unknown")
    apply(dataset)
    folder = dataset_path(dataset["id"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ("original" + suffix)).write_bytes(data)
    save(dataset)
    return dataset


def test_mode(request):
    """Run a seeded corruption trial on a copy of a dataset or the synthetic example.

    Runs are stored under .drillx/test-runs, never with field datasets. The
    answer key is returned for scoring display only, after detection has run.
    """
    source = request.get("source", "synthetic")
    if source == "synthetic":
        files = [(p.name, p.read_bytes()) for p in sorted((ROOT / "source" / "examples").glob("SYNTHETIC02_UP_*.csv"))]
        factor = json.loads((ROOT / "source" / "examples" / "SYNTHETIC02_UP_manifest.json").read_text())["demo_gr_factor"]
    else:
        dataset = load(str(source))
        if dataset["metadata"].get("format") != "CSV":
            raise DataError("Testing mode corrupts CSV text. For a TFD, export the CSVs and upload them first.")
        folder = dataset_path(dataset["id"])
        originals = sorted(folder.glob("original.*")) + sorted(folder.glob("attachment_*.csv"))
        files = [(p.name if p.suffix == ".csv" else p.name + ".csv", p.read_bytes()) for p in originals]
        factor = (dataset["metadata"].get("calibration") or {}).get("GR_factor")
    seed = request.get("seed", 0)
    # JSON numbers only: a fraction, boolean or text is rejected rather than silently truncated.
    if (isinstance(seed, bool) or not isinstance(seed, (int, float))
            or (isinstance(seed, float) and not math.isfinite(seed)) or seed != int(seed)):
        raise DataError("Random seed must be a whole number.", field="seed")
    seed = int(seed)
    result = run_trial(files, request.get("types"), request.get("rate", 0.02), seed, gr_factor=factor)
    run_id = uuid.uuid4().hex
    folder = TEST_RUNS_DIR / run_id
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in result.pop("files"):
        (folder / ("corrupted_" + Path(name).name)).write_bytes(data)
    record = {"id": run_id, "source": source, "label": "Synthetic test run — not field data", **result}
    (folder / "report.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def bundle(dataset):
    """ZIP of results plus the stored original input files."""
    return exports.bundle(dataset, dataset_path(dataset["id"]))


class Handler(BaseHTTPRequestHandler):
    server_version = "DrillX/0.1"

    def send(self, body, status=200, content_type="application/json; charset=utf-8", filename=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def body(self, limit=MAX_UPLOAD):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise DataError("Invalid upload size.") from error
        if not 0 < size <= limit:
            raise DataError(f"Choose a non-empty file smaller than {limit // 1024 // 1024} MB.")
        data = self.rfile.read(size)
        if len(data) != size:
            raise DataError("The upload was incomplete. Please try again.")
        return data

    def do_GET(self):
        try:
            self.get()
        except DataError as error:
            self.send({"error": str(error), **error.details()}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.send({"error": "The request could not be completed. Check the server terminal."}, 500)

    def get(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            return self.send({"status": "ok"})
        if parsed.path == "/api/sample/preview":
            # A read-only overview. Do not create a saved run on each page visit.
            source = ROOT / "source" / "S5_measurements.csv"
            if not source.is_file():
                raise DataError("Sample preview unavailable.")
            rows = parse_csv(source.read_bytes(), source.name)["raw"]
            return self.send([{key: row[key] for key in ("sample", "depth_m", *CURVES)}
                              for row in sorted(rows, key=lambda row: row["depth_m"])])
        if parsed.path == "/api/sample/spectra":
            # Read-only; raw and spectra are parallel in acquisition order. A missing packet stays null.
            source = ROOT / "source" / "S5_UP.tfd"
            if not source.is_file():
                raise DataError("Sample spectra unavailable.")
            data = parse_tfd(source.read_bytes(), source.name)
            rows = sorted(({"sample": row["sample"], "depth_m": row["depth_m"], "spectrum": spectrum}
                           for row, spectrum in zip(data["raw"], data["spectra"])), key=lambda row: row["depth_m"])
            return self.send(json.dumps(rows, separators=(",", ":"), allow_nan=False).encode("utf-8"))
        if parsed.path == "/api/test-mode/types":
            return self.send({"types": {k: v[0] for k, v in ERROR_TYPES.items()}})
        match = re.fullmatch(r"/api/datasets/([a-f0-9]{32})/replay", parsed.path)
        if match:
            with LOCK:
                dataset = load(match[1])
            return self.send(build_timeline(dataset))
        match = re.fullmatch(r"/api/datasets/([a-f0-9]{32})(?:/export/([a-z]+))?", parsed.path)
        if match:
            with LOCK:
                dataset = load(match[1])
            if not match[2]:
                return self.send(dataset)
            kind = match[2]
            name = re.sub(r"[^a-zA-Z0-9_-]", "_", dataset["metadata"]["hole_id"])[:60] or "drillx"
            if kind == "csv":
                return self.send(table_csv(dataset["processed"], dataset["metadata"].get("data_origin")), content_type="text/csv; charset=utf-8", filename=name + "_corrected.csv")
            if kind == "xyz":
                return self.send(xyz_bytes(dataset, parse_qs(parsed.query)), content_type="text/plain; charset=utf-8", filename=name + ".xyz")
            if kind in ("spectra", "stabilized"):
                return self.send(spectrum_csv(dataset, kind), content_type="text/csv; charset=utf-8", filename=name + "_" + kind + ".csv")
            if kind == "json":
                return self.send(json.dumps(audit(dataset), indent=2).encode(), filename=name + "_processing.json")
            if kind == "changes":
                return self.send(changes_csv(dataset), content_type="text/csv; charset=utf-8", filename=name + "_changes.csv")
            if kind == "issues":
                return self.send(issues_csv(dataset), content_type="text/csv; charset=utf-8", filename=name + "_issues.csv")
            if kind == "zip":
                return self.send(bundle(dataset), content_type="application/zip", filename=name + "_results.zip")
            raise DataError("Unknown export format.")
        filename = STATIC_FILES.get(parsed.path)
        if not filename:
            return self.send({"error": "Not found"}, 404)
        path = STATIC_DIR / filename
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send(path.read_bytes(), content_type=mime + "; charset=utf-8")

    def do_POST(self):
        try:
            # Local app only: prevent a different website posting to the local server.
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                return self.send({"error": "Cross-origin requests are not allowed."}, 403)
            with LOCK:
                self.post()
        except DataError as error:
            self.send({"error": str(error), **error.details()}, 400)
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error) as error:
            self.send({"error": str(error)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.send({"error": "The file could not be processed. Check the server terminal."}, 500)

    def post(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/sample":
            path = ROOT / "source" / "S5_UP.tfd"
            if not path.is_file():
                raise DataError("Sample file source/S5_UP.tfd was not found.")
            return self.send(create(path.read_bytes(), path.name), 201)
        if parsed.path == "/api/test-mode":
            return self.send(test_mode(self.json_request()), 201)
        if parsed.path == "/api/upload":
            filename = query.get("filename", ["upload"])[0]
            factor = query.get("gr_factor", [""])[0].strip() or None
            return self.send(create(self.body(), filename, factor), 201)
        match = re.fullmatch(r"/api/datasets/([a-f0-9]{32})/(process|spectra|preview|calibration)", parsed.path)
        if not match:
            return self.send({"error": "Not found"}, 404)
        dataset = load(match[1])
        if match[2] == "spectra":
            filename = query.get("filename", ["spectrum.csv"])[0]
            data = self.body()
            attach_spectra(dataset, data, filename)
            (dataset_path(dataset["id"]) / ("attachment_" + uuid.uuid4().hex[:8] + ".csv")).write_bytes(data)
            reapply(dataset)  # revalidate: spectrum totals can now be checked
        elif match[2] == "calibration":
            request = self.json_request()
            set_gr_factor(dataset, request.get("gr_factor"))
            reapply(dataset)
        elif match[2] == "preview":
            request = self.json_request()
            if not isinstance(request.get("options", {}), dict):
                raise DataError("Invalid processing settings.")
            if "approvals" in request:  # the exact values this draft would save
                return self.send(rehearse(dataset, request.get("options"), request.get("edits"), request["approvals"]))
            return self.send({"suggestions": preview(dataset, request.get("options"), request.get("edits"))})
        else:
            request = self.json_request()
            meta = request.get("metadata", {})
            if not isinstance(meta, dict) or not isinstance(request.get("options", {}), dict):
                raise DataError("Invalid processing settings.")
            names = {}
            for field in ("hole_id", "run_id"):
                value = meta.get(field, dataset["metadata"][field])
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100:
                    raise DataError(f"{field} must be text with 1 to 100 characters.", field=field)
                names[field] = value.strip()
            apply(dataset, request.get("options"), request.get("edits"), request.get("approvals"))
            dataset["metadata"].update(names)  # only after the whole request has been validated
        save(dataset)
        self.send(dataset)

    def json_request(self):
        request = json.loads(self.body(2 * 1024 * 1024))
        if not isinstance(request, dict):
            raise DataError("Processing request must be a JSON object.")
        return request


DEFAULT_HOST = "127.0.0.1"  # loopback only; the container passes --host 0.0.0.0 explicitly
DEFAULT_PORT = 8000


def _port(text):
    try:
        value = int(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid port {text!r}") from error
    if not 0 <= value <= 65535:
        raise argparse.ArgumentTypeError(f"port {value} is outside 0-65535")
    return value


def _host(text):
    if not text.strip():
        raise argparse.ArgumentTypeError("host must not be empty")
    return text.strip()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="DrillX local spectral gamma workspace")
    parser.add_argument("--host", type=_host, default=DEFAULT_HOST,
                        help=f"interface to listen on (default {DEFAULT_HOST}, this computer only)")
    parser.add_argument("--port", type=_port, default=DEFAULT_PORT, help=f"port (default {DEFAULT_PORT}; 0 picks a free port)")
    return parser.parse_args(argv)


def create_server(host=DEFAULT_HOST, port=DEFAULT_PORT):
    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    args = parse_args(argv)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    TEST_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        server = create_server(args.host, args.port)
    except OSError as error:
        print(f"DrillX could not listen on {args.host}:{args.port}: {error.strerror or error}. "
              "Choose another port with --port.", file=sys.stderr, flush=True)
        return 1
    port = server.server_address[1]
    if args.host in ("127.0.0.1", "localhost", "::1"):
        print(f"DrillX is ready at http://localhost:{port}", flush=True)
    else:
        print(f"DrillX is listening on {args.host}:{port} (open http://localhost:{port} on this machine)", flush=True)
        print("Warning: all interfaces are reachable and the app has no login. Use this only inside a container "
              "or a trusted network.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDrillX stopped.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
