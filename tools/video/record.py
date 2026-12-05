"""Record the live demo: a real console, a real browser, real clicks and typing.

Starts its own console (fresh runs folder, port 8766), drives the installed Chrome with
Playwright, captures frames with Chrome's screencast (sharper than Playwright's video) and
paces each scene to its narration length from tools/video/tts.py.

    python tools/video/record.py --out media/video
writes <out>/frames/*.jpg, <out>/frames.json (frame times) and <out>/timeline.json.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from script import DEMO_KEY, SCENES  # noqa: E402

W, H = 1920, 1080          # output frame size
VW, VH, DPR = 1600, 900, 1.2   # browser window: laptop-like scaling, larger text
PORT = 8766

CURSOR_JS = r"""
(() => {
  const add = () => {
    if (document.getElementById('__demo_cursor')) return;
    const c = document.createElement('div');
    c.id = '__demo_cursor';
    Object.assign(c.style, {position: 'fixed', left: '0', top: '0', width: '26px', height: '26px', zIndex: '2147483647',
      pointerEvents: 'none', transform: 'translate(800px, 450px)', transition: 'transform 0s'});
    c.innerHTML = '<svg width="26" height="26" viewBox="0 0 26 26"><path d="M3 2 L3 21 L8 16.5 L11.5 24 L14.8 22.6 L11.3 15.2 L18 15.2 Z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    const ring = document.createElement('div');
    Object.assign(ring.style, {position: 'fixed', left: '-14px', top: '-14px', width: '28px', height: '28px', borderRadius: '50%',
      border: '3px solid rgba(37,125,224,.85)', opacity: '0', zIndex: '2147483646', pointerEvents: 'none', transform: 'translate(960px,540px) scale(.4)',
      transition: 'opacity .45s ease, transform .45s ease'});
    document.body.append(ring, c);
    const pos = window.__demoPos || {x: 800, y: 450};
    c.style.transform = `translate(${pos.x}px, ${pos.y}px)`;
    addEventListener('mousemove', e => { window.__demoPos = {x: e.clientX, y: e.clientY}; c.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`; }, true);
    addEventListener('mousedown', e => {
      ring.style.transition = 'none'; ring.style.opacity = '1'; ring.style.transform = `translate(${e.clientX}px, ${e.clientY}px) scale(.4)`;
      requestAnimationFrame(() => { ring.style.transition = 'opacity .45s ease, transform .45s ease'; ring.style.opacity = '0'; ring.style.transform = `translate(${e.clientX}px, ${e.clientY}px) scale(1.6)`; });
    }, true);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', add); else add();
})();
"""

TERMINAL_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{margin:0;background:#f3f0e8;display:flex;align-items:center;justify-content:center;height:100vh;font-family:"Segoe UI",sans-serif}
.win{width:1340px;border-radius:12px;overflow:hidden;box-shadow:0 30px 80px -20px rgba(0,0,0,.45);background:#12110f}
.bar{height:44px;background:#1f1d1a;display:flex;align-items:center;padding:0 18px;gap:9px;color:#b4b2ac;font-size:15px}
.dot{width:13px;height:13px;border-radius:50%;background:#3d3a33}
.bar span{margin-left:14px}
pre{margin:0;padding:28px 32px;min-height:360px;color:#efece4;font:21px/1.6 "Cascadia Mono","Consolas",monospace;white-space:pre-wrap;word-break:break-all}
.p{color:#8a857a}.ok{color:#3fcb57}.link{color:#6aabf1}
.cur{display:inline-block;width:12px;height:26px;background:#efece4;vertical-align:-4px;animation:b 1s steps(1) infinite}
@keyframes b{50%{opacity:0}}
</style></head><body><div class="win"><div class="bar"><i class="dot"></i><i class="dot"></i><i class="dot"></i><span>Terminal: D:\\de-Pulse</span></div>
<pre id="t"></pre></div></body></html>"""


class Recorder:
    def __init__(self, page, cdp, frames_dir: Path):
        self.page, self.cdp, self.frames_dir = page, cdp, frames_dir
        self.frames: list[tuple[float, str]] = []
        self.n = 0
        cdp.on("Page.screencastFrame", self._frame)

    def _frame(self, ev):
        self.n += 1
        name = f"f{self.n:06d}.jpg"
        (self.frames_dir / name).write_bytes(base64.b64decode(ev["data"]))
        self.frames.append((ev["metadata"]["timestamp"], name))
        try:
            self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        except Exception:  # noqa: BLE001 - the session may be closing
            pass

    def start(self):
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": W, "maxHeight": H, "everyNthFrame": 1})

    def stop(self):
        self.cdp.send("Page.stopScreencast")


class Demo:
    def __init__(self, page, durations: dict[str, float]):
        self.page = page
        self.dur = durations
        self.timeline: list[dict] = []
        self.x, self.y = 800.0, 450.0

    # -- pacing -------------------------------------------------------------------
    def scene(self, sid: str, actions):
        start = time.time()
        actions()
        target = start + self.dur[sid] + 0.7
        while time.time() < target:
            self.page.wait_for_timeout(50)
        self.timeline.append({"id": sid, "start": start, "end": time.time()})
        print(f"{sid}: {time.time() - start:5.1f} s (narration {self.dur[sid]:.1f} s)", flush=True)

    # -- human-like input ---------------------------------------------------------------
    def move(self, x: float, y: float, ms: int = 650):
        steps = max(12, ms // 16)
        x0, y0 = self.x, self.y
        for i in range(1, steps + 1):
            t = i / steps
            e = 0.5 - 0.5 * math.cos(math.pi * t)          # ease in-out
            self.page.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e)
            self.page.wait_for_timeout(ms / steps)
        self.x, self.y = x, y

    def to(self, locator, dx: float = 0.5, dy: float = 0.5, ms: int = 650):
        locator.scroll_into_view_if_needed()
        b = locator.bounding_box()
        self.move(b["x"] + b["width"] * dx, b["y"] + b["height"] * dy, ms)

    def click(self, locator, **kw):
        self.to(locator, **kw)
        self.page.wait_for_timeout(180)
        self.page.mouse.down()
        self.page.wait_for_timeout(90)
        self.page.mouse.up()
        self.page.wait_for_timeout(250)

    def type(self, text: str, delay: int = 75):
        self.page.keyboard.type(text, delay=delay)

    def wheel(self, dy: int, steps: int = 12, pause: int = 45):
        for _ in range(steps):
            self.page.mouse.wheel(0, dy / steps)
            self.page.wait_for_timeout(pause)

    def pause(self, ms: int):
        self.page.wait_for_timeout(ms)


def start_console(runs: Path) -> tuple[subprocess.Popen, str, list[str]]:
    cmd = [sys.executable, "-u", "-m", "depulse_web", "--port", str(PORT), "--runs-dir", str(runs)]
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = []
    url = None
    deadline = time.time() + 30
    while time.time() < deadline and proc.stdout:
        line = proc.stdout.readline()
        if not line:
            break
        lines.append(line.rstrip("\n"))
        if "?token=" in line:
            url = line.strip()
        if line.startswith("Press Ctrl+C"):
            break
    if not url:
        proc.kill()
        raise SystemExit("console did not start: " + "\n".join(lines))
    time.sleep(1.0)
    return proc, url, lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="media/video")
    a = ap.parse_args()
    out = (ROOT / a.out).resolve()
    frames_dir = out / "frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True)
    runs = out / "demo-runs"
    shutil.rmtree(runs, ignore_errors=True)
    durations = {sid: json.loads((out / "audio" / f"{sid}.json").read_text(encoding="utf-8"))["duration"]
                 for sid, kind, _s, _t in SCENES if kind == "demo"}

    proc, link, console_lines = start_console(runs)
    base = f"http://127.0.0.1:{PORT}"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            ctx = browser.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=DPR, bypass_csp=True,
                                      accept_downloads=False, locale="en-IN", timezone_id="Asia/Kolkata",
                                      color_scheme="light")
            ctx.add_init_script("try { localStorage.setItem('depulse-theme', 'light'); } catch (e) {}")
            ctx.add_init_script(CURSOR_JS)
            page = ctx.new_page()
            cdp = ctx.new_cdp_session(page)
            rec = Recorder(page, cdp, frames_dir)
            page.set_content(TERMINAL_HTML)
            rec.start()
            page.wait_for_timeout(600)
            d = Demo(page, durations)
            P = page.locator

            # d01: start the console (the real command and the real output)
            command = f"python -m depulse_web --port {PORT} --runs-dir media/video/demo-runs"

            def d01():
                page.evaluate("""([cmd, lines]) => new Promise(res => {
                    const t = document.getElementById('t');
                    const esc = s => s.replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
                    let i = 0; t.innerHTML = '<span class="p">PS D:\\\\de-Pulse&gt; </span><span id="c"></span><i class="cur"></i>';
                    const c = document.getElementById('c');
                    const tick = () => {
                      if (i < cmd.length) { c.textContent += cmd[i++]; setTimeout(tick, 45); return; }
                      setTimeout(() => {
                        t.querySelector('.cur').remove();
                        t.innerHTML += '\\n' + lines.map(l => l.includes('?token=') ? '<span class="link">' + esc(l) + '</span>' : esc(l)).join('\\n');
                        res();
                      }, 700);
                    };
                    tick();
                })""", [command, console_lines])
            d.scene("d01", d01)

            def d02():
                page.goto(base + "/#/new")
                P("h1").wait_for()
                d.move(700, 300)
                d.pause(int(durations["d02"] * 1000) - 2600)
                page.goto(link)
                P("text=Pick records").wait_for()
            d.scene("d02", d02)

            def d03():
                d.click(P("button.source").first)
                d.pause(900)
                d.click(P("input[aria-label='Secret key']"))
                d.type(DEMO_KEY, delay=90)
                d.pause(500)
                d.click(P("button[title='Show or hide']"))
                d.pause(1200)
                d.to(P("button", has_text="Make one"))
                d.pause(1800)
                d.to(P(".card").nth(1), 0.5, 0.35, ms=900)
            d.scene("d03", d03)

            def d04():
                d.click(P("button.btn.primary.lg"))
                P(".stepper").wait_for()
                d.move(1100, 420, ms=1200)
            d.scene("d04", d04)

            def d05():
                P(".kpis").wait_for(timeout=60000)
                for k in range(4):
                    d.to(P(".kpi").nth(k), 0.45, 0.55, ms=700)
                    d.pause(1400)
                d.to(P(".callout").first, 0.3, 0.5, ms=800)
            d.scene("d05", d05)

            def d06():
                d.wheel(360)
                for k in range(3):
                    d.to(P(".bar-row").nth(k), 0.55, 0.5, ms=600)
                    d.pause(1500)
                d.to(P(".reasons li").first, 0.4, 0.5, ms=900)
                d.pause(1200)
                d.to(P(".reasons li").nth(1), 0.4, 0.5, ms=500)
            d.scene("d06", d06)

            def d07():
                page.mouse.wheel(0, -2000)
                d.click(P("nav.tabs a", has_text="Files"))
                d.click(P(".toolbar input[type=search]"))
                d.type("jeevanjyoti_ds", delay=85)
                d.pause(700)
                d.click(P("tbody tr.click").first, dx=0.2)
                P(".pane .code").first.wait_for()
                d.pause(800)
                spans = P(".pane").first.locator(".del")
                for k in (0, 2, 5, 8):
                    if spans.count() > k:
                        d.to(spans.nth(k), ms=600)
                        d.pause(900)
                rs = P(".pane").nth(1).locator(".ins")
                for k in (0, 2, 5):
                    if rs.count() > k:
                        d.to(rs.nth(k), ms=700)
                        d.pause(900)
                d.to(P(".pane").nth(1).locator(".code"), 0.5, 0.6, ms=500)
                d.wheel(260, steps=10, pause=80)
            d.scene("d07", d07)

            def d08():
                page.mouse.wheel(0, -2000)
                d.click(P("nav.tabs a", has_text="Patients"))
                P(".pat-item").first.wait_for()
                d.to(P(".pat-item").first, 0.3, 0.4)
                d.pause(1200)
                d.to(P(".timeline li").first, 0.4, 0.5, ms=800)
                d.pause(600)
                d.to(P(".pat .card").nth(1), 0.5, 0.75, ms=500)
                d.wheel(500, steps=14, pause=90)
                d.pause(600)
                d.to(P(".callout").first, 0.6, 0.5, ms=900)
            d.scene("d08", d08)

            def d09():
                page.mouse.wheel(0, -2000)
                d.click(P("nav.tabs a", has_text="Privacy check"))
                P(".kpi").first.wait_for()
                for k in range(4):
                    d.to(P(".kpi").nth(k), 0.45, 0.55, ms=650)
                    d.pause(1100)
            d.scene("d09", d09)

            def d10():
                d.to(P(".pair-row").first, 0.5, 0.5, ms=600)
                P(".pair-row").first.scroll_into_view_if_needed()
                d.wheel(250)
                for k in range(5):
                    d.to(P(".pair-row").nth(k).locator(".pair-bar").nth(0), 0.4, 0.5, ms=450)
                    d.pause(700)
                    d.to(P(".pair-row").nth(k).locator(".pair-bar").nth(1), 0.15, 0.5, ms=300)
                    d.pause(700)
                d.to(P(".kpi", has_text="Overall risk"), 0.4, 0.5, ms=800)
            d.scene("d10", d10)

            def d11():
                d.click(P("nav.nav a", has_text="New run"))
                d.click(P("button.source").nth(1))
                d.pause(500)
                d.to(P("button", has_text="ZIP"))
                d.pause(300)
                P("input[type=file][accept*='.zip']").set_input_files(str(ROOT / "samples" / "upload_demo.zip"))
                d.pause(1200)
                d.to(P(".picked"), 0.3, 0.5, ms=700)
                d.pause(900)
                d.to(P("input[aria-label='Secret key']"), 0.6, 0.5, ms=700)
                d.pause(900)
                d.click(P("button.btn.primary.lg"))
            d.scene("d11", d11)

            def d12():
                P(".kpis").wait_for(timeout=60000)
                d.to(P(".kpi").nth(0), 0.4, 0.55)
                d.pause(900)
                d.to(P(".kpi").nth(1), 0.4, 0.55)
                d.pause(900)
                d.click(P("nav.tabs a", has_text="Files"))
                d.click(P("tbody tr.click", has_text="nursing_note_hi"), dx=0.2)
                P(".pane .code").first.wait_for()
                spans = P(".pane").first.locator(".del")
                for k in range(min(spans.count(), 5)):
                    d.to(spans.nth(k), ms=550)
                    d.pause(700)
                rs = P(".pane").nth(1).locator(".ins")
                for k in range(min(rs.count(), 4)):
                    d.to(rs.nth(k), ms=550)
                    d.pause(600)
            d.scene("d12", d12)

            def d13():
                d.click(P("nav.tabs a", has_text="Patients"))
                P(".timeline li").first.wait_for()
                for k in range(4):
                    d.to(P(".timeline li").nth(k), 0.35, 0.5, ms=550)
                    d.pause(800)
            d.scene("d13", d13)

            def d14():
                btn = P("button[title='Keep only the clean files on this computer']")
                d.click(btn)
                d.pause(1300)
                d.click(btn)
                P(".pill", has_text="Originals deleted").wait_for()
                d.pause(1200)
                d.click(P("nav.tabs a", has_text="Files"))
                d.click(P("tbody tr.click").nth(3), dx=0.2)
                P(".pane").first.wait_for()
                d.to(P(".pane").first, 0.5, 0.4, ms=700)
                d.pause(1500)
                d.click(P("nav.tabs a", has_text="Report"))
                d.pause(600)
                d.to(P("dl.kv"), 0.3, 0.5, ms=700)
                d.pause(1200)
                d.to(P("a.btn.primary", has_text="Download clean files").first, ms=800)
            d.scene("d14", d14)

            def d15():
                d.click(P("nav.nav a", has_text="Privacy policy"))
                P(".reasons li").first.wait_for()
                for k in range(1, 7):
                    d.to(P(".reasons li").nth(k), 0.3, 0.5, ms=450)
                    d.pause(700)
                d.wheel(300)
            d.scene("d15", d15)

            def d16():
                d.click(P("nav.nav a", has_text="How it works"))
                d.pause(700)
                d.to(P(".card", has_text="Built to be safe"), 0.3, 0.6, ms=900)
                d.wheel(400)
                d.pause(500)
                for k in range(6):
                    d.to(P(".card", has_text="Built to be safe").locator("li").nth(k), 0.2, 0.5, ms=400)
                    d.pause(500)
            d.scene("d16", d16)

            page.wait_for_timeout(500)
            rec.stop()
            page.wait_for_timeout(300)
            ctx.close()
            browser.close()
        (out / "frames.json").write_text(json.dumps(rec.frames), encoding="utf-8")
        (out / "timeline.json").write_text(json.dumps(d.timeline, indent=1), encoding="utf-8")
        print(f"{len(rec.frames)} frames")
    finally:
        proc.terminate()


if __name__ == "__main__":
    main()
