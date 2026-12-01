from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import verify_project as vp  # noqa: E402


class TestHakoniwaVerifier(unittest.TestCase):
    def test_real_repository_passes_all_invariants(self) -> None:
        report = vp.verify_project(ROOT)
        self.assertTrue(report["ok"], msg=f"Unexpected errors: {report['errors']}")
        self.assertGreater(report["stats"]["shots"], 10)
        self.assertEqual(report["stats"]["lyric_lines"], 42)
        self.assertGreater(report["stats"]["referenced_images"], 10)
        self.assertGreater(report["stats"]["referenced_videos"], 0)

    def test_detects_missing_assets_and_bad_char_ref(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base / "mv" / "src" / "data").mkdir(parents=True)
            (base / "assets" / "scenes").mkdir(parents=True)
            (base / "videos").mkdir(parents=True)

            (base / "mv" / "src" / "data" / "lyrics.json").write_text(
                json.dumps([{"section": "V1", "text": "雨落", "start": 1.0, "end": 2.0, "chars": [{"c": "雨", "t": 1.0}, {"c": "落", "t": 1.5}]}]),
                encoding="utf-8",
            )
            (base / "mv" / "src" / "data" / "audio.json").write_text(
                json.dumps({"fps": 30, "tempo": 120, "rms": [0.1], "onset": [0.0], "low": [0.1], "beats": [0.5, 1.0]}),
                encoding="utf-8",
            )
            (base / "mv" / "src" / "data" / "prologue.json").write_text(json.dumps({"duration": 5.0}), encoding="utf-8")
            (base / "mv" / "src" / "data" / "omake.json").write_text(json.dumps({"duration": 4.0}), encoding="utf-8")
            (base / "mv" / "src" / "timeline.tsx").write_text(
                "export const SHOTS = [{ id: 's1', media: { img: 'MISSING_IMG' }, t: charT(0, '晴'), x: cutAt(9) }];",
                encoding="utf-8",
            )

            report = vp.verify_project(base)
            self.assertFalse(report["ok"])
            joined = "\n".join(report["errors"])
            self.assertIn("MISSING_IMG", joined)
            self.assertIn("charT(0, '晴')", joined)
            self.assertIn("cutAt(9)", joined)


if __name__ == "__main__":
    unittest.main()
