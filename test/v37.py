"""VELA v37 (draft): keep per-tab scroll when swiping between bottom tabs."""
import functools, http.server, json, os, socketserver, threading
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


def swipe_from(page, start_x, start_y, dx, dy=0, steps=12, hold=False):
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(start_x + dx * i / steps, start_y + dy * i / steps)
    if hold:
        return
    page.mouse.up()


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
      if (!c) return 0;
      return Math.max(0, c.scrollHeight - c.clientHeight);
    }""")


def run(p, w, h, tag, shots=False):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": w, "height": h}, screen={"width": w, "height": h},
                      device_scale_factor=3, is_mobile=True, has_touch=True, user_agent=UA)
    page = c.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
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

    ver = page.evaluate("() => window.VELA_APP && window.VELA_APP.version")
    check(ver == "37", f"[{tag}] app version 37", ver)
    sw = Path(ROOT / "sw.js").read_text()
    check('const CACHE = "vela-v37"' in sw, f"[{tag}] service worker cache is vela-v37")
    check(page.evaluate("() => window.VELA_APP.view") == "home", f"[{tag}] starts on Home")

    # Make sure Home can actually scroll
    max_y = content_max_scroll(page)
    check(max_y >= 80, f"[{tag}] Home content is long enough to scroll", f"max={max_y}")
    home_y = set_scroll(page, min(280, max_y))
    page.wait_for_timeout(80)
    check(home_y >= 80, f"[{tag}] scrolled Home down", f"scrollTop={home_y}")
    MEASURE[f"{tag}.home_scrolled"] = home_y
    if shots:
        page.screenshot(path=str(SHOTS / "v37-scrolled-home.png"))

    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.72
    sy = box["y"] + box["height"] * 0.45

    # Mid-drag (hold): outgoing page must keep its scroll
    swipe_from(page, sx, sy, -120, steps=12, hold=True)
    page.wait_for_timeout(80)
    mid_y = scroll_top(page)
    mid_view = page.evaluate("() => window.VELA_APP.view")
    MEASURE[f"{tag}.mid_swipe"] = mid_y
    check(mid_view == "home", f"[{tag}] mid-swipe is still Home", mid_view)
    check(abs(mid_y - home_y) <= 2, f"[{tag}] mid-swipe does not jump Home scroll", f"before={home_y} mid={mid_y}")
    if shots:
        page.screenshot(path=str(SHOTS / "v37-partial-swipe-scrolled.png"))

    # Cancel: drag back and release under the commit threshold
    page.mouse.move(sx - 20, sy)
    page.mouse.up()
    page.wait_for_timeout(350)
    cancel_y = scroll_top(page)
    cancel_view = page.evaluate("() => window.VELA_APP.view")
    MEASURE[f"{tag}.after_cancel"] = cancel_y
    check(cancel_view == "home", f"[{tag}] cancelled swipe stays on Home", cancel_view)
    check(abs(cancel_y - home_y) <= 2, f"[{tag}] cancelled swipe keeps Home scroll", f"before={home_y} after={cancel_y}")
    if shots:
        page.screenshot(path=str(SHOTS / "v37-after-cancel-scrolled.png"))

    # Partial swipe under the 56px commit threshold
    swipe_from(page, sx, sy, -40, steps=8)
    page.wait_for_timeout(350)
    partial_y = scroll_top(page)
    MEASURE[f"{tag}.after_partial"] = partial_y
    check(page.evaluate("() => window.VELA_APP.view") == "home", f"[{tag}] short swipe stays on Home")
    check(abs(partial_y - home_y) <= 2, f"[{tag}] short swipe keeps Home scroll", f"before={home_y} after={partial_y}")

    # Full swipe Home → Program: Program is a first visit, so it should be at the top
    swipe_from(page, sx, sy, -180, steps=14)
    page.wait_for_timeout(400)
    view = page.evaluate("() => window.VELA_APP.view")
    prog_y = scroll_top(page)
    MEASURE[f"{tag}.program_first"] = prog_y
    check(view == "program", f"[{tag}] full swipe opens Program", view)
    check(prog_y <= 2, f"[{tag}] first visit to Program is at the top", f"scrollTop={prog_y}")
    check(page.locator('[data-testid="tab-program"]').get_attribute("aria-current") == "page",
          f"[{tag}] Program tab highlight updates after swipe")
    if shots:
        page.screenshot(path=str(SHOTS / "v37-after-commit-program-top.png"))

    # Scroll Program, swipe back: Home must restore the remembered offset
    prog_max = content_max_scroll(page)
    prog_y = set_scroll(page, min(220, prog_max) if prog_max >= 40 else 40)
    page.wait_for_timeout(80)
    MEASURE[f"{tag}.program_scrolled"] = prog_y
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.35
    sy = box["y"] + box["height"] * 0.5
    swipe_from(page, sx, sy, 180, steps=14)
    page.wait_for_timeout(400)
    view = page.evaluate("() => window.VELA_APP.view")
    home_back = scroll_top(page)
    MEASURE[f"{tag}.home_restored"] = home_back
    check(view == "home", f"[{tag}] swipe right returns to Home", view)
    check(abs(home_back - home_y) <= 2, f"[{tag}] Home restores remembered scroll", f"want={home_y} got={home_back}")
    if shots:
        page.screenshot(path=str(SHOTS / "v37-back-to-home-remembered.png"))

    # Swipe to Program again: Program should come back scrolled, not jump to the top
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.72
    sy = box["y"] + box["height"] * 0.45
    swipe_from(page, sx, sy, -180, steps=14)
    page.wait_for_timeout(400)
    view = page.evaluate("() => window.VELA_APP.view")
    prog_back = scroll_top(page)
    MEASURE[f"{tag}.program_restored"] = prog_back
    check(view == "program", f"[{tag}] swipe left opens Program again", view)
    check(abs(prog_back - prog_y) <= 2, f"[{tag}] Program restores remembered scroll", f"want={prog_y} got={prog_back}")
    if shots:
        page.screenshot(path=str(SHOTS / "v37-program-remembered.png"))

    # Vertical / mostly-vertical moves must not start a tab swipe
    page.locator('[data-testid="tab-home"]').tap()
    page.wait_for_timeout(350)
    set_scroll(page, home_y)
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * 0.5
    sy = box["y"] + box["height"] * 0.4
    before_view = page.evaluate("() => window.VELA_APP.view")
    swipe_from(page, sx, sy, 18, 140, steps=12)  # mostly vertical
    page.wait_for_timeout(200)
    after_view = page.evaluate("() => window.VELA_APP.view")
    check(after_view == before_view, f"[{tag}] mostly-vertical drag does not switch tabs", after_view)

    check(not errors, f"[{tag}] no page errors", errors)
    b.close()


with sync_playwright() as p:
    run(p, 390, 844, "390", shots=True)
    run(p, 375, 812, "375", shots=False)
httpd.shutdown()
out = SHOTS / "v37-scroll-measure.json"
out.write_text(json.dumps(MEASURE, indent=2))
print("MEASURE", json.dumps(MEASURE, indent=2))
print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
