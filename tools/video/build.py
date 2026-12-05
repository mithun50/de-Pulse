"""Assemble the demo video: deck slides + recorded demo + narration + captions.

    python tools/video/build.py --out media/video
needs media/slides/slideNN.png (exported deck), <out>/audio (tts.py) and <out>/frames,
frames.json, timeline.json (record.py). Writes <out>/de-Pulse-demo.mp4 and .srt.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from script import SCENES  # noqa: E402

FF = imageio_ffmpeg.get_ffmpeg_exe()
FPS = 30
LEAD = 0.45          # silence before narration on slide scenes
TAIL = 0.55          # silence after narration on slide scenes
FADE = 0.35


def ff(*args, cwd=None):
    r = subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", *map(str, args)], cwd=cwd,
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("ffmpeg failed: " + r.stderr[-2000:])


def slide_clip(png: Path, wav: Path, dur: float, dst: Path, fade_in: bool, fade_out: bool):
    total = LEAD + dur + TAIL
    n = int(round(total * FPS))
    # upscale first so the slow push-in is smooth, then zoom from 1.0 to 1.035 around the centre
    vf = (f"scale=3840:2160,zoompan=z='1+0.035*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={n}:s=1920x1080:fps={FPS},format=yuv420p")
    fades = []
    if fade_in:
        fades.append(f"fade=t=in:st=0:d={FADE}")
    if fade_out:
        fades.append(f"fade=t=out:st={total - FADE:.3f}:d={FADE}")
    if fades:
        vf += "," + ",".join(fades)
    af = f"adelay={int(LEAD * 1000)}:all=1,apad,atrim=0:{total:.3f},aformat=sample_rates=48000:channel_layouts=stereo"
    ff("-loop", "1", "-i", png, "-i", wav, "-filter_complex", f"[0:v]{vf}[v];[1:a]{af}[a]",
       "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}", "-r", FPS,
       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", dst)
    return total, LEAD


def demo_clip(frames: list, frames_dir: Path, start: float, end: float, wav: Path, dst: Path,
              fade_in: bool, fade_out: bool, work: Path):
    total = end - start
    before = [f for f in frames if f[0] <= start]
    inside = [f for f in frames if start < f[0] < end]
    seq = ([(start, before[-1][1])] if before else []) + inside
    if not seq:
        seq = [(start, inside[0][1])]
    lst = work / f"{dst.stem}.txt"
    lines = []
    for i, (t, name) in enumerate(seq):
        t_next = seq[i + 1][0] if i + 1 < len(seq) else end
        d = max(0.001, t_next - max(t, start))
        lines.append(f"file '{(frames_dir / name).as_posix()}'\nduration {d:.4f}")
    lines.append(f"file '{(frames_dir / seq[-1][1]).as_posix()}'")
    lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    vf = f"fps={FPS},scale=1920:1080:flags=lanczos,format=yuv420p"
    fades = []
    if fade_in:
        fades.append(f"fade=t=in:st=0:d={FADE}")
    if fade_out:
        fades.append(f"fade=t=out:st={total - FADE:.3f}:d={FADE}")
    if fades:
        vf += "," + ",".join(fades)
    af = f"apad,atrim=0:{total:.3f},aformat=sample_rates=48000:channel_layouts=stereo"
    ff("-f", "concat", "-safe", "0", "-i", lst, "-i", wav, "-filter_complex", f"[0:v]{vf}[v];[1:a]{af}[a]",
       "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}", "-r", FPS,
       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", dst)
    return total, 0.0


# ---------------------------------------------------------------- captions
def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-zऀ-ॿ]", "", s.lower())


def caption_words(meta: dict) -> list[dict]:
    """Word timings with the script's own spelling and punctuation put back."""
    tokens = meta["text"].split()
    out, k = [], 0
    for w in meta["words"]:
        target = _norm(w["w"])
        j = k
        while j < len(tokens) and target and not _norm(tokens[j]).startswith(target) and j < k + 3:
            j += 1
        if j < len(tokens) and target and _norm(tokens[j]).startswith(target):
            # one token may be spoken as several words ("de-Pulse"): merge until it is used up
            if out and out[-1]["tok"] == j:
                out[-1]["e"] = w["t"] + w["d"]
                continue
            out.append({"s": w["t"], "e": w["t"] + w["d"], "w": tokens[j], "tok": j})
            k = j + 1 if _norm(tokens[j]) == target else j
        else:
            out.append({"s": w["t"], "e": w["t"] + w["d"], "w": w["w"], "tok": -1})
    return out


def chunks(words: list[dict], max_chars: int = 58, max_words: int = 10) -> list[dict]:
    res, cur = [], []
    for w in words:
        cur.append(w)
        text = " ".join(x["w"] for x in cur)
        end_sentence = w["w"][-1:] in ".?!:"
        soft = w["w"][-1:] in ","
        if len(text) >= max_chars or len(cur) >= max_words or end_sentence or (soft and len(cur) >= 5):
            res.append(cur)
            cur = []
    if cur:
        res.append(cur)
    return [{"s": c[0]["s"], "e": c[-1]["e"], "text": " ".join(x["w"] for x in c)} for c in res]


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="media/video")
    a = ap.parse_args()
    out = (ROOT / a.out).resolve()
    work = out / "build"
    work.mkdir(parents=True, exist_ok=True)
    frames = json.loads((out / "frames.json").read_text(encoding="utf-8"))
    timeline = {t["id"]: t for t in json.loads((out / "timeline.json").read_text(encoding="utf-8"))}
    frames_dir = out / "frames"

    clips, caps = [], []
    offset = 0.0
    kinds = [k for _, k, _, _ in SCENES]
    for i, (sid, kind, slide, _text) in enumerate(SCENES):
        meta = json.loads((out / "audio" / f"{sid}.json").read_text(encoding="utf-8"))
        wav = out / "audio" / f"{sid}.wav"
        dst = work / f"{i:02d}_{sid}.mp4"
        prev_kind = kinds[i - 1] if i else None
        next_kind = kinds[i + 1] if i + 1 < len(kinds) else None
        if kind == "slide":
            total, lead = slide_clip(ROOT / "media" / "slides" / f"slide{slide:02d}.png", wav, meta["duration"], dst,
                                     fade_in=True, fade_out=True)
        else:
            t = timeline[sid]
            total, lead = demo_clip(frames, frames_dir, t["start"], t["end"], wav, dst,
                                    fade_in=prev_kind != "demo", fade_out=next_kind != "demo", work=work)
        for c in chunks(caption_words(meta)):
            caps.append({"s": offset + lead + c["s"], "e": offset + lead + c["e"] + 0.25, "text": c["text"]})
        clips.append(dst)
        offset += total
        print(f"{sid}: {total:6.2f} s", flush=True)

    for j in range(len(caps) - 1):                       # no overlapping captions
        caps[j]["e"] = min(caps[j]["e"], caps[j + 1]["s"] - 0.02)
    srt = out / "de-Pulse-demo.srt"
    srt.write_text("\n".join(f"{n}\n{srt_time(c['s'])} --> {srt_time(c['e'])}\n{c['text']}\n"
                             for n, c in enumerate(caps, 1)), encoding="utf-8")

    concat = work / "clips.txt"
    concat.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips), encoding="utf-8")
    joined = work / "joined.mp4"
    ff("-f", "concat", "-safe", "0", "-i", concat, "-c", "copy", joined)

    style = ("FontName=Segoe UI Semibold,FontSize=13,PrimaryColour=&H00FFFFFF,OutlineColour=&H00141412,"
             "BackColour=&H8C141412,BorderStyle=3,Outline=6,Shadow=0,MarginV=9,Alignment=2")
    final = out / "de-Pulse-demo.mp4"
    # run with paths relative to <out> so the subtitles filter needs no drive-letter escaping
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", "build/joined.mp4",
                    "-vf", f"subtitles=de-Pulse-demo.srt:force_style='{style}'",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-c:a", "copy", "de-Pulse-demo.mp4"], cwd=out, check=True)
    print(f"wrote {final} ({offset / 60:.1f} min, {len(caps)} captions)")


if __name__ == "__main__":
    main()
