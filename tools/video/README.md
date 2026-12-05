# Demo video

Builds `media/video/de-Pulse-demo.mp4` (about 9 minutes, 1920x1080, narrated, with captions)
from the pitch deck and a real recording of the web console. `media/` is not tracked by git.

```mermaid
flowchart LR
    S["script.py<br/>scenes + narration"] --> T["tts.py<br/>voice + word timings"]
    T --> R["record.py<br/>real console, real Chrome,<br/>paced to the voice"]
    D["deck slides<br/>media/slides/*.png"] --> B
    T --> B["build.py<br/>clips, fades, captions"]
    R --> B
    B --> V["de-Pulse-demo.mp4<br/>+ de-Pulse-demo.srt"]
```

## Run it

```powershell
.venv\Scripts\pip install -r requirements-video.txt
.venv\Scripts\python -m playwright install ffmpeg      # once
# export the deck slides (PowerPoint on Windows) to media/slides/slide01.png ... slide12.png at 1920x1080
.venv\Scripts\python tools/video/tts.py     --out media/video
.venv\Scripts\python tools/video/record.py  --out media/video
.venv\Scripts\python tools/video/build.py   --out media/video
```

## How it works

| Step | What it does |
|---|---|
| `script.py` | 28 scenes: 12 deck slides and 16 live demo scenes, each with its narration. Numbers in the narration come from a dry run with the same key (`DEMO_KEY`), so they match the screen |
| `tts.py` | Free Microsoft neural voice through `edge-tts` (`en-IN-NeerjaExpressiveNeural`). Only the narration text is sent to the speech service, never any record. Saves audio and the time of every word |
| `record.py` | Starts its own console (port 8766, fresh runs folder), opens it in the installed Chrome through Playwright, and does the demo with a visible moving cursor and real typing. Frames come from Chrome's screencast at 1920x1080. Each scene lasts at least as long as its narration |
| `build.py` | Turns slides into clips with a slow push-in, cuts the recording per scene, adds the narration, fades between sections, builds captions from the word timings (with the script's punctuation) and burns them in. Also writes the `.srt` |

The demo uses only synthetic data: the practice set and `samples/upload_demo.zip`.
