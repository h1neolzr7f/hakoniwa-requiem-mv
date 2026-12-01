#!/usr/bin/env python3
"""Offline integrity verifier for the Hakoniwa Requiem Remotion MV project.

Validates:
1. Every media asset referenced in mv/src/timeline.tsx (img / video) exists on disk.
2. mv/src/data/lyrics.json schema, monotonic timestamps, and every lyric index /
   charT(i, 'char') call in timeline.tsx.
3. mv/src/data/audio.json beat/envelope arrays & monotonic beat timings.
4. mv/src/data/prologue.json and mv/src/data/omake.json structure & positive durations.
5. Syntax compilation check for Python helper scripts under tools/.
"""

from __future__ import annotations

import argparse
import json
import py_compile
import re
import sys
from pathlib import Path
from typing import Any


IMG_REF_RE = re.compile(r"img\s*:\s*['\"]([A-Za-z0-9._-]+)['\"]")
VIDEO_REF_RE = re.compile(r"video\s*:\s*['\"]([A-Za-z0-9._-]+)['\"]")
LYRIC_IDX_RE = re.compile(r"\b(?:cutAt|ls|le)\(\s*(\d+)\s*\)")
CHAR_T_RE = re.compile(r"\bcharT\(\s*(\d+)\s*,\s*['\"]([^'\"]+)['\"]\s*\)")
SHOT_ID_RE = re.compile(r"id\s*:\s*['\"]([A-Za-z0-9_-]+)['\"]")


def collect_disk_assets(root: Path) -> tuple[set[str], set[str]]:
    imgs: set[str] = set()
    for sub in ("assets/scenes", "assets/keyframes", "assets/props", "assets/characters", "assets/comic"):
        d = root / sub
        if d.is_dir():
            for p in d.iterdir():
                if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                    imgs.add(p.stem)
    videos: set[str] = set()
    vdir = root / "videos"
    if vdir.is_dir():
        for p in vdir.iterdir():
            if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".webm"}:
                videos.add(p.stem)
    return imgs, videos


def verify_project(root: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    data_dir = root / "mv" / "src" / "data"
    timeline_path = root / "mv" / "src" / "timeline.tsx"

    # 1. Lyrics validation
    lyrics_path = data_dir / "lyrics.json"
    lyrics: list[dict[str, Any]] = []
    if not lyrics_path.is_file():
        errors.append(f"Missing lyrics file: {lyrics_path}")
    else:
        lyrics = json.loads(lyrics_path.read_text(encoding="utf-8"))
        if not isinstance(lyrics, list) or not lyrics:
            errors.append("lyrics.json must be a non-empty JSON list")
        else:
            prev_start = -1.0
            for idx, line in enumerate(lyrics):
                start = float(line.get("start", -1))
                end = float(line.get("end", -1))
                text = line.get("text", "")
                chars = line.get("chars", [])
                if not text:
                    errors.append(f"lyrics[{idx}] has empty text")
                if start < 0 or end < start:
                    errors.append(f"lyrics[{idx}] invalid interval [{start}, {end}]")
                if start < prev_start - 1e-6:
                    errors.append(f"lyrics[{idx}] start {start} < previous start {prev_start}")
                prev_start = start
                prev_ct = -1.0
                for ci, ch in enumerate(chars):
                    ct = float(ch.get("t", -1))
                    if ct < prev_ct - 1e-6:
                        errors.append(f"lyrics[{idx}].chars[{ci}] non-monotonic timestamp {ct} < {prev_ct}")
                    prev_ct = ct

    # 2. Timeline asset & lyric cross-check
    disk_imgs, disk_videos = collect_disk_assets(root)
    ref_imgs: list[str] = []
    ref_videos: list[str] = []
    shot_ids: list[str] = []

    if not timeline_path.is_file():
        errors.append(f"Missing timeline file: {timeline_path}")
    else:
        src = timeline_path.read_text(encoding="utf-8")
        ref_imgs = sorted(set(IMG_REF_RE.findall(src)))
        ref_videos = sorted(set(VIDEO_REF_RE.findall(src)))
        shot_ids = SHOT_ID_RE.findall(src)

        if len(shot_ids) != len(set(shot_ids)):
            seen: set[str] = set()
            dups = sorted({s for s in shot_ids if s in seen or seen.add(s)})
            errors.append(f"Duplicate shot IDs in timeline.tsx: {dups}")

        for img in ref_imgs:
            if img not in disk_imgs:
                errors.append(f"Timeline references missing image asset: {img}")
        for vid in ref_videos:
            if vid not in disk_videos:
                errors.append(f"Timeline references missing video asset: {vid}")

        for m in LYRIC_IDX_RE.finditer(src):
            i = int(m.group(1))
            if i < 0 or i >= len(lyrics):
                errors.append(f"Timeline lyric index out of bounds: {m.group(0)} (len={len(lyrics)})")

        for m in CHAR_T_RE.finditer(src):
            i = int(m.group(1))
            ch = m.group(2)
            if i < 0 or i >= len(lyrics):
                errors.append(f"Timeline charT index out of bounds: {m.group(0)}")
            else:
                line_chars = {c.get("c") for c in lyrics[i].get("chars", [])}
                if ch not in line_chars:
                    errors.append(f"Timeline charT({i}, '{ch}') character not found in lyrics[{i}]")

        unused_videos = sorted(disk_videos - set(ref_videos))
        if unused_videos:
            warnings.append(f"Unreferenced video files in videos/: {unused_videos}")

    # 3. Audio metadata validation
    audio_path = data_dir / "audio.json"
    audio_summary: dict[str, Any] = {}
    if not audio_path.is_file():
        errors.append(f"Missing audio metadata: {audio_path}")
    else:
        audio = json.loads(audio_path.read_text(encoding="utf-8"))
        for key in ("fps", "tempo", "rms", "onset", "low", "beats"):
            if key not in audio:
                errors.append(f"audio.json missing required key: {key}")
        beats = audio.get("beats", [])
        if any(beats[i] > beats[i + 1] for i in range(len(beats) - 1)):
            errors.append("audio.json beats array is not monotonically non-decreasing")
        audio_summary = {
            "fps": audio.get("fps"),
            "tempo": audio.get("tempo"),
            "frames": len(audio.get("rms", [])),
            "beats": len(beats),
        }

    # 4. Prologue & Omake schemas
    extra_durations: dict[str, float] = {}
    for name in ("prologue.json", "omake.json"):
        p = data_dir / name
        if not p.is_file():
            errors.append(f"Missing data file: {p}")
            continue
        obj = json.loads(p.read_text(encoding="utf-8"))
        dur = float(obj.get("duration", 0))
        if dur <= 0:
            errors.append(f"{name} must declare positive duration, got {dur}")
        extra_durations[name] = dur

    # 5. Python tooling syntax check
    tools_dir = root / "tools"
    py_scripts = sorted(tools_dir.glob("*.py")) if tools_dir.is_dir() else []
    for script in py_scripts:
        try:
            py_compile.compile(str(script), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"Syntax error in {script.name}: {exc}")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "shots": len(shot_ids),
            "referenced_images": len(ref_imgs),
            "disk_images": len(disk_imgs),
            "referenced_videos": len(ref_videos),
            "disk_videos": len(disk_videos),
            "lyric_lines": len(lyrics),
            "python_tools_checked": len(py_scripts),
            "audio": audio_summary,
            "extra_durations": extra_durations,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Hakoniwa Requiem MV assets, timeline, and data integrity.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent, help="Project root directory")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    report = verify_project(args.root.resolve())
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        s = report["stats"]
        print(
            f"[verify] status={'PASS' if report['ok'] else 'FAIL'} | "
            f"shots={s['shots']} imgs={s['referenced_images']}/{s['disk_images']} "
            f"videos={s['referenced_videos']}/{s['disk_videos']} "
            f"lyrics={s['lyric_lines']} beats={s['audio'].get('beats')} "
            f"py_tools={s['python_tools_checked']}"
        )
        for w in report["warnings"]:
            print(f"  WARN: {w}")
        for e in report["errors"]:
            print(f"  ERROR: {e}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
