"""Shared helpers for the ingestion jobs: configuration, retries, writing to bronze.

Credentials are never in this repository. Every job reads them from the
environment, which `load_env()` fills from a local `.env` file if one exists
(see `.env.example`; `.env` is git-ignored). Google Cloud access uses the
Application Default Credentials of whoever runs the job
(`gcloud auth application-default login`), never a key file.
"""

import datetime as dt
import io
import json
import os
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parents[1]
STATE_DIR = Path(__file__).resolve().parent / "state"


def load_env(path: Path = REPO / ".env") -> None:
    """Fill os.environ from KEY=VALUE lines, without overriding what is set."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"missing environment variable {name} (see .env.example)")
    return value


def with_retries(action, what: str, attempts: int = 6, first_delay: float = 1.0):
    """Run action(); on failure wait 1, 2, 4, 8, 16 s, then give up."""
    delay = first_delay
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except Exception as error:  # noqa: BLE001 - we re-raise after the last try
            if attempt == attempts:
                print(f"{what}: giving up after {attempts} attempts: {error}", flush=True)
                raise
            print(f"{what}: attempt {attempt} failed ({error}); retrying in {delay:.0f} s",
                  flush=True)
            time.sleep(delay)
            delay *= 2


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def stamp(moment: dt.datetime | None = None) -> str:
    """A sortable, path-safe UTC timestamp: 20261101T204512Z."""
    return (moment or utc_now()).strftime("%Y%m%dT%H%M%SZ")


class Bronze:
    """Writes Parquet objects to the bronze bucket, create-only.

    `if_generation_match=0` makes the upload fail if the object already
    exists: the same rule the bucket enforces on group members
    (roles/storage.objectCreator), so a bug cannot overwrite bronze.
    With `BRONZE_LOCAL_DIR` set, objects are written to that folder instead
    (for a dry run without cloud access).
    """

    def __init__(self) -> None:
        self.local = os.environ.get("BRONZE_LOCAL_DIR")
        if self.local:
            self.bucket = None
            return
        from google.cloud import storage  # imported here: not needed for dry runs
        self.bucket = storage.Client(project=os.environ.get("GCP_PROJECT_ID")).bucket(
            require("BRONZE_BUCKET"))

    def put_bytes(self, name: str, data: bytes, content_type: str) -> str:
        if self.bucket is None:
            target = Path(self.local) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise FileExistsError(target)
            target.write_bytes(data)
            return str(target)
        blob = self.bucket.blob(name)
        with_retries(lambda: blob.upload_from_string(
            data, content_type=content_type, if_generation_match=0), f"upload {name}")
        return f"gs://{self.bucket.name}/{name}"

    def put_table(self, name: str, table: pa.Table) -> str:
        buffer = io.BytesIO()
        pq.write_table(table, buffer, compression="snappy")
        return self.put_bytes(name, buffer.getvalue(), "application/vnd.apache.parquet")


def read_state(stream: str) -> dict:
    path = STATE_DIR / f"{stream}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_state(stream: str, state: dict) -> None:
    """Write the cursor atomically: a crash mid-write leaves the old one."""
    STATE_DIR.mkdir(exist_ok=True)
    path = STATE_DIR / f"{stream}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)
