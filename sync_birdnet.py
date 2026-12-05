"""Pull new Pi recordings, analyze them with BirdNET on this computer, and import CSVs on the Pi.

Requires OpenSSH ssh/scp on this computer and SSH access to the Pi. The Pi only records;
BirdNET runs on this computer. Run with --watch to keep the transfer/analyze/import loop alive.
"""
import argparse
import logging
import os
import posixpath
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("listeningbox.sync")

def _remote_dir_expression(value):
    if value.startswith("~/"):
        return '"$HOME"/' + shlex.quote(value[2:])
    if value == "~":
        return '"$HOME"'
    return shlex.quote(value)

class PiSync:
    def __init__(self, host, pi_dir, work_dir, key=None):
        self.host = host
        self.pi_dir = pi_dir
        self.work_dir = Path(work_dir).expanduser().resolve()
        self.recordings = self.work_dir / "recordings"
        self.results = self.work_dir / "birdnet-results"
        self.key = key
        self.ssh_options = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
        if key:
            self.ssh_options += ["-i", str(Path(key).expanduser())]
        self.recordings.mkdir(parents=True, exist_ok=True)
        self.results.mkdir(parents=True, exist_ok=True)

    def _ssh(self, command):
        completed = subprocess.run(["ssh", *self.ssh_options, self.host, command],
                                   capture_output=True, text=True, check=True)
        return completed.stdout.strip()

    def _scp(self, source, destination):
        subprocess.run(["scp", *self.ssh_options, str(source), str(destination)], check=True)

    def transfer_new_recordings(self):
        remote_dir = _remote_dir_expression(self.pi_dir)
        output = self._ssh(f"cd {remote_dir} && printf '%s\\n' \"$(pwd)\" && find recordings -type f -name '*.wav' -printf '%P\\n' | sort")
        lines = output.splitlines()
        if not lines:
            raise RuntimeError("The Pi returned no project directory. Check LISTENING_BOX_PI_DIR.")
        project_root = lines[0]
        relative_files = [line.strip() for line in lines[1:] if line.strip()]
        copied = 0
        for relative in relative_files:
            local_path = self.recordings.joinpath(*relative.split("/"))
            if local_path.is_file():
                continue
            local_path.parent.mkdir(parents=True, exist_ok=True)
            remote_path = posixpath.join(project_root, "recordings", relative)
            self._scp(f"{self.host}:{remote_path}", local_path)
            copied += 1
        LOG.info("Pi recordings found=%d; newly transferred=%d", len(relative_files), copied)
        return len(relative_files), copied

    def analyze(self):
        command = [sys.executable, str(ROOT / "analyze_recordings.py"),
                   "--recordings-dir", str(self.recordings),
                   "--output-dir", str(self.results)]
        subprocess.run(command, cwd=ROOT, check=True)

    def return_csvs_and_import(self):
        remote_dir = _remote_dir_expression(self.pi_dir)
        remote_results = self._ssh(f"cd {remote_dir} && mkdir -p birdnet-results && readlink -f birdnet-results")
        csv_files = sorted(self.results.glob("*.BirdNET.results.csv"))
        for csv_file in csv_files:
            self._scp(csv_file, f"{self.host}:{posixpath.join(remote_results, csv_file.name)}")
        if not csv_files:
            LOG.info("No BirdNET CSV files to send.")
            return
        command = (f"cd {remote_dir} && python3 import_birdnet_csv.py --csv-dir birdnet-results")
        result = self._ssh(command)
        if result:
            LOG.info("Pi dashboard database import: %s", result)

    def cycle(self):
        total, copied = self.transfer_new_recordings()
        if total == 0:
            LOG.info("No WAV recordings exist on the Pi yet.")
            return
        self.analyze()
        self.return_csvs_and_import()

def main():
    parser = argparse.ArgumentParser(description="Automatic Listening Box Pi → BirdNET → dashboard pipeline.")
    parser.add_argument("--watch", action="store_true", help="Repeat the sync loop until stopped.")
    parser.add_argument("--interval", type=int, default=120, help="Seconds between checks in watch mode (default: 120).")
    parser.add_argument("--work-dir", type=Path, default=Path.home() / "ListeningBoxAnalysis")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    host = os.getenv("LISTENING_BOX_PI_HOST")
    if not host:
        parser.error("Set LISTENING_BOX_PI_HOST to the Pi SSH host (for example, jeana@listening-box-pi.local).")
    pi_dir = os.getenv("LISTENING_BOX_PI_DIR", "~/TheListeningBox")
    key = os.getenv("LISTENING_BOX_SSH_KEY")
    worker = PiSync(host, pi_dir, args.work_dir, key)
    while True:
        try:
            worker.cycle()
        except subprocess.CalledProcessError as exc:
            LOG.error("SSH/SCP command failed (%s). Check SSH access and Pi network connection.", exc)
        except Exception:
            LOG.exception("BirdNET sync cycle failed; the next cycle will retry.")
        if not args.watch:
            break
        time.sleep(max(30, args.interval))

if __name__ == "__main__":
    main()
