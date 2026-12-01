"""Measure tab-swipe frame timing (Playwright, CPU 4x). Prints JSON summary."""
import functools, http.server, json, os, socketserver, statistics, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
OUT = Path(os.environ.get("PERF_OUT", ROOT / "drafts" / "swipe-perf.json"))
RUNS = int(os.environ.get("PERF_RUNS", "4"))
LABEL = os.environ.get("PERF_LABEL", "measure")

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"

FRAME_HOOK = """() => {
  window.__swipePerf = { frames: [], long: [], marks: {} };
  try {
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) {
        window.__swipePerf.long.push({ dur: e.duration, start: e.startTime, name: e.name || 'longtask' });
      }
    }).observe({ type: 'longtask', buffered: true });
  } catch (err) {}
  let last = 0, on = false;
  function loop(t) {
    if (!on) return;
    if (last) window.__swipePerf.frames.push(t - last);
    last = t;
    requestAnimationFrame(loop);
  }
  window.__swipePerfStart = (phase) => {
    window.__swipePerf.marks[phase + 'Start'] = performance.now();
    window.__swipePerf.frames = [];
    last = 0;
    on = true;
    requestAnimationFrame(loop);
  };
  window.__swipePerfStop = (phase) => {
    on = false;
    window.__swipePerf.marks[phase + 'End'] = performance.now();
    const frames = window.__swipePerf.frames.slice();
    return {
      frames,
      long: window.__swipePerf.long.slice(),
      marks: Object.assign({}, window.__swipePerf.marks),
    };
  };
}"""

SETTLED = """() => {
  const view = window.VELA_APP && window.VELA_APP.view;
  const track = document.querySelector('.tab-swipe-track');
  const c = document.getElementById('content');
  const cs = c ? getComputedStyle(c).transform : '';
  const ts = track ? getComputedStyle(track).transform : 'none';
  const moving = (cs && cs !== 'none') || (track && ts && ts !== 'none');
  return { view, moving: !!moving, hasTrack: !!track };
}"""


def stats(frames):
    if not frames:
        return {"n": 0, "mean": None, "p95": None, "max": None, "over16": 0, "over33": 0, "over16_pct": 0, "over33_pct": 0}
    s = sorted(frames)
    n = len(s)
    p95 = s[min(n - 1, int(round(0.95 * (n - 1))))]
    over16 = sum(1 for x in s if x > 16.7)
    over33 = sum(1 for x in s if x > 33.3)
    return {
        "n": n,
        "mean": round(statistics.fmean(s), 2),
        "p95": round(p95, 2),
        "max": round(max(s), 2),
        "over16": over16,
        "over33": over33,
        "over16_pct": round(100 * over16 / n, 1),
        "over33_pct": round(100 * over33 / n, 1),
    }


def long_stats(entries, t0, t1):
    items = [e for e in entries if e["start"] + e["dur"] >= t0 and e["start"] <= t1]
    total = sum(e["dur"] for e in items)
    longest = max((e["dur"] for e in items), default=0)
    return {"count": len(items), "total_ms": round(total, 1), "longest_ms": round(longest, 1)}


def one_run(p, run_i):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--disable-dev-shm-usage"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844},
                      device_scale_factor=3, is_mobile=True, has_touch=True, user_agent=UA)
    page = c.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
        page.reload(wait_until="networkidle")
    # land on Home
    page.evaluate("() => { if (window.VELA_APP) { window.VELA_APP.switchTab && null; } }")
    if page.evaluate("() => window.VELA_APP && window.VELA_APP.view") != "home":
        page.locator('[data-testid="tab-home"]').tap()
        page.wait_for_timeout(300)
    page.wait_for_selector("#content")
    page.wait_for_timeout(200)

    client = page.context.new_cdp_session(page)
    client.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    client.send("Performance.enable")
    page.evaluate(FRAME_HOOK)

    def metrics():
        raw = client.send("Performance.getMetrics")["metrics"]
        return {x["name"]: x["value"] for x in raw}

    def delta(a, b):
        keys = ("LayoutCount", "RecalcStyleCount", "LayoutDuration", "RecalcStyleDuration",
                "ScriptDuration", "TaskDuration", "TaskCount")
        out = {}
        for k in keys:
            if k in b or k in a:
                av, bv = a.get(k, 0) or 0, b.get(k, 0) or 0
                out[k] = round(bv - av, 4) if "Duration" in k else int(bv - av)
        return out

    ver = page.evaluate("() => window.VELA_APP && window.VELA_APP.version")
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.78
    sy = box["y"] + box["height"] * 0.5
    dx = -200

    # --- drag phase ---
    page.evaluate("() => window.__swipePerfStart('drag')")
    m0 = metrics()
    page.mouse.move(sx, sy)
    page.mouse.down()
    steps = 40
    for i in range(1, steps + 1):
        page.mouse.move(sx + dx * i / steps, sy)
        # tiny yield so rAF can run under throttle
        page.wait_for_timeout(8)
    m1 = metrics()
    drag = page.evaluate("() => window.__swipePerfStop('drag')")
    drag_metrics = delta(m0, m1)

    # --- commit phase ---
    page.evaluate("() => { window.__swipePerf.long = []; window.__swipePerfStart('commit'); }")
    m2 = metrics()
    t_up = time.perf_counter()
    page.mouse.up()
    # poll until Program is showing and swipe track is gone / transform cleared
    settled_ms = None
    deadline = time.perf_counter() + 3.0
    while time.perf_counter() < deadline:
        st = page.evaluate(SETTLED)
        if st.get("view") == "program" and not st.get("hasTrack") and not st.get("moving"):
            settled_ms = (time.perf_counter() - t_up) * 1000
            break
        page.wait_for_timeout(16)
    if settled_ms is None:
        st = page.evaluate(SETTLED)
        settled_ms = (time.perf_counter() - t_up) * 1000
    m3 = metrics()
    commit = page.evaluate("() => window.__swipePerfStop('commit')")
    commit_metrics = delta(m2, m3)

    # include a short tail so late long tasks are recorded
    page.wait_for_timeout(80)

    b.close()

    drag_frames = drag.get("frames") or []
    commit_frames = commit.get("frames") or []
    # long tasks: use marks to window
    marks = commit.get("marks") or {}
    # drag long tasks from drag payload; commit long tasks after reset
    return {
        "run": run_i,
        "version": ver,
        "errors": errors,
        "view_after": st.get("view"),
        "settled_ms": round(settled_ms, 1),
        "drag": stats(drag_frames),
        "commit_frames": stats(commit_frames),
        "drag_long": long_stats(drag.get("long") or [], 0, 1e12),
        "commit_long": long_stats(commit.get("long") or [], 0, 1e12),
        "drag_metrics": drag_metrics,
        "commit_metrics": commit_metrics,
    }


def median_key(runs, path):
    vals = []
    for r in runs:
        cur = r
        for p in path:
            cur = cur[p]
        if cur is not None:
            vals.append(cur)
    if not vals:
        return None
    return round(statistics.median(vals), 2)


with sync_playwright() as p:
    runs = []
    for i in range(1, RUNS + 1):
        rec = one_run(p, i)
        runs.append(rec)
        print(json.dumps(rec, indent=2))

    summary = {
        "label": LABEL,
        "runs": RUNS,
        "version": runs[0]["version"] if runs else None,
        "median_drag_mean_frame_ms": median_key(runs, ["drag", "mean"]),
        "median_drag_p95_frame_ms": median_key(runs, ["drag", "p95"]),
        "median_drag_max_frame_ms": median_key(runs, ["drag", "max"]),
        "median_drag_over16_pct": median_key(runs, ["drag", "over16_pct"]),
        "median_drag_over33_pct": median_key(runs, ["drag", "over33_pct"]),
        "median_settled_ms": median_key(runs, ["settled_ms"]),
        "median_commit_max_frame_ms": median_key(runs, ["commit_frames", "max"]),
        "median_commit_long_total_ms": median_key(runs, ["commit_long", "total_ms"]),
        "median_commit_long_longest_ms": median_key(runs, ["commit_long", "longest_ms"]),
        "median_drag_long_total_ms": median_key(runs, ["drag_long", "total_ms"]),
        "median_drag_layout_count": median_key(runs, ["drag_metrics", "LayoutCount"]),
        "median_drag_recalc_count": median_key(runs, ["drag_metrics", "RecalcStyleCount"]),
        "median_drag_layout_ms": median_key(runs, ["drag_metrics", "LayoutDuration"]),
        "median_drag_recalc_ms": median_key(runs, ["drag_metrics", "RecalcStyleDuration"]),
        "median_commit_layout_count": median_key(runs, ["commit_metrics", "LayoutCount"]),
        "median_commit_recalc_count": median_key(runs, ["commit_metrics", "RecalcStyleCount"]),
        "median_commit_layout_ms": median_key(runs, ["commit_metrics", "LayoutDuration"]),
        "all": runs,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2))
    print("SUMMARY", json.dumps({k: v for k, v in summary.items() if k != "all"}, indent=2))
    print("wrote", OUT)

httpd.shutdown()
