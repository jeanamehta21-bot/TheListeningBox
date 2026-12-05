import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database
import import_birdnet_csv

class BirdNETCSVImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.recordings = self.root / "recordings"
        self.recordings.mkdir()
        self.audio = self.recordings / "2026-12-05" / "12-00-00-000000.wav"
        self.audio.parent.mkdir()
        self.audio.write_bytes(b"test audio")
        self.patches = [
            patch.object(database, "DATA_DIR", self.root / "data"),
            patch.object(database, "DATABASE_PATH", self.root / "data" / "test.db"),
            patch.object(import_birdnet_csv, "RECORDINGS_DIR", self.recordings),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        database.initialize_database()
        database.save_recording(str(self.audio), {"duration_seconds":30,"size_bytes":10000},
                                {"timestamp":"2026-12-05T12:00:00","cpu_temperature_c":None,
                                 "audio_rms":None,"audio_peak":None,"sound_level":"unknown"})
        self.csv = self.root / "sample.BirdNET.results.csv"
        with self.csv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["Start (s)","End (s)","Scientific name","Common name","Confidence","File"])
            writer.writeheader()
            writer.writerow({"Start (s)":"3","End (s)":"6","Scientific name":"Turdus migratorius",
                             "Common name":"American Robin","Confidence":"0.91",
                             "File":r"C:\\ListeningBox\\recordings\\2026-12-05\\12-00-00-000000.wav"})

    def test_imports_and_uses_segment_timestamp(self):
        result = import_birdnet_csv.import_csv_file(self.csv)
        self.assertEqual(result["imported"], 1)
        detections = database.recent_detections()
        self.assertEqual(detections[0]["species"], "American Robin")
        self.assertEqual(detections[0]["created_at"], "2026-12-05T12:00:03")

    def test_import_is_idempotent(self):
        import_birdnet_csv.import_csv_file(self.csv)
        result = import_birdnet_csv.import_csv_file(self.csv)
        self.assertEqual(result["imported"], 0)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(len(database.recent_detections()), 1)

if __name__ == "__main__":
    unittest.main()
