"""Operational health checks for the Listening Box station."""
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from config import DATABASE_PATH, INTERVAL_MINUTES, RECORDINGS_DIR
from database import get_connection


def get_station_health():
    """Return live service, latest-file, and storage checks without changing state."""
    try:
        result = subprocess.run(
            ["systemctl", "is-active", "listening-box.service"],
            capture_output=True, text=True, timeout=3, check=False,
        )
        scheduler_active = result.returncode == 0 and result.stdout.strip() == "active"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        scheduler_active = False

    latest = None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, file_path, started_at FROM recordings ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        if row:
            latest = dict(row)

    latest_exists = False
    age_minutes = None
    latest_time = None
    if latest:
        audio_path = Path(latest["file_path"]).resolve()
        recordings_root = RECORDINGS_DIR.resolve()
        latest_exists = audio_path.is_relative_to(recordings_root) and audio_path.is_file()
        try:
            timestamp = datetime.fromisoformat(latest["started_at"])
            age_minutes = max(0.0, (datetime.now() - timestamp).total_seconds() / 60)
            latest_time = latest["started_at"]
        except (TypeError, ValueError):
            pass

    try:
        disk = shutil.disk_usage(RECORDINGS_DIR if RECORDINGS_DIR.exists() else DATABASE_PATH.parent)
        disk_free_gb = round(disk.free / (1024 ** 3), 1)
    except OSError:
        disk_free_gb = None

    freshness_limit = max(INTERVAL_MINUTES * 2 + 2, 5)
    recording_fresh = age_minutes is not None and age_minutes <= freshness_limit
    if scheduler_active and latest_exists and recording_fresh:
        overall = "healthy"
    elif latest_exists:
        overall = "attention"
    else:
        overall = "offline"

    return {
        "status": overall,
        "scheduler_active": scheduler_active,
        "latest_recording": latest_time,
        "latest_recording_exists": latest_exists,
        "recording_age_minutes": round(age_minutes, 1) if age_minutes is not None else None,
        "recording_fresh": recording_fresh,
        "disk_free_gb": disk_free_gb,
    }
