"""VELA v41 (draft): Incline Smith Machine Barbell Press in the library. Checks + screenshots (demo data only)."""
import functools, http.server, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v41-draft"))
SHOTS.mkdir(parents=True, exist_ok=True)
fails = []
KEY = "incline-smith-machine-barbell-press"
NAME = "Incline Smith Machine Barbell Press"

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

with sync_playwright() as p:
    for theme, tag in (("dark", "dark"), ("light", "white")):
        b, page, errs = boot(p, theme)
        check(page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]") == ["41", "vela-v41"], f"[{tag}] version 41 / cache vela-v41")
        check(page.evaluate("() => document.documentElement.dataset.theme") == theme, f"[{tag}] theme applied")
        info = page.evaluate("""() => { const C = window.VELA_CATALOG; const e = C.findExercise('Incline Smith Machine Barbell Press');
          return { e, alias: (C.findExercise('incline smith machine press') || {}).name, alias2: (C.findExercise('Smith Machine Incline Press') || {}).name,
                   n: C.filterExercises({}).filter(x => x.name === 'Incline Smith Machine Barbell Press').length,
                   chest: C.filterExercises({ category: 'Chest', equipment: 'Smith' }).map(x => x.name), photo: !!C.photoFor('Incline Smith Machine Barbell Press') }; }""")
        e = info["e"] or {}
        check(e.get("category") == "Chest" and e.get("equipment") == "Smith" and e.get("tempo") == [3, 0, 1, 1], f"[{tag}] catalog entry: Chest / Smith / tempo 3-0-1-1", e)
        check(info["n"] == 1, f"[{tag}] exactly one entry in the library", info["n"])
        check(info["alias"] == NAME and info["alias2"] == NAME, f"[{tag}] similar names resolve to it", info)
        check(NAME in info["chest"], f"[{tag}] shows under Chest + Smith filter", info["chest"])
        check(info["photo"], f"[{tag}] has a photo entry")
        sw = page.evaluate("() => fetch('sw.js').then(r => r.text())")
        check('"vela-v41"' in sw and f"./img/exercises/{KEY}/0.webp" in sw and f"./img/exercises/{KEY}/1.webp" in sw, f"[{tag}] sw caches v41 + both frames")
        # open Chest, swap the incline press (index 1)
        page.locator('[data-testid="workout-tile-chest"]').tap(); page.wait_for_selector('[data-testid="exercise-stack"]'); page.wait_for_timeout(500)
        name1 = page.evaluate("() => window.VELA_DATA.get().workouts.find(w => w.id === 'chest').exercises[1].name")
        check("Incline" in name1, f"[{tag}] exercise 2 is an incline press", name1)
        page.evaluate("() => window.VELA_APP.openAlt ? window.VELA_APP.openAlt(1) : null")
        if not page.locator('[data-testid="exercise-picker"]').count():
            page.evaluate("() => { const b = document.createElement('button'); b.dataset.action = 'alt'; b.dataset.ex = '1'; document.getElementById('content').appendChild(b); b.click(); b.remove(); }")
        page.wait_for_selector('[data-testid="exercise-picker"]'); page.wait_for_timeout(500)
        item = page.locator(f'[data-testid="picker-item-{KEY}"]')
        check(item.count() == 1, f"[{tag}] appears in the Swap picker for the incline press (Chest)")
        item.scroll_into_view_if_needed(); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / f"picker-{tag}.png"))
        page.locator('[data-testid="picker-search"]').fill("incline smith"); page.wait_for_timeout(400)
        check(page.locator('[data-testid^="picker-item-"]').count() >= 1 and item.count() == 1, f"[{tag}] search 'incline smith' finds it")
        page.screenshot(path=str(SHOTS / f"picker-search-{tag}.png"))
        item.tap(); page.wait_for_timeout(800)
        new1 = page.evaluate("() => window.VELA_DATA.get().workouts.find(w => w.id === 'chest').exercises[1]")
        check(new1["name"] == NAME and new1.get("tempo") == [3, 0, 1, 1], f"[{tag}] swapped in with tempo 3-0-1-1", [new1.get("name"), new1.get("tempo")])
        card = page.locator('[data-testid="exercise-stack"] > *').nth(1)
        page.evaluate("() => { const cards = document.querySelectorAll('[data-testid=\"exercise-stack\"] > *'); const c = cards[1]; const host = document.getElementById('content'); if (c) host.scrollTop += c.getBoundingClientRect().top - 150; }")
        page.wait_for_timeout(600)
        loaded = page.evaluate(f"() => [...document.querySelectorAll('img[src*=\"{KEY}\"]')].map(i => i.complete && i.naturalWidth)")
        check(len(loaded) >= 1 and all(loaded), f"[{tag}] card photo frames load", loaded)
        page.screenshot(path=str(SHOTS / f"workout-card-{tag}.png"))
        check(not errs, f"[{tag}] no page errors", errs)
        b.close()
print("FAILS:", fails)
httpd.shutdown()
