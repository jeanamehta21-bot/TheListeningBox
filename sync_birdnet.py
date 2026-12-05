"""Pull completed Pi WAVs, analyze with desktop BirdNET, and import CSVs on the Pi.

Run on the analysis computer, not on the Pi. Requires OpenSSH ssh/scp and a working
BirdNET installation in this repository environment. Use --watch for continuous sync.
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

def _remote_dir(value):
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
        self.ssh_options = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
        if key:
            self.ssh_options += ["-i", str(Path(key).expanduser())]
        self.recordings.mkdir(parents=True, exist_ok=True)
        self.results.mkdir(parents=True, exist_ok=True)

    def ssh(self, command):
        result = subprocess.run(["ssh", *self.ssh_options, self.host, command],
                                capture_output=True, text=True, check=True)
        return result.stdout.strip()

    def scp(self, source, destination):
        subprocess.run(["scp", *self.ssh_options, str(source), str(destination)], check=True)

    def transfer_recordings(self):
        remote = _remote_dir(self.pi_dir)
        # Ignore files modified in the last minute so an active arecord write is never copied.
        listing = self.ssh(
            f"cd {remote} && printf '%s\\n' \"$(pwd)\" && "
            "find recordings -type f -name '*.wav' -mmin +1 -printf '%s\t%P\\n' | sort"
        )
        lines = listing.splitlines()
        if not lines:
            raise RuntimeError("Pi did not return its project directory.")
        project_root = lines[0]
        copied = 0
        for line in lines[1:]:
            if "\t" not in line:
                continue
            size_text, relative = line.split("\t", 1)
            expected_size = int(size_text)
            local = self.recordings.joinpath(*relative.split("/"))
            if local.is_file() and local.stat().st_size == expected_size:
                continue
            local.parent.mkdir(parents=True, exist_ok=True)
            temp = local.with_name(local.name + ".part")
            remote_file = posixpath.join(project_root, "recordings", relative)
            try:
                self.scp(f"{self.host}:{remote_file}", temp)
                if temp.stat().st_size != expected_size:
                    raise RuntimeError(f"Incomplete transfer for {relative}: expected {expected_size}, got {temp.stat().st_size}")
                temp.replace(local)
                copied += 1
            finally:
                temp.unlink(missing_ok=True)
        LOG.info("Completed Pi recordings transferred: %d", copied)
        return copied

    def analyze_new_recordings(self):
        subprocess.run([
            sys.executable, str(ROOT / "analyze_recordings.py"),
            "--recordings-dir", str(self.recordings),
            "--output-dir", str(self.results),
        ], cwd=ROOT, check=True)

    def upload_results_and_import(self):
        remote = _remote_dir(self.pi_dir)
        remote_results = self.ssh(f"cd {remote} && mkdir -p birdnet-results && readlink -f birdnet-results")
        csv_files = sorted(self.results.rglob("*.BirdNET.results.csv"))
        uploaded = 0
        for csv_file in csv_files:
            relative = csv_file.relative_to(self.results).as_posix()
            remote_file = posixpath.join(remote_results, relative)
            remote_parent = posixpath.dirname(remote_file)
            exists = self.ssh(f"test -f {shlex.quote(remote_file)} && echo yes || echo no")
            if exists == "yes":
                continue
            self.ssh(f"mkdir -p {shlex.quote(remote_parent)}")
            temporary_remote = remote_file + ".part"
            self.scp(csv_file, f"{self.host}:{temporary_remote}")
            self.ssh(f"mv {shlex.quote(temporary_remote)} {shlex.quote(remote_file)}")
            uploaded += 1
        if uploaded:
            LOG.info("Uploaded %d BirdNET result CSVs.", uploaded)
        if csv_files:
            result = self.ssh(
                f"cd {remote} && python3 import_birdnet_csv.py --csv-dir birdnet-results"
            )
            if result:
                LOG.info("Pi database import: %s", result)

    def cycle(self):
        self.transfer_recordings()
        # Always scan the local archive. This recovers recordings that were
        # transferred during a cycle whose analysis later failed.
        # analyze_recordings.py skips files that already have normalized CSVs.
        self.analyze_new_recordings()
        # Re-run the idempotent importer every cycle so interrupted imports recover.
        self.upload_results_and_import()

def main():
    parser = argparse.ArgumentParser(description="Pi → desktop BirdNET → Pi dashboard pipeline.")
    parser.add_argument("--watch", action="store_true", help="Repeat until stopped.")
    parser.add_argument("--interval", type=int, default=120, help="Seconds between checks.")
    parser.add_argument("--work-dir", type=Path, default=Path.home() / "ListeningBoxAnalysis")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    host = os.getenv("LISTENING_BOX_PI_HOST")
    if not host:
        parser.error("Set LISTENING_BOX_PI_HOST to the Pi SSH host, e.g. user@listening-box-pi.local.")
    worker = PiSync(host, os.getenv("LISTENING_BOX_PI_DIR", "~/TheListeningBox"),
                    args.work_dir, os.getenv("LISTENING_BOX_SSH_KEY"))
    while True:
        try:
            worker.cycle()
        except subprocess.CalledProcessError:
            LOG.exception("SSH/SCP failed. Check the Pi connection and SSH access; retrying.")
        except Exception:
            LOG.exception("Sync cycle failed; retrying next cycle.")
        if not args.watch:
            break
        time.sleep(max(30, args.interval))

if __name__ == "__main__":
    main()
