"""Frame-by-frame x-trace of the tab indicator during a scripted Home→Program swipe."""
import functools, http.server, json, os, socketserver, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
OUT = Path(os.environ.get("TRACE_OUT", ROOT / "drafts" / "indicator-trace.json"))
LABEL = os.environ.get("TRACE_LABEL", "measure")

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"

HOOK = """() => {
  const samples = [];
  let on = false, raf = 0, phase = 'idle';
  function tick(t) {
    if (!on) return;
    const el = document.querySelector('[data-testid="tab-indicator"], .tab-indicator');
    let x = null, w = null, src = null;
    if (el) {
      const r = el.getBoundingClientRect();
      x = r.x;
      w = r.width;
      src = el.isConnected ? 'dom' : 'detached';
    }
    const view = window.VELA_APP && window.VELA_APP.view;
    samples.push({ t, phase, x, w, view, src });
    raf = requestAnimationFrame(tick);
  }
  window.__indTraceStart = (p) => {
    phase = p || 'drag';
    if (!on) {
      on = true;
      samples.length = 0;
      raf = requestAnimationFrame(tick);
    } else {
      phase = p || phase;
    }
  };
  window.__indTracePhase = (p) => { phase = p; };
  window.__indTraceStop = () => {
    on = false;
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    return samples.slice();
  };
}"""


def analyze(samples, direction=1):
    """direction=1 means x should increase (Home→Program)."""
    pts = [(s["t"], s["x"], s.get("phase"), s.get("view")) for s in samples if s.get("x") is not None]
    if len(pts) < 2:
        return {"n": len(pts), "error": "not enough samples"}
    xs = [p[1] for p in pts]
    deltas = [xs[i] - xs[i - 1] for i in range(1, len(xs))]
    # A reversal is a move against the overall swipe direction, ignoring tiny jitter
    eps = 0.5  # px
    reversals = []
    for i, d in enumerate(deltas):
        against = d * direction < -eps
        if against:
            reversals.append({
                "i": i + 1,
                "dx": round(d, 2),
                "x": round(xs[i + 1], 2),
                "prev": round(xs[i], 2),
                "phase": pts[i + 1][2],
                "view": pts[i + 1][3],
                "t": round(pts[i + 1][0] - pts[0][0], 1),
            })
    jumps = []
    for i, d in enumerate(deltas):
        if abs(d) > 8:
            jumps.append({
                "i": i + 1,
                "dx": round(d, 2),
                "x": round(xs[i + 1], 2),
                "prev": round(xs[i], 2),
                "phase": pts[i + 1][2],
                "t": round(pts[i + 1][0] - pts[0][0], 1),
            })
    # Phase slices
    by_phase = {}
    for p in pts:
        by_phase.setdefault(p[2], []).append(p[1])

    def span(arr):
        if not arr:
            return None
        return {"n": len(arr), "start": round(arr[0], 2), "end": round(arr[-1], 2),
                "min": round(min(arr), 2), "max": round(max(arr), 2),
                "range": round(max(arr) - min(arr), 2)}

    return {
        "n": len(pts),
        "start_x": round(xs[0], 2),
        "end_x": round(xs[-1], 2),
        "min_x": round(min(xs), 2),
        "max_x": round(max(xs), 2),
        "net": round(xs[-1] - xs[0], 2),
        "reversal_count": len(reversals),
        "reversals": reversals[:20],
        "jump_count": len(jumps),
        "jumps": jumps[:20],
        "max_backward_px": round(min([0] + [d * direction for d in deltas if d * direction < 0]), 2) * -1 if direction else 0,
        "phases": {k: span(v) for k, v in by_phase.items()},
    }


with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--disable-dev-shm-usage"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844},
                      device_scale_factor=3, is_mobile=True, has_touch=True, user_agent=UA)
    page = c.new_page()
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.reload(wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.wait_for_selector('[data-testid="tab-home"]')
    if page.evaluate("() => window.VELA_APP && window.VELA_APP.view") != "home":
        page.locator('[data-testid="tab-home"]').tap()
        page.wait_for_timeout(300)
    page.wait_for_selector('[data-testid="tab-indicator"]')
    page.wait_for_timeout(200)
    ver = page.evaluate("() => window.VELA_APP && window.VELA_APP.version")
    page.evaluate(HOOK)

    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.78
    sy = box["y"] + box["height"] * 0.5
    dx = -200

    page.evaluate("() => window.__indTraceStart('drag')")
    page.mouse.move(sx, sy)
    page.mouse.down()
    steps = 40
    for i in range(1, steps + 1):
        page.mouse.move(sx + dx * i / steps, sy)
        page.wait_for_timeout(8)
    page.evaluate("() => window.__indTracePhase('commit')")
    page.mouse.up()
    # wait until program is up and indicator has had time to settle / bounce
    deadline = time.perf_counter() + 1.2
    while time.perf_counter() < deadline:
        if page.evaluate("() => window.VELA_APP && window.VELA_APP.view") == "program":
            page.wait_for_timeout(350)
            break
        page.wait_for_timeout(16)
    samples = page.evaluate("() => window.__indTraceStop()")
    view = page.evaluate("() => window.VELA_APP && window.VELA_APP.view")
    b.close()

    # Home→Program: indicator should move right, direction +1
    summary = analyze(samples, direction=1)
    out = {"label": LABEL, "version": ver, "view_after": view, "analysis": summary, "samples": samples}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "samples"}, indent=2))
    print("samples", len(samples), "wrote", OUT)

httpd.shutdown()
