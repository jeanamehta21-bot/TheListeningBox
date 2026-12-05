"""Import normalized BirdNET CSV candidates into the Listening Box SQLite database."""
import argparse
import csv
import logging
from datetime import datetime, timedelta
from pathlib import Path, PureWindowsPath

from config import RECORDINGS_DIR
from database import get_connection, initialize_database

LOG = logging.getLogger("listeningbox.birdnet_import")
REQUIRED = {"Start (s)", "End (s)", "Scientific name", "Common name", "Confidence", "File"}

def _relative_audio_key(value):
    raw = str(value or "").replace("\\", "/")
    parts = [part for part in raw.split("/") if part]
    return "/".join(parts[-2:]) if len(parts) >= 2 else (parts[-1] if parts else "")

def _recording_index(conn):
    index = {}
    basename_index = {}
    for row in conn.execute("SELECT id, file_path, started_at FROM recordings"):
        path = Path(row["file_path"])
        try:
            relative = path.resolve().relative_to(RECORDINGS_DIR.resolve()).as_posix()
        except (OSError, ValueError):
            relative = "/".join(path.as_posix().split("/")[-2:])
        index[relative] = dict(row)
        basename_index.setdefault(path.name, []).append(dict(row))
    return index, basename_index

def import_csv_file(csv_path):
    csv_path = Path(csv_path)
    imported = skipped = unmatched = 0
    initialize_database()
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{csv_path.name}: missing columns: {sorted(missing)}")
        with get_connection() as conn:
            recordings, by_name = _recording_index(conn)
            for row in reader:
                key = _relative_audio_key(row.get("File"))
                recording = recordings.get(key)
                if recording is None:
                    candidates = by_name.get(Path(key).name, [])
                    if len(candidates) == 1:
                        recording = candidates[0]
                if recording is None:
                    unmatched += 1
                    continue
                try:
                    start = float(row["Start (s)"])
                    end = float(row["End (s)"])
                    confidence = float(row["Confidence"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{csv_path.name}: invalid numeric detection row") from exc
                if start < 0 or end <= start or not 0 <= confidence <= 1:
                    raise ValueError(f"{csv_path.name}: detection values out of range")
                scientific = (row.get("Scientific name") or "").strip() or None
                common = (row.get("Common name") or "").strip()
                label = common or scientific or "Unknown"
                exists = conn.execute("""
                    SELECT 1 FROM detections
                    WHERE recording_id=? AND model_name='BirdNET'
                      AND start_seconds=? AND end_seconds=?
                      AND scientific_name IS ? AND confidence=?
                    LIMIT 1
                """, (recording["id"], start, end, scientific, confidence)).fetchone()
                if exists:
                    skipped += 1
                    continue
                try:
                    recorded_at = datetime.fromisoformat(recording["started_at"])
                    created_at = (recorded_at + timedelta(seconds=start)).isoformat(timespec="seconds")
                except (TypeError, ValueError):
                    created_at = datetime.now().isoformat(timespec="seconds")
                conn.execute("""
                    INSERT INTO detections(
                      recording_id,species,confidence,start_seconds,end_seconds,created_at,
                      model_name,category,scientific_name
                    ) VALUES(?,?,?,?,?,?,?,?,?)
                """, (recording["id"], label, confidence, start, end, created_at,
                      "BirdNET", "bird", scientific))
                imported += 1
    LOG.info("%s: imported=%d already_present=%d unmatched=%d", csv_path.name, imported, skipped, unmatched)
    return {"imported": imported, "skipped": skipped, "unmatched": unmatched}

def import_directory(directory):
    files = sorted(Path(directory).rglob("*.BirdNET.results.csv"))
    totals = {"files": len(files), "imported": 0, "skipped": 0, "unmatched": 0}
    for file in files:
        result = import_csv_file(file)
        for key in ("imported", "skipped", "unmatched"):
            totals[key] += result[key]
    return totals

def main():
    parser = argparse.ArgumentParser(description="Import BirdNET result CSVs into the dashboard database.")
    parser.add_argument("--csv-dir", type=Path, default=Path("birdnet-results"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not args.csv_dir.is_dir():
        parser.error(f"CSV directory does not exist: {args.csv_dir}")
    totals = import_directory(args.csv_dir)
    LOG.info("Import finished: %s", totals)
    if totals["unmatched"]:
        LOG.warning("%d CSV rows could not be matched to saved Pi recordings.", totals["unmatched"])

if __name__ == "__main__":
    main()
