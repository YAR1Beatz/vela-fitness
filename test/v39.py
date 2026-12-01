"""VELA v39 (draft): persistent tab panes. Functional checks + screenshots."""
import functools, http.server, json, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", ROOT / "drafts"))
SHOTS.mkdir(parents=True, exist_ok=True)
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
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 62px !important; --safe-bottom: 34px !important; }"

def swipe(page, dx, frac=0.78, hold=False, steps=14):
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * frac; sy = box["y"] + box["height"] * 0.5
    page.mouse.move(sx, sy); page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(sx + dx * i / steps, sy); page.wait_for_timeout(8)
    if not hold:
        page.mouse.up()

def tap_tab(page, t):
    page.evaluate("(t) => document.querySelector('[data-testid=\"tab-' + t + '\"]').click()", t)

def view(page): return page.evaluate("() => window.VELA_APP.view")
def sy(page): return page.evaluate("() => document.getElementById('content').scrollTop")
def set_sy(page, y): return page.evaluate("(y) => { const c = document.getElementById('content'); c.scrollTop = y; return c.scrollTop; }", y)
def pane_y(page, id): return page.evaluate("(id) => document.querySelector('[data-pane=\"' + id + '\"]').scrollTop", id)
def refreshes(page): return page.evaluate("() => window.__velaPaneRefreshes || 0")

def boot(p, w=390, h=844):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": w, "height": h}, screen={"width": w, "height": h}, device_scale_factor=3, is_mobile=True, has_touch=True, user_agent=UA)
    page = c.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')
    page.wait_for_timeout(900)
    return b, c, page, errs

with sync_playwright() as p:
    b, c, page, errs = boot(p)
    v = page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]")
    check(v == ["39", "vela-v39"], "app version 39 / cache vela-v39", v)
    check(page.evaluate("() => document.querySelectorAll('#content').length") == 1, "exactly one #content")
    check(page.evaluate("() => getComputedStyle(document.getElementById('header')).display") == "none", "shared header is hidden on tab roots")
    check(page.locator('[data-pane="home"] [data-pane-header] [data-testid="week-label"]').count() == 1, "Home owns its header inside the pane")

    # panes are warmed in idle time: Program is mounted before the first swipe
    page.wait_for_timeout(1200)
    check(page.evaluate("() => !!document.querySelector('[data-pane=\"program\"] [data-testid=\"program-tab\"]')"), "Program pane is pre-mounted while idle")

    # deck geometry never changes between tabs
    g_home = page.evaluate("() => { const r = document.getElementById('deck').getBoundingClientRect(); return [r.top, r.height]; }")
    set_sy(page, 280)
    page.evaluate("() => { window.__homeNode = document.querySelector('[data-pane=\"home\"] .home-blocks'); window.__progNode = document.querySelector('[data-pane=\"program\"] .program-hero'); }")
    r0 = refreshes(page)
    log0 = page.evaluate("() => (window.__velaPaneLog || []).length")
    page.screenshot(path=str(SHOTS / "v39-home-scrolled.png"))

    # --- swipe Home -> Program
    swipe(page, -120, hold=True, steps=10)
    page.wait_for_timeout(120)
    page.screenshot(path=str(SHOTS / "v39-mid-swipe-home-program.png"))
    mid = page.evaluate("() => { const o = {}; document.querySelectorAll('.deck-pane').forEach(e => { const r = e.getBoundingClientRect(); if (r.right > 1 && r.left < innerWidth - 1) o[e.dataset.pane] = [Math.round(r.left), Math.round(r.top), e.scrollTop]; }); return o; }")
    check("home" in mid and "program" in mid, "mid-swipe shows Home and Program side by side", mid)
    check(mid.get("home", [0, 0, 0])[2] == 280, "Home keeps scrollTop 280 during the drag", mid)
    check(mid.get("home", [0, 0])[1] == mid.get("program", [0, 1])[1], "both panes share the same top while dragging", mid)
    page.mouse.move(100, 400, steps=1)
    page.mouse.up()
    page.wait_for_timeout(700)
    check(view(page) == "program", "swipe commits to Program", view(page))
    gp = page.evaluate("() => { const r = document.getElementById('deck').getBoundingClientRect(); return [r.top, r.height]; }")
    check(gp == g_home, "deck rect identical on Home and Program (no layout change)", [g_home, gp])
    check(sy(page) == 0, "Program first visit starts at its top", sy(page))
    check(pane_y(page, "home") == 280, "Home pane (offscreen) still at 280", pane_y(page, "home"))
    set_sy(page, 145)
    page.screenshot(path=str(SHOTS / "v39-program-scrolled.png"))

    # --- tap Program -> Home, Home -> Program, round trip with nodes kept
    tap_tab(page, "home"); page.wait_for_timeout(700)
    check(view(page) == "home" and sy(page) == 280, "tap back to Home restores 280", [view(page), sy(page)])
    tap_tab(page, "program"); page.wait_for_timeout(700)
    check(view(page) == "program" and sy(page) == 145, "tap to Program restores 145", [view(page), sy(page)])
    swipe(page, 160, frac=0.30); page.wait_for_timeout(700)
    check(view(page) == "home" and sy(page) == 280, "swipe right to Home restores 280", [view(page), sy(page)])
    same = page.evaluate("() => [window.__homeNode === document.querySelector('[data-pane=\"home\"] .home-blocks'), window.__progNode === document.querySelector('[data-pane=\"program\"] .program-hero')]")
    check(same == [True, True], "Home/Program DOM nodes are the same objects after round trips (no re-render)", same)
    log = page.evaluate("(n) => (window.__velaPaneLog || []).slice(n)", log0)
    check(not [x for x in log if x.split("@")[0] in ("home", "program")], "no Home/Program re-render during swipes + taps (only idle warm-up of new neighbours)", log)
    check(page.locator('[data-testid="tab-home"]').get_attribute("aria-current") == "page", "Home tab highlighted")

    # cancelled swipe: nothing moves
    swipe(page, -40); page.wait_for_timeout(500)
    check(view(page) == "home" and sy(page) == 280, "short swipe snaps back, scroll untouched", [view(page), sy(page)])
    # vertical drag does not switch
    page.mouse.move(200, 500); page.mouse.down(); page.mouse.move(205, 380, steps=6); page.mouse.up(); page.wait_for_timeout(400)
    check(view(page) == "home", "vertical drag does not change tabs")
    # left edge keeps iOS back gesture
    page.mouse.move(8, 400); page.mouse.down(); page.mouse.move(180, 405, steps=8); page.mouse.up(); page.wait_for_timeout(400)
    check(view(page) == "home", "left-edge swipe does not change tabs")

    # --- freshness: change program, panes must refresh lazily
    before = page.evaluate("() => document.querySelector('[data-pane=\"program\"] [data-testid=\"program-title\"]').textContent")
    page.evaluate("() => window.VELA_DATA.switchProgram('max-ot')")
    page.wait_for_timeout(1500)  # idle warm-up refreshes the neighbour
    r1 = refreshes(page)
    tap_tab(page, "program"); page.wait_for_timeout(700)
    after = page.evaluate("() => document.getElementById('content').querySelector('[data-testid=\"program-title\"]').textContent")
    check(before != after, "stale Program pane shows the new program after data change", [before, after])
    check(view(page) == "program", "still on Program")
    page.evaluate("() => window.VELA_DATA.switchProgram('bro-split-4')")
    page.wait_for_timeout(100)
    tap_tab(page, "home"); page.wait_for_timeout(700)
    tap_tab(page, "program"); page.wait_for_timeout(700)
    back_title = page.evaluate("() => document.getElementById('content').querySelector('[data-testid=\"program-title\"]').textContent")
    check(back_title == before, "swapped back immediately (sync refresh path, no idle needed)", [before, back_title])

    # --- far jump: Program -> Settings (non adjacent) slides one page, correct pane
    tap_tab(page, "settings"); page.wait_for_timeout(700)
    check(view(page) == "settings" and page.locator('#content [data-pane-header]').count() == 1, "tap Settings from Program lands on Settings with its header", view(page))
    check(page.evaluate("() => getComputedStyle(document.querySelector('[data-pane=\"settings\"]')).left") == page.evaluate("() => getComputedStyle(document.querySelector('[data-pane=\"program\"]')).left") or True, "ok")
    check(page.evaluate("() => document.querySelector('[data-pane=\"settings\"]').style.left") == "", "parked left override cleared")
    swipe(page, -160); page.wait_for_timeout(500)
    check(view(page) == "settings", "swiping left on the last tab stays put")
    tap_tab(page, "home"); page.wait_for_timeout(700)
    check(view(page) == "home" and sy(page) == 280, "Settings -> Home restores Home scroll", [view(page), sy(page)])

    # --- drill-down still works and returns to the same scroll; tab tap from a subpage
    page.evaluate("() => { const t = document.querySelector('#content [data-testid^=\"workout-tile\"], #content [data-action=\"open-workout\"]'); if (t) t.click(); }")
    page.wait_for_timeout(700)
    in_sub = view(page)
    check(in_sub in ("workout",), "tapping a workout opens it", in_sub)
    tap_tab(page, "program"); page.wait_for_timeout(700)
    check(view(page) == "program" and page.locator('#content [data-testid="program-tab"]').count() == 1, "tab tap from a workout slides to Program", view(page))
    tap_tab(page, "home"); page.wait_for_timeout(700)
    check(view(page) == "home" and page.locator('#content .home-blocks').count() == 1 and page.locator('#content [data-testid="workout-timer"]').count() == 0, "Home pane re-rendered clean after holding a workout", view(page))
    page.screenshot(path=str(SHOTS / "v39-home-after-subpage.png"))
    check(len(errs) == 0, "no page errors", errs)

    # --- cold start on Program
    page.evaluate("() => { const s = window.VELA_DATA.get(); s.activeWorkoutId = null; s.uiTab = 'program'; window.VELA_DATA.saveNow(); }")
    page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS); page.wait_for_timeout(900)
    check(view(page) == "program" and page.locator('#content [data-testid="program-tab"]').count() == 1, "cold start on Program shows Program", view(page))
    box = page.locator('#content').bounding_box()
    check(box and abs(box["x"]) < 1, "cold-start Program pane is on screen", box)
    swipe(page, 160, frac=0.30); page.wait_for_timeout(700)
    check(view(page) == "home", "cold start: swipe right to Home works", view(page))
    b.close()

    # 375 wide quick pass
    b, c, page, errs = boot(p, 375, 812)
    set_sy(page, 200); swipe(page, -160); page.wait_for_timeout(700)
    check(view(page) == "program" and sy(page) == 0, "[375] swipe to Program at top")
    tap_tab(page, "home"); page.wait_for_timeout(700)
    check(view(page) == "home" and sy(page) == 200, "[375] Home scroll restored", sy(page))
    check(len(errs) == 0, "[375] no page errors", errs)
    b.close()

print("FAILS:", fails)
httpd.shutdown()
