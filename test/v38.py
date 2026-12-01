"""VELA v38 (draft): new pages appear at their target scroll with a short slide, no visible scroll-up."""
import functools, http.server, json, os, socketserver, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", ROOT / "drafts"))
SHOTS.mkdir(parents=True, exist_ok=True)
fails = []
MEASURE = {}

def check(ok, label, detail=""):
    print(("ok  " if ok else "FAIL"), label, "" if ok else detail)
    if not ok:
        fails.append(label + ((" " + str(detail)) if detail else ""))

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 62px !important; --safe-bottom: 34px !important; }"


def scroll_top(page):
    return page.evaluate("() => (document.getElementById('content') || {}).scrollTop || 0")


def set_scroll(page, y):
    return page.evaluate("""(y) => {
      const c = document.getElementById('content');
      if (!c) return 0;
      c.scrollTop = y;
      return c.scrollTop;
    }""", y)


def content_max_scroll(page):
    return page.evaluate("""() => {
      const c = document.getElementById('content');
      return c ? Math.max(0, c.scrollHeight - c.clientHeight) : 0;
    }""")


def start_trace(page):
    page.evaluate("""() => {
      window.__navTrace = [];
      window.__navTraceOn = true;
      const tick = (t) => {
        if (!window.__navTraceOn) return;
        const c = document.getElementById('content');
        window.__navTrace.push({
          t,
          y: c ? c.scrollTop : null,
          view: window.VELA_APP && window.VELA_APP.view,
          ghost: !!document.querySelector('.page-ghost')
        });
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }""")


def stop_trace(page):
    return page.evaluate("() => { window.__navTraceOn = false; return window.__navTrace || []; }")


def analyze_after_view(samples, target_view, expect_y, tol=2):
    """Once view switches to target_view, scrollTop must stay at expect_y (no animated interpolation)."""
    started = False
    ys = []
    for s in samples:
        if s.get("view") == target_view:
            started = True
        if started and s.get("y") is not None:
            ys.append(s["y"])
    if not ys:
        return {"ok": False, "reason": "no samples after view=" + target_view, "ys": []}
    off = [y for y in ys if abs(y - expect_y) > tol]
    # An animated scroll would produce a monotonic run of intermediate values
    intermediates = [y for y in ys if min(expect_y, ys[0]) < y < max(expect_y, ys[0]) and abs(y - expect_y) > tol and abs(y - ys[0]) > tol]
    # If first sample is already at expect_y and stays there, perfect.
    first_off = next((i for i, y in enumerate(ys) if abs(y - expect_y) <= tol), None)
    jumped_then_animated = first_off is not None and any(abs(y - expect_y) > tol for y in ys[first_off + 1:])
    ok = (not off) or (first_off == 0 and not jumped_then_animated and not intermediates)
    # Stricter: after the first on-target sample, never leave it; and there should be
    # no long interpolation from a far scroll toward 0/target on this view.
    ok = first_off is not None and not any(abs(y - expect_y) > tol for y in ys[first_off:])
    # Also flag if many frames on the new view are far from the target (visible scroll-up)
    far = sum(1 for y in ys if abs(y - expect_y) > 16)
    if far >= 3:
        ok = False
    return {
        "ok": ok,
        "n": len(ys),
        "first": round(ys[0], 1),
        "last": round(ys[-1], 1),
        "min": round(min(ys), 1),
        "max": round(max(ys), 1),
        "far_frames": far,
        "ys_head": [round(y, 1) for y in ys[:12]],
    }


def boot(page):
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.reload(wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')


def run(p, w, h, tag, shots=False):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": w, "height": h}, screen={"width": w, "height": h},
                      device_scale_factor=3, is_mobile=True, has_touch=True, user_agent=UA)
    page = c.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    boot(page)

    ver = page.evaluate("() => window.VELA_APP && window.VELA_APP.version")
    check(ver == "38", f"[{tag}] app version 38", ver)
    sw = Path(ROOT / "sw.js").read_text()
    check('const CACHE = "vela-v38"' in sw, f"[{tag}] service worker cache is vela-v38")

    max_y = content_max_scroll(page)
    check(max_y >= 80, f"[{tag}] Home can scroll", f"max={max_y}")
    home_y = set_scroll(page, min(280, max_y))
    page.wait_for_timeout(60)
    MEASURE[f"{tag}.home_scrolled"] = home_y
    if shots:
        page.screenshot(path=str(SHOTS / "v38-scrolled-home.png"))

    tile = page.locator('[data-testid^="workout-tile-"]').first
    check(tile.count() > 0, f"[{tag}] a workout tile is on Home")
    # Click in-page so Playwright does not scroll the tile into view first
    # (that would change the scroll we just set and make the restore look wrong).
    home_y = scroll_top(page)
    MEASURE[f"{tag}.home_scrolled"] = home_y

    start_trace(page)
    page.evaluate("""() => {
      const t = document.querySelector('[data-testid^="workout-tile-"]');
      if (t) t.click();
    }""")
    page.wait_for_selector('[data-testid="exercise-stack"]')
    page.wait_for_timeout(400)
    samples_open = stop_trace(page)
    open_y = scroll_top(page)
    view = page.evaluate("() => window.VELA_APP.view")
    stats_open = analyze_after_view(samples_open, "workout", 0)
    MEASURE[f"{tag}.open_workout"] = {"scrollTop": open_y, "view": view, **stats_open}
    check(view == "workout", f"[{tag}] opened a workout", view)
    check(open_y <= 2, f"[{tag}] workout opens already at the top", f"scrollTop={open_y}")
    check(stats_open["ok"], f"[{tag}] no animated scroll-up when opening a workout", stats_open)
    if shots:
        page.screenshot(path=str(SHOTS / "v38-workout-at-top.png"))

    # Back restores Home scroll, without animating from 0 up to home_y
    start_trace(page)
    page.locator('[data-action="back"]').tap()
    page.wait_for_selector('[data-testid="tab-home"]')
    page.wait_for_timeout(400)
    samples_back = stop_trace(page)
    back_view = page.evaluate("() => window.VELA_APP.view")
    back_y = scroll_top(page)
    stats_back = analyze_after_view(samples_back, "home", home_y)
    MEASURE[f"{tag}.back_home"] = {"scrollTop": back_y, "want": home_y, "view": back_view, **stats_back}
    check(back_view == "home", f"[{tag}] back returns to Home", back_view)
    check(abs(back_y - home_y) <= 2, f"[{tag}] back restores Home scroll", f"want={home_y} got={back_y}")
    check(stats_back["ok"], f"[{tag}] no animated scroll when restoring Home", stats_back)
    if shots:
        page.screenshot(path=str(SHOTS / "v38-home-restored.png"))

    # Program → week: new page at top; back restores Program scroll
    page.locator('[data-testid="tab-program"]').tap()
    page.wait_for_timeout(400)
    check(page.evaluate("() => window.VELA_APP.view") == "program", f"[{tag}] Program tab opens")
    prog_max = content_max_scroll(page)
    prog_y = set_scroll(page, min(220, prog_max) if prog_max >= 40 else prog_max)
    page.wait_for_timeout(40)
    MEASURE[f"{tag}.program_scrolled"] = prog_y
    week = page.locator('[data-testid="week-card-1"]')
    if week.count() == 0:
        week = page.locator('[data-action="open-week"]').first
    start_trace(page)
    page.evaluate("""() => {
      const t = document.querySelector('[data-testid="week-card-1"]')
        || document.querySelector('[data-action="open-week"]');
      if (t) t.click();
    }""")
    page.wait_for_timeout(450)
    samples_week = stop_trace(page)
    week_view = page.evaluate("() => window.VELA_APP.view")
    week_y = scroll_top(page)
    stats_week = analyze_after_view(samples_week, "program-week", 0)
    MEASURE[f"{tag}.open_week"] = {"scrollTop": week_y, "view": week_view, **stats_week}
    check(week_view == "program-week", f"[{tag}] opened a program week", week_view)
    check(week_y <= 2, f"[{tag}] week opens already at the top", f"scrollTop={week_y}")
    check(stats_week["ok"], f"[{tag}] no animated scroll-up when opening a week", stats_week)

    start_trace(page)
    page.locator('[data-action="program-back"]').tap()
    page.wait_for_timeout(400)
    samples_pback = stop_trace(page)
    pback_view = page.evaluate("() => window.VELA_APP.view")
    pback_y = scroll_top(page)
    stats_pback = analyze_after_view(samples_pback, "program", prog_y)
    MEASURE[f"{tag}.back_program"] = {"scrollTop": pback_y, "want": prog_y, "view": pback_view, **stats_pback}
    check(pback_view == "program", f"[{tag}] back returns to Program", pback_view)
    check(abs(pback_y - prog_y) <= 2, f"[{tag}] back restores Program scroll", f"want={prog_y} got={pback_y}")
    check(stats_pback["ok"], f"[{tag}] no animated scroll when restoring Program", stats_pback)

    # v37 swipe behaviour still holds: cancelled swipe keeps Program scroll
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.72
    sy = box["y"] + box["height"] * 0.45
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx - 40, sy)
    page.mouse.up()
    page.wait_for_timeout(350)
    swipe_y = scroll_top(page)
    swipe_view = page.evaluate("() => window.VELA_APP.view")
    MEASURE[f"{tag}.cancelled_swipe"] = swipe_y
    check(swipe_view == "program", f"[{tag}] short swipe stays on Program", swipe_view)
    check(abs(swipe_y - prog_y) <= 2, f"[{tag}] short swipe keeps Program scroll", f"want={prog_y} got={swipe_y}")

    check(not errors, f"[{tag}] no page errors", errors)
    b.close()


with sync_playwright() as p:
    run(p, 390, 844, "390", shots=True)
httpd.shutdown()
out = SHOTS / "v38-nav-measure.json"
out.write_text(json.dumps(MEASURE, indent=2))
print("MEASURE", json.dumps(MEASURE, indent=2))
print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
