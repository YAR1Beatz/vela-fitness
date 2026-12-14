"""VELA v49 (draft): the Fat macro bar is yellow (#FACC15 dark, #F5C518 light) instead of the amber/brown warning colour.
Demo data only. Screenshots: 390x844 Home food card, light + dark."""
import datetime, functools, http.server, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v49-draft")); SHOTS.mkdir(parents=True, exist_ok=True)
fails = []

def check(ok, label, detail=""):
    print(("ok  " if ok else "FAIL"), label, "" if ok else detail)
    if not ok:
        fails.append(label + ((" " + str(detail)) if detail else ""))

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 54px !important; --safe-bottom: 34px !important; }"
EXPECT = {"dark": "rgb(250, 204, 21)", "light": "rgb(245, 197, 24)"}
BROWN = "rgb(139, 90, 0)"

SEED = """(t) => {
  const F = window.VELA_FOOD;
  const mk = (id, name, k, p, c, f) => ({ id, name, brand: 'Demo', source: 'custom', per100: { kcal: k, p, c, f }, serving: { g: 100, label: '100 g' } });
  F.logFood(t, 'breakfast', mk('demo-oats', 'Rolled oats', 372, 13, 60, 7), 80, 'g');
  F.logFood(t, 'breakfast', mk('demo-skyr', 'Skyr natural', 63, 11, 4, 0.2), 250, 'g');
  F.logFood(t, 'lunch', mk('demo-chicken', 'Chicken breast', 120, 23, 0, 2.6), 200, 'g');
  F.logFood(t, 'lunch', mk('demo-salmon', 'Salmon', 208, 20, 0, 13), 150, 'g');
}"""

def bg(page, cls):
    return page.evaluate("(c) => { const el = document.querySelector('[data-testid=macro-' + c + '] .mbar-track i'); return el ? getComputedStyle(el).backgroundColor : null; }", cls)

with sync_playwright() as p:
    for theme in ("light", "dark"):
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA, service_workers="block")
        c.add_init_script("try { localStorage.setItem('vela-theme-v1', '%s'); } catch (e) {}" % theme)
        page = c.new_page(); errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(URL, wait_until="networkidle")
        if page.locator('[data-testid="days-setup"]').count():
            page.locator('[data-testid="days-option-4"]').tap(); page.wait_for_selector('[data-testid="days-setup"]', state="detached")
        page.wait_for_selector('[data-testid="tab-home"]')
        page.evaluate(SEED, datetime.date.today().isoformat())
        page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS)
        page.wait_for_selector('[data-testid="food-card"]'); page.wait_for_timeout(500)
        check(page.evaluate("() => document.documentElement.getAttribute('data-theme')") == theme, f"[{theme}] theme applied")
        f = bg(page, "f")
        check(f == EXPECT[theme], f"[{theme}] Fat bar is the new yellow {EXPECT[theme]}", f)
        check(f != BROWN, f"[{theme}] Fat bar is no longer brown", f)
        check(bg(page, "p") != f and bg(page, "c") != f, f"[{theme}] Protein / Carbs keep their own colours", [bg(page, "p"), bg(page, "c")])
        w = page.evaluate("() => parseFloat(document.querySelector('[data-testid=macro-f] .mbar-track i').style.width)")
        check(w > 0, f"[{theme}] Fat bar has a visible fill", w)
        lbl = page.evaluate("() => getComputedStyle(document.querySelector('[data-testid=macro-f] .mbar-top span')).color")
        check(lbl != f, f"[{theme}] Fat text label is not yellow (stays readable)", lbl)
        amber = page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--amber').trim()")
        check(amber.upper() in ("#F2B84B", "#8A5807"), f"[{theme}] --amber warning colour unchanged", amber)
        if theme == "light":
            sw = page.evaluate("() => fetch('sw.js', { cache: 'no-store' }).then(r => r.text())")
            check('const CACHE = "vela-v49"' in sw, "service worker cache is vela-v49")
        page.evaluate("() => document.querySelector('[data-testid=food-card]').scrollIntoView({ block: 'center' })"); page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / f"home-food-card-{theme}.png"))
        check(not errs, f"[{theme}] no page errors", errs)
        b.close()

print("FAILS:", fails)
