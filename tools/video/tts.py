"""Narration audio + word timings for every scene (free Microsoft neural voices via edge-tts).

Only the narration text in tools/video/script.py is sent to the speech service; no patient
data, synthetic or real, ever is.

    python tools/video/tts.py --out media/video
writes <out>/audio/<scene>.wav (48 kHz mono) and <out>/audio/<scene>.json (duration, words).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import wave
from pathlib import Path

import edge_tts
import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from script import RATE, SCENES, VOICE  # noqa: E402

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


async def speak(scene_id: str, text: str, out: Path) -> dict:
    mp3 = out / f"{scene_id}.mp3"
    words = []
    comm = edge_tts.Communicate(text, VOICE, rate=RATE, boundary="WordBoundary")
    with open(mp3, "wb") as fh:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                fh.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                # offsets are in 100 ns ticks
                words.append({"t": chunk["offset"] / 1e7, "d": chunk["duration"] / 1e7, "w": chunk["text"]})
    wav = out / f"{scene_id}.wav"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "48000", "-ac", "1", str(wav)], check=True)
    with wave.open(str(wav)) as w:
        dur = w.getnframes() / w.getframerate()
    mp3.unlink()
    meta = {"id": scene_id, "duration": round(dur, 3), "text": text, "words": words}
    (out / f"{scene_id}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="media/video")
    ap.add_argument("--only", help="comma-separated scene ids")
    a = ap.parse_args()
    out = Path(a.out) / "audio"
    out.mkdir(parents=True, exist_ok=True)
    only = set(a.only.split(",")) if a.only else None
    total = 0.0
    for sid, _kind, _slide, text in SCENES:
        if only and sid not in only:
            continue
        meta = await speak(sid, text, out)
        total += meta["duration"]
        print(f"{sid}: {meta['duration']:6.2f} s, {len(meta['words'])} words")
    print(f"total narration {total / 60:.1f} min")


if __name__ == "__main__":
    asyncio.run(main())
