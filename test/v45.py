"""VELA v45 (draft): page scrolls normally while the workout timer and the rest timer run.
Reproduces Morten's bug (no scrolling while the timer runs) with real touch drags + wheel at 390px."""
import functools, http.server, os, socketserver, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v45-draft"))
SHOTS.mkdir(parents=True, exist_ok=True)
EXPECT = os.environ.get("EXPECT_VERSION", "45")
fails = []

def check(ok, label, detail=""):
    print(("ok  " if ok else "FAIL"), label, "" if ok else detail)
    if not ok:
        fails.append(label + ((" " + str(detail)) if detail else ""))

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 54px !important; --safe-bottom: 34px !important; }"

def st(pg):
    return pg.evaluate("() => document.getElementById('content').scrollTop")

def touch_drag(pg, cdp, x, y, dy, steps=10):
    """Finger drag: dy > 0 moves the finger up (page scrolls down)."""
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for i in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y - dy * i / steps}]})
        pg.wait_for_timeout(16)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(450)

def hit(pg, y):
    return pg.evaluate("(y) => { const e = document.elementFromPoint(195, y); return !!(e && e.closest('[data-overlay=rest]')) && !e.closest('.rest-mini'); }", y)

with sync_playwright() as p:
    for theme, tag in (("dark", "dark"), ("light", "white")):
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA)
        c.add_init_script("try { localStorage.setItem('vela-theme-v1', '%s'); } catch (e) {}" % theme)
        pg = c.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(URL, wait_until="networkidle")
        if pg.locator('[data-testid="days-setup"]').count():
            pg.locator('[data-testid="days-option-4"]').tap(); pg.wait_for_selector('[data-testid="days-setup"]', state="detached")
        pg.add_style_tag(content=INSETS)
        pg.wait_for_selector('[data-testid="tab-home"]'); pg.wait_for_timeout(500)
        cdp = c.new_cdp_session(pg)
        check(pg.evaluate("() => window.VELA_APP.version") == EXPECT, f"[{tag}] version {EXPECT}")
        sw = pg.evaluate("() => fetch('sw.js').then(r => r.text())")
        check(f'"vela-v{EXPECT}"' in sw, f"[{tag}] sw cache vela-v{EXPECT}")

        # Visit Tips + Settings so all panes exist, then come back to Home.
        for t in ("tips", "settings", "home"):
            pg.locator(f'[data-testid="tab-{t}"]').tap(); pg.wait_for_timeout(700)
        panes = pg.evaluate("() => { const t = document.getElementById('deck-track').getBoundingClientRect().left; return [...document.querySelectorAll('.deck-pane')].map(p => [p.dataset.pane, Number(p.dataset.i), Math.round(p.getBoundingClientRect().left - t)]); }")
        check(all(left == i * 390 for _, i, left in panes) and len(panes) >= 5, f"[{tag}] every tab pane sits in its own slot (Settings no longer on top of Home)", panes)

        # Workout timer running
        pg.locator('[data-testid="workout-tile-chest"]').tap(); pg.wait_for_selector('[data-testid="exercise-stack"]'); pg.wait_for_timeout(1200)
        clock0 = pg.evaluate("() => document.querySelector('[data-timer-clock]').textContent")
        s0 = st(pg); touch_drag(pg, cdp, 195, 620, 300); s1 = st(pg)
        check(s1 > s0 + 150, f"[{tag}] workout timer running: touch scroll moves the page", [s0, s1])
        pg.wait_for_timeout(2300)
        check(st(pg) == s1, f"[{tag}] workout timer ticks don't reset scroll", [s1, st(pg)])
        clock1 = pg.evaluate("() => document.querySelector('[data-timer-clock]').textContent")
        check(clock1 != clock0, f"[{tag}] workout timer is ticking", [clock0, clock1])
        pg.evaluate("() => { document.getElementById('content').scrollTop = 0; }"); pg.wait_for_timeout(300)

        # Rest timer: track a set
        pg.locator('#content [data-action="chip"]').first.tap(); pg.wait_for_selector('[data-testid="sets-tracking"]')
        pg.locator('[data-testid="reps-input"]').fill("10"); pg.locator('[data-testid="weight-input"]').fill("50")
        pg.locator('[data-testid="track-reps"]').tap(); pg.wait_for_selector('[data-testid="rest-timer"]'); pg.wait_for_timeout(800)
        check(not pg.evaluate("() => !!document.querySelector('[data-rest-minimized]')"), f"[{tag}] rest timer opens expanded")
        pg.screenshot(path=str(SHOTS / f"rest-expanded-{tag}.png"))
        s0 = st(pg); touch_drag(pg, cdp, 195, 300, 220); s1 = st(pg)
        check(s1 > s0 + 100, f"[{tag}] drag on the dimmed area scrolls the workout", [s0, s1])
        check(pg.evaluate("() => !!document.querySelector('[data-rest-minimized]')"), f"[{tag}] ...and tucks the timer into the mini bar")
        check(not hit(pg, 300) and not hit(pg, 550), f"[{tag}] minimized timer no longer covers the page (touches reach the workout)")
        s0 = st(pg); touch_drag(pg, cdp, 195, 520, 320); s1 = st(pg)
        check(s1 > s0 + 150, f"[{tag}] rest timer running: touch scroll down", [s0, s1])
        s2_0 = st(pg); touch_drag(pg, cdp, 195, 300, -200); s2 = st(pg)
        check(s2 < s2_0 - 100, f"[{tag}] rest timer running: touch scroll up", [s2_0, s2])
        pg.mouse.move(195, 450); pg.mouse.wheel(0, 260); pg.wait_for_timeout(450); s3 = st(pg)
        check(s3 > s2 + 150, f"[{tag}] rest timer running: wheel scroll", [s2, s3])
        rc0 = pg.evaluate("() => document.querySelector('[data-rest-clock-mini]').textContent")
        pg.wait_for_timeout(2600)
        check(st(pg) == s3, f"[{tag}] rest timer ticks (every 250ms) don't reset scroll", [s3, st(pg)])
        rc1 = pg.evaluate("() => document.querySelector('[data-rest-clock-mini]').textContent")
        check(rc1 != rc0, f"[{tag}] rest timer keeps counting", [rc0, rc1])
        mini = pg.locator('[data-testid="rest-mini"]').bounding_box()
        check(mini and mini["y"] > 0 and mini["y"] + mini["height"] <= 844, f"[{tag}] mini timer stays visible while scrolled", mini)
        pg.screenshot(path=str(SHOTS / f"scrolled-with-timer-{tag}.png"))
        # timer still usable: +15s from the mini bar, then expand and skip
        rc2 = pg.evaluate("() => document.querySelector('[data-rest-clock-mini]').textContent")
        pg.locator('[data-testid="rest-mini"] [data-action="add-rest"]').tap(); pg.wait_for_timeout(400)
        rc3 = pg.evaluate("() => document.querySelector('[data-rest-clock-mini]').textContent")
        tosec = lambda s: int(s.split(":")[0]) * 60 + int(s.split(":")[1])
        check(tosec(rc3) >= tosec(rc2) + 13, f"[{tag}] +15s still works from the mini bar", [rc2, rc3])
        pg.locator('[data-testid="rest-mini"] .rest-mini-times').tap(); pg.wait_for_timeout(500)
        check(not pg.evaluate("() => !!document.querySelector('[data-rest-minimized]')"), f"[{tag}] tapping the mini bar expands the timer")
        pg.mouse.move(195, 250); pg.mouse.wheel(0, 200); pg.wait_for_timeout(450)
        check(pg.evaluate("() => !!document.querySelector('[data-rest-minimized]')"), f"[{tag}] wheel on the dimmed area minimizes the expanded timer")
        pg.locator('[data-testid="rest-mini"] [data-action="skip-rest"]').tap(); pg.wait_for_timeout(500)
        check(pg.locator('[data-testid="rest-timer"]').count() == 0, f"[{tag}] Skip still closes the timer")
        # tab swipe still works on Home
        pg.evaluate("() => { const b = document.querySelector('[data-action=back]'); if (b) b.click(); }"); pg.wait_for_timeout(800)
        if pg.locator('.tab-btn[aria-current=page]').get_attribute("data-tab") != "home":
            pg.locator('[data-testid="tab-home"]').tap(); pg.wait_for_timeout(600)
        pg.evaluate("() => { document.getElementById('content').scrollTop = 0; }")
        pg.mouse.move(300, 420); pg.mouse.down()
        for i in range(1, 13):
            pg.mouse.move(300 - 170 * i / 12, 420)
        pg.mouse.up(); pg.wait_for_timeout(800)
        check(pg.locator('.tab-btn[aria-current=page]').get_attribute("data-tab") == "program", f"[{tag}] tab swipe Home -> Program still works")
        check(not errs, f"[{tag}] no page errors", errs)
        b.close()
print("FAILS:", fails)
httpd.shutdown()
