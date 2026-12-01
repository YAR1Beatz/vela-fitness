"""VELA v36 (draft): tab indicator follows the finger without bouncing."""
import functools, http.server, os, socketserver, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", ROOT / "drafts"))
SHOTS.mkdir(parents=True, exist_ok=True)
fails = []

def check(ok, label, detail=""):
    print(("ok  " if ok else "FAIL"), label, "" if ok else detail)
    if not ok:
        fails.append(label)

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 62px !important; --safe-bottom: 34px !important; }"

SEED_MAXOT = """() => {
  const D = window.VELA_DATA;
  D.switchProgram('max-ot');
  D.saveNow();
  return D.get().programId;
}"""


def open_chest_and_rest(page):
    page.evaluate(SEED_MAXOT)
    page.evaluate("() => { window.VELA_APP.render(); }")
    page.wait_for_selector('[data-testid="workout-tile-maxot-chest"]')
    page.locator('[data-testid="workout-tile-maxot-chest"]').tap()
    page.wait_for_selector('[data-testid="exercise-stack"]')
    page.locator('[data-testid="set-chip-0-0"]').tap()
    page.wait_for_selector('[data-testid="sets-tracking"]')
    page.locator('[data-testid="reps-input"]').fill("5")
    page.locator('[data-testid="weight-input"]').fill("70")
    page.locator('[data-testid="track-reps"]').tap()
    page.wait_for_selector('[data-testid="rest-timer"]')


def swipe_from(page, start_x, start_y, dx, dy=0, steps=12, hold=False):
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(start_x + dx * i / steps, start_y + dy * i / steps)
    if hold:
        return
    page.mouse.up()


def run(p, w, h, tag, shots=False):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": w, "height": h}, screen={"width": w, "height": h},
                      device_scale_factor=3, is_mobile=True, has_touch=True, user_agent=UA)
    page = c.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""(() => { const real = Date.now.bind(Date);
        const get = () => Number(sessionStorage.getItem('__off') || 0);
        Object.defineProperty(window, '__off', { get, set: (v) => sessionStorage.setItem('__off', String(v)) });
        Date.now = () => real() + get(); })()""")
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.reload(wait_until="networkidle")
    page.add_style_tag(content=INSETS)

    ver = page.evaluate("() => window.VELA_APP && window.VELA_APP.version")
    check(ver == "36", f"[{tag}] app version 36", ver)
    sw = Path(ROOT / "sw.js").read_text()
    check('const CACHE = "vela-v36"' in sw, f"[{tag}] service worker cache is vela-v36")

    # --- Rest timer: full sheet, minimize, scroll, keep time ---
    open_chest_and_rest(page)
    rest = page.locator('[data-testid="rest-timer"]')
    check(rest.count() == 1, f"[{tag}] rest sheet opens after tracking a set")
    check(rest.get_attribute("data-rest-minimized") in (None, "false"), f"[{tag}] rest starts expanded")
    check(page.locator(".rest-sheet").is_visible(), f"[{tag}] full rest sheet is visible")
    check(page.locator('[data-testid="rest-handle"]').count() == 1, f"[{tag}] rest handle is present")
    clock = page.locator("[data-rest-clock]").inner_text()
    check(":" in clock, f"[{tag}] rest clock shows mm:ss", clock)
    if shots:
        page.screenshot(path=str(SHOTS / "rest-sheet-full.png"))

    # Flat bench is covered by the sheet while expanded
    bench = page.locator("text=Flat Barbell Bench Press")
    check(bench.count() >= 1, f"[{tag}] Flat Barbell Bench Press is in the list")

    # Tap handle to minimize
    page.locator('[data-testid="rest-handle"]').tap()
    page.wait_for_timeout(200)
    check(rest.get_attribute("data-rest-minimized") == "true", f"[{tag}] tapping the handle minimizes the rest sheet")
    check(page.locator('[data-testid="rest-mini"]').is_visible(), f"[{tag}] compact rest bar is visible")
    check(not page.locator(".rest-sheet").is_visible(), f"[{tag}] full rest sheet hides when minimized")

    # List is usable: scroll so Flat Bench is in view
    bench.scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    check(bench.is_visible(), f"[{tag}] can scroll the list and see Flat Barbell Bench Press with timer minimized")
    # Mini still shows clock, ring, skip, +15
    mini = page.locator('[data-testid="rest-mini"]')
    check(page.locator("[data-rest-clock-mini]").count() == 1, f"[{tag}] mini bar shows remaining time")
    check(page.locator("[data-ring-mini] svg").count() == 1, f"[{tag}] mini bar shows a progress ring")
    check(mini.locator('[data-action="add-rest"]').is_visible(), f"[{tag}] mini bar has +15s")
    check(mini.locator('[data-action="skip-rest"]').is_visible(), f"[{tag}] mini bar has skip")
    if shots:
        page.evaluate("() => { window.__off += 8000; document.dispatchEvent(new Event('visibilitychange')); }")
        page.wait_for_timeout(80)
        page.screenshot(path=str(SHOTS / "rest-timer-minimized.png"))

    # +15s while minimized (timestamp-based)
    before_total = page.evaluate("() => JSON.parse(localStorage.getItem('vela-rest-v1')).total")
    before_end = page.evaluate("() => JSON.parse(localStorage.getItem('vela-rest-v1')).endsAt")
    mini.locator('[data-action="add-rest"]').tap()
    page.wait_for_timeout(100)
    after = page.evaluate("() => JSON.parse(localStorage.getItem('vela-rest-v1'))")
    check(after and after.get("total") == before_total + 15, f"[{tag}] +15s while minimized extends total", after)
    check(after and after.get("endsAt") >= before_end + 14000, f"[{tag}] +15s while minimized extends endsAt", after)

    # Timestamp catch-up while minimized (v20 behaviour still holds)
    jumped = page.evaluate("""() => { window.__off += 20000;
        document.dispatchEvent(new Event('visibilitychange'));
        return document.querySelector('[data-rest-clock]').textContent; }""")
    check(jumped is not None and jumped != clock, f"[{tag}] minimized rest stays timestamp-based after a time jump", (clock, jumped))
    mini_clock = page.locator("[data-rest-clock-mini]").inner_text()
    check(mini_clock == jumped, f"[{tag}] mini clock matches the full clock after jump", (mini_clock, jumped))

    # Tap bar (not a button) expands
    page.locator("[data-rest-clock-mini]").tap()
    page.wait_for_timeout(200)
    check(rest.get_attribute("data-rest-minimized") in (None, "false"), f"[{tag}] tapping the mini bar expands the sheet")
    check(page.locator(".rest-sheet").is_visible(), f"[{tag}] full rest sheet is visible again")

    # Auto-minimize when scrolling the workout list
    page.evaluate("() => document.getElementById('content').scrollBy(0, 80)")
    page.wait_for_timeout(200)
    check(rest.get_attribute("data-rest-minimized") == "true", f"[{tag}] scrolling the workout list auto-minimizes the rest sheet")

    # End alert / done state still fires while minimized
    done = page.evaluate("""() => { window.__off += 300000;
        document.dispatchEvent(new Event('visibilitychange'));
        const el = document.querySelector('[data-testid=rest-timer]');
        return el ? [el.classList.contains('rest-done'),
                     (el.querySelector('.rest-lbl') || {}).textContent,
                     (el.querySelector('[data-rest-clock]') || {}).textContent] : null; }""")
    check(done and done[0] and done[1] == "Rest done" and done[2] == "0:00",
          f"[{tag}] rest finished while minimized shows done and still vibrates path", done)
    page.wait_for_timeout(1800)
    check(page.locator('[data-testid="rest-timer"]').count() == 0, f"[{tag}] rest UI closes after done while minimized")

    # Swipe on the workout screen must NOT leave the session
    # start another rest so we're still on the workout? rest closed, still on workout
    check(page.evaluate("() => window.VELA_APP.view") == "workout", f"[{tag}] still on the workout after rest ends")
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.75
    sy = box["y"] + box["height"] * 0.35
    swipe_from(page, sx, sy, -140)
    page.wait_for_timeout(300)
    check(page.evaluate("() => window.VELA_APP.view") == "workout",
          f"[{tag}] horizontal swipe on the workout screen does not switch tabs")

    # A left swipe on an exercise tile may open the alternative picker — dismiss it.
    if page.locator("[data-overlay=sheet]").count():
        if page.locator('[data-action="close-sheet"]').count():
            page.locator('[data-action="close-sheet"]').first.tap()
        else:
            page.evaluate("() => window.VELA_APP.closeSheet()")
        page.wait_for_timeout(200)
    check(page.evaluate("() => window.VELA_APP.view") == "workout",
          f"[{tag}] still on the workout after a horizontal swipe (swap-exercise gesture kept)")

    # Back to home for tab swipe tests
    page.locator('[data-action="back"]').tap()
    page.wait_for_timeout(300)
    check(page.evaluate("() => window.VELA_APP.view") == "home", f"[{tag}] back returns to Home")
    check(page.locator('[data-testid="tab-home"]').get_attribute("aria-current") == "page", f"[{tag}] Home tab is current")

    # Mid-swipe screenshot, then complete swipe Home -> Program
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.78
    sy = box["y"] + box["height"] * 0.5
    if shots:
        swipe_from(page, sx, sy, -110, steps=10, hold=True)
        page.wait_for_timeout(80)
        mid_view = page.evaluate("() => window.VELA_APP.view")
        check(mid_view == "home", f"[{tag}] mid-swipe keeps the official view on Home", mid_view)
        peek = page.locator('[data-tab-preview="program"], .tab-swipe-pane.is-next [data-testid="program-tab"]')
        check(peek.count() >= 1, f"[{tag}] mid-swipe pre-renders the Program tab")
        page.screenshot(path=str(SHOTS / "tab-swipe-mid-v35.png"))
        page.mouse.up()
        page.wait_for_timeout(400)
    else:
        swipe_from(page, sx, sy, -160)
        page.wait_for_timeout(400)

    view = page.evaluate("() => window.VELA_APP.view")
    check(view == "program", f"[{tag}] swipe left on Home opens Program", view)
    check(page.locator('[data-testid="tab-program"]').get_attribute("aria-current") == "page",
          f"[{tag}] Program tab highlight updates after swipe")
    check(page.locator('[data-testid="program-tab"]').count() == 1, f"[{tag}] Program screen is showing")

    # Swipe right back to Home
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.55
    sy = box["y"] + box["height"] * 0.55
    swipe_from(page, sx, sy, 180)
    page.wait_for_timeout(400)
    view = page.evaluate("() => window.VELA_APP.view")
    check(view == "home", f"[{tag}] swipe right on Program returns to Home", view)

    # Vertical scroll must not change tabs
    page.evaluate("() => document.getElementById('content').scrollBy(0, 120)")
    page.wait_for_timeout(200)
    check(page.evaluate("() => window.VELA_APP.view") == "home", f"[{tag}] vertical scroll does not switch tabs")

    # A swipe that starts on the iOS left edge should not switch tabs
    box = page.locator("#content").bounding_box()
    swipe_from(page, box["x"] + 8, box["y"] + box["height"] * 0.5, -160)
    page.wait_for_timeout(400)
    check(page.evaluate("() => window.VELA_APP.view") == "home",
          f"[{tag}] swipe from the left edge does not switch tabs (iOS back gesture)")

    check(not errors, f"[{tag}] no page errors", errors)
    b.close()


with sync_playwright() as p:
    run(p, 390, 844, "390", shots=True)
    run(p, 375, 812, "375", shots=False)
httpd.shutdown()
print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
