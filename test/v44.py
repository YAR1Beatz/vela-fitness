"""VELA v44 (draft): Source info button (i) on the Tips header with a Source popover. Checks + screenshots (demo data only)."""
import functools, http.server, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v44-draft"))
SHOTS.mkdir(parents=True, exist_ok=True)
fails = []
URL_ART = "https://ast-ss.com/max-ot/max-ot-week-2/"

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

def boot(p, theme):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA)
    c.add_init_script("try { localStorage.setItem('vela-theme-v1', '%s'); } catch (e) {}" % theme)
    page = c.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')
    page.wait_for_timeout(600)
    return b, page, errs

def cur_tab(page):
    return page.locator(".tab-btn[aria-current=page]").get_attribute("data-tab")

def swipe(page, x0, y0, dx, steps=12):
    page.mouse.move(x0, y0); page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(x0 + dx * i / steps, y0)
    page.mouse.up(); page.wait_for_timeout(700)

with sync_playwright() as p:
    for theme, tag in (("dark", "dark"), ("light", "white")):
        b, page, errs = boot(p, theme)
        check(page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]") == ["44", "vela-v44"], f"[{tag}] version 44 / cache vela-v44")
        sw = page.evaluate("() => fetch('sw.js').then(r => r.text())")
        check('"vela-v44"' in sw and '"./tips.js"' in sw, f"[{tag}] sw caches vela-v44 + tips.js")
        page.locator('[data-testid="tab-tips"]').tap(); page.wait_for_selector('#content [data-testid="tips-page"]'); page.wait_for_timeout(800)
        info = page.locator('#content [data-testid="tips-info"]')
        check(info.count() == 1, f"[{tag}] (i) button on the Tips header")
        box = info.bounding_box()
        check(box and box["width"] >= 32 and box["height"] >= 32, f"[{tag}] (i) is at least 32px", box)
        check(box and box["x"] + box["width"] > 330 and box["y"] < 140, f"[{tag}] (i) sits in the top-right corner", box)
        check(info.get_attribute("aria-label") == "Source", f"[{tag}] (i) labelled Source")
        check(page.locator('#content [data-testid="tips-credit"]').count() == 0, f"[{tag}] bottom credit line dropped")
        check(page.locator('#content [data-testid="tip-card"]').count() == 31, f"[{tag}] 31 tips still shown")
        for t in ("home", "progress", "settings"):
            pass
        page.screenshot(path=str(SHOTS / f"tips-header-{tag}.png"))
        page.screenshot(path=str(SHOTS / f"tips-header-crop-{tag}.png"), clip={"x": 0, "y": 0, "width": 390, "height": 200})
        # open popover
        info.tap(); page.wait_for_selector('[data-testid="tips-source"]'); page.wait_for_timeout(400)
        pop = page.evaluate("""() => { const d = document.querySelector('[data-testid="tips-source"]'); const a = d.querySelector('[data-testid="tips-source-link"]'); const x = d.querySelector('[data-testid="tips-source-close"]').getBoundingClientRect();
          return { text: d.textContent.replace(/\s+/g, ' ').trim(), href: a.href, target: a.target, rel: a.rel, xw: x.width, xh: x.height, role: d.getAttribute('role'), bg: getComputedStyle(d).backgroundColor }; }""")
        check(pop["text"].startswith("Source"), f"[{tag}] popover titled Source", pop["text"])
        check("Max-OT by Jeff Willet" in pop["text"] and "Article by Paul Delia (AST Sports Science)" in pop["text"], f"[{tag}] popover names Jeff Willet / Paul Delia / AST", pop["text"])
        check("Max-OT Week-2" in pop["text"], f"[{tag}] popover shows the article title", pop["text"])
        check(pop["href"] == URL_ART and pop["target"] == "_blank" and "noopener" in pop["rel"], f"[{tag}] Read the article link opens in a new tab", pop)
        check(pop["xw"] >= 32 and pop["xh"] >= 32 and pop["role"] == "dialog", f"[{tag}] close button >= 32px, role dialog", pop)
        check(pop["bg"] in ("rgb(18, 35, 58)",) if theme == "dark" else pop["bg"] == "rgb(255, 255, 255)", f"[{tag}] popover uses the theme card colour", pop["bg"])
        page.screenshot(path=str(SHOTS / f"source-popover-{tag}.png"))
        # swipe is blocked while open
        dy = page.evaluate("() => { const r = document.querySelector('[data-testid=\"tips-source-title\"]').getBoundingClientRect(); return r.top + r.height / 2; }")
        swipe(page, 330, dy, -170)  # drag across the popover text
        check(cur_tab(page) == "tips" and page.locator('[data-testid="tips-source"]').count() == 1, f"[{tag}] swipe does not switch tabs while the popover is open", [cur_tab(page), page.locator('[data-testid="tips-source"]').count()])
        page.locator('[data-testid="tips-source-close"]').tap(); page.wait_for_timeout(400)
        check(page.locator('[data-testid="tips-source"]').count() == 0, f"[{tag}] X closes the popover")
        info.tap(); page.wait_for_selector('[data-testid="tips-source"]'); page.wait_for_timeout(300)
        page.mouse.click(195, 120); page.wait_for_timeout(400)
        check(page.locator('[data-testid="tips-source"]').count() == 0, f"[{tag}] tapping outside closes the popover")
        check(cur_tab(page) == "tips", f"[{tag}] still on Tips after closing")
        # swipe still works
        swipe(page, 300, 450, -170)
        check(cur_tab(page) == "settings", f"[{tag}] swipe left Tips -> Settings")
        check("article by Paul Delia (AST Sports Science)" in page.evaluate("() => document.querySelector('#content [data-testid=\"photo-credits\"]').textContent"), f"[{tag}] Settings credits kept")
        check(page.locator('#content [data-testid="tips-info"]').count() == 0, f"[{tag}] no (i) on Settings header")
        swipe(page, 90, 450, 170)
        check(cur_tab(page) == "tips", f"[{tag}] swipe right Settings -> Tips")
        swipe(page, 90, 450, 170)
        check(cur_tab(page) == "checkin", f"[{tag}] swipe right Tips -> Check-in")
        page.locator('[data-testid="tab-home"]').tap(); page.wait_for_timeout(500)
        check(page.locator('#content .pane-header [data-action="settings"]').count() == 1, f"[{tag}] Home header keeps the Settings gear")
        check(not errs, f"[{tag}] no page errors", errs)
        b.close()
print("FAILS:", fails)
httpd.shutdown()
