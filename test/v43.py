"""VELA v43 (draft): Tips tab (Max-OT week 2 tips, own words). Checks + screenshots (demo data only)."""
import functools, http.server, os, re, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v43-draft"))
SHOTS.mkdir(parents=True, exist_ok=True)
ARTICLE = Path("/workspace/vela-v43-draft/article.txt")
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

def swipe(page, x0, y0, dx, steps=12):
    page.mouse.move(x0, y0); page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(x0 + dx * i / steps, y0)
    page.mouse.up(); page.wait_for_timeout(700)

def words(s):
    return re.findall(r"[a-z0-9']+", s.lower())

def shingles(ws, n=8):
    return {" ".join(ws[i:i + n]) for i in range(len(ws) - n + 1)}

with sync_playwright() as p:
    for theme, tag in (("dark", "dark"), ("light", "white")):
        b, page, errs = boot(p, theme)
        check(page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]") == ["43", "vela-v43"], f"[{tag}] version 43 / cache vela-v43")
        check(page.evaluate("() => document.documentElement.dataset.theme") == theme, f"[{tag}] theme applied")
        sw = page.evaluate("() => fetch('sw.js').then(r => r.text())")
        check('"vela-v43"' in sw and '"./tips.js"' in sw, f"[{tag}] sw caches vela-v43 + tips.js")
        # tab bar: 6 tabs, Tips before Settings, everything fits in 390px
        tabs = page.evaluate("() => [...document.querySelectorAll('[data-testid=\"tab-bar\"] .tab-btn')].map(b => b.dataset.tab)")
        check(tabs == ["home", "program", "progress", "checkin", "tips", "settings"], f"[{tag}] tab bar order", tabs)
        fit = page.evaluate("""() => { const bar = document.querySelector('[data-testid="tab-bar"]'); const br = bar.getBoundingClientRect();
          return { barL: br.left, barR: br.right, items: [...bar.querySelectorAll('.tab-btn')].map(b => { const s = b.querySelector('span'); const r = b.getBoundingClientRect(); const sr = document.createRange(); sr.selectNodeContents(s); const t = sr.getBoundingClientRect();
            return { id: b.dataset.tab, w: Math.round(r.width), textW: Math.round(t.width), clipped: t.left < r.left - 0.5 || t.right > r.right + 0.5, inBar: r.left >= br.left && r.right <= br.right + 0.5 }; }) }; }""")
        check(fit["barL"] >= 0 and fit["barR"] <= 390, f"[{tag}] tab bar inside 390px", fit)
        check(all(not i["clipped"] and i["inBar"] for i in fit["items"]), f"[{tag}] no tab label clipped / overflowing", fit["items"])
        page.screenshot(path=str(SHOTS / f"home-tabbar-{tag}.png"), clip={"x": 0, "y": 700, "width": 390, "height": 144})
        # open Tips by tap
        page.locator('[data-testid="tab-tips"]').tap(); page.wait_for_selector('[data-testid="tips-page"]'); page.wait_for_timeout(800)
        check(page.evaluate("() => document.querySelector('[data-testid=\"tab-tips\"]').getAttribute('aria-current')") == "page", f"[{tag}] Tips tab is current")
        check(page.evaluate("() => document.querySelector('#content .pane-header .sub').textContent") == "Tips", f"[{tag}] header says Tips")
        secs = page.evaluate("() => [...document.querySelectorAll('[data-testid^=\"tips-section-\"]')].map(s => [s.dataset.testid.replace('tips-section-', ''), s.querySelectorAll('[data-testid=\"tip-card\"]').length])")
        check(len(secs) >= 5 and all(n >= 3 for _, n in secs), f"[{tag}] sections with tip cards", secs)
        total = sum(n for _, n in secs)
        check(total >= 25, f"[{tag}] tip count", total)
        credit = page.evaluate("() => { const c = document.querySelector('[data-testid=\"tips-credit\"]'); const a = document.querySelector('[data-testid=\"tips-link\"]'); return [c.textContent, a.href, a.target]; }")
        check(credit[0].startswith("Based on Max-OT by Jeff Willet, article by Paul Delia (AST Sports Science)") and credit[1] == "https://ast-ss.com/max-ot/max-ot-week-2/" and credit[2] == "_blank", f"[{tag}] credit line + article link", credit)
        overflow = page.evaluate("() => { const c = document.getElementById('content'); return [c.scrollWidth, c.clientWidth]; }")
        check(overflow[0] <= overflow[1] + 1, f"[{tag}] no horizontal overflow on Tips", overflow)
        page.screenshot(path=str(SHOTS / f"tips-top-{tag}.png"))
        page.evaluate("() => { const s = document.querySelector('[data-testid=\"tips-section-avoid\"]'); const c = document.getElementById('content'); c.scrollTop += s.getBoundingClientRect().top - 120; }")
        page.wait_for_timeout(500)
        page.screenshot(path=str(SHOTS / f"tips-scrolled-{tag}.png"))
        page.evaluate("() => { const c = document.getElementById('content'); c.scrollTop = c.scrollHeight; }")
        page.wait_for_timeout(500)
        page.screenshot(path=str(SHOTS / f"tips-bottom-{tag}.png"))
        last = page.evaluate("() => { const c = document.querySelector('[data-testid=\"tips-credit\"]').getBoundingClientRect(); const t = document.querySelector('[data-testid=\"tab-bar\"]').getBoundingClientRect(); return [c.bottom, t.top]; }")
        check(last[0] <= last[1] + 1, f"[{tag}] credit line is reachable above the tab bar", last)
        # persistence of the tab
        check(page.evaluate("() => window.VELA_DATA.get().uiTab") == "tips", f"[{tag}] last tab remembered as tips")
        page.evaluate("() => { document.getElementById('content').scrollTop = 0; }")
        # swipes: tips -> settings (left), settings -> tips (right), tips -> check-in (right)
        swipe(page, 300, 400, -170)
        check(page.locator(".tab-btn[aria-current=page]").get_attribute("data-tab") == "settings", f"[{tag}] swipe left Tips -> Settings")
        swipe(page, 90, 400, 170)
        check(page.locator('.tab-btn[aria-current="page"]').get_attribute("data-tab") == "tips", f"[{tag}] swipe right Settings -> Tips")
        swipe(page, 90, 400, 170)
        check(page.locator('.tab-btn[aria-current="page"]').get_attribute("data-tab") == "checkin", f"[{tag}] swipe right Tips -> Check-in")
        swipe(page, 300, 400, -170)
        check(page.locator('.tab-btn[aria-current="page"]').get_attribute("data-tab") == "tips", f"[{tag}] swipe left Check-in -> Tips")
        page.reload(wait_until="networkidle"); page.wait_for_timeout(800)
        check(page.locator('.tab-btn[aria-current="page"]').get_attribute("data-tab") == "tips", f"[{tag}] Tips stays after reload")
        # settings credits
        page.locator('[data-testid="tab-settings"]').tap(); page.wait_for_selector('[data-testid="settings-tab"]'); page.wait_for_timeout(500)
        check("Max-OT by Jeff Willet, article by Paul Delia (AST Sports Science)" in page.evaluate("() => document.querySelector('#content [data-testid=\"photo-credits\"]').textContent"), f"[{tag}] Settings credits mention the Tips source")
        # original tabs still work
        for t in ("home", "program", "progress", "checkin"):
            page.locator(f'[data-testid="tab-{t}"]').tap(); page.wait_for_timeout(500)
            check(page.locator('.tab-btn[aria-current="page"]').get_attribute("data-tab") == t, f"[{tag}] tab {t} still opens")
        check(not errs, f"[{tag}] no page errors", errs)
        b.close()

# originality: no 8-word run copied from the article
if ARTICLE.exists():
    art = shingles(words(ARTICLE.read_text()))
    js = (ROOT / "tips.js").read_text()
    strings = re.findall(r'"((?:[^"\\]|\\.)*)"', js)
    mine = set()
    for s in strings:
        mine |= shingles(words(s))
    shared = sorted(mine & art)
    check(not shared, "tips are in our own words (no 8-word run shared with the article)", shared[:5])
else:
    print("skip originality check (article text not on this box)")
print("FAILS:", fails)
httpd.shutdown()
