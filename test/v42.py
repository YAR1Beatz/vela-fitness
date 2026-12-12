"""VELA v42 (draft): new start + end illustrations: Machine Chest Press (Everkinetic, CC BY-SA 3.0) and Pec Deck (original straight-arm pec fly drawing made for VELA). Checks + screenshots (demo data only)."""
import functools, http.server, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v42-draft"))
SHOTS.mkdir(parents=True, exist_ok=True)
fails = []
EX = {"Pec Deck": "pec-deck", "Machine Chest Press": "machine-chest-press"}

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

def scroll_to_card(page, idx):
    page.evaluate("""(i) => { const cards = document.querySelectorAll('[data-testid="exercise-stack"] > *'); const c = cards[i]; const host = document.getElementById('content'); if (c) host.scrollTop += c.getBoundingClientRect().top - 150; }""", idx)
    page.wait_for_timeout(700)

with sync_playwright() as p:
    for theme, tag in (("dark", "dark"), ("light", "white")):
        b, page, errs = boot(p, theme)
        check(page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]") == ["42", "vela-v42"], f"[{tag}] version 42 / cache vela-v42")
        check(page.evaluate("() => document.documentElement.dataset.theme") == theme, f"[{tag}] theme applied")
        sw = page.evaluate("() => fetch('sw.js').then(r => r.text())")
        check('"vela-v42"' in sw, f"[{tag}] sw cache vela-v42")
        credits = page.evaluate("() => fetch('app.js').then(r => r.text())")
        check(credits.count("Incline Smith Machine Barbell Press and Machine Chest Press use Everkinetic") == 2, f"[{tag}] Settings credits: Machine Chest Press = Everkinetic (2 credit blocks)")
        check(credits.count("Pec Deck uses an original line drawing made for VELA") == 2, f"[{tag}] Settings credits: Pec Deck = original drawing for VELA (2 credit blocks)")
        check("Pec Deck and Machine Chest Press use Everkinetic" not in credits, f"[{tag}] Pec Deck no longer credited to Everkinetic")
        for name, slug in EX.items():
            ph = page.evaluate("(n) => window.VELA_CATALOG.photoFor(n)", name) or {}
            check(ph.get("frames") == [f"img/exercises/{slug}/0.webp", f"img/exercises/{slug}/1.webp"], f"[{tag}] {name}: two frames (start + end)", ph.get("frames"))
            if slug == "machine-chest-press":
                check(ph.get("author") == "Everkinetic" and ph.get("license") == "CC BY-SA 3.0" and "Machine_bench_press_1.svg" in ph.get("source_url", ""), f"[{tag}] {name}: Everkinetic CC BY-SA 3.0 credit", ph)
            else:
                check(ph.get("author") == "VELA" and ph.get("license") == "Original drawing made for VELA" and ph.get("source_url") == "" and ph.get("kind") == "illustration", f"[{tag}] {name}: original drawing made for VELA, no third-party credit", ph)
            check(f"./img/exercises/{slug}/0.webp" in sw and f"./img/exercises/{slug}/1.webp" in sw, f"[{tag}] {name}: sw caches both frames")
            dims = page.evaluate("""(s) => Promise.all([0, 1].map(i => new Promise(r => { const im = new Image(); im.onload = () => r([im.naturalWidth, im.naturalHeight]); im.onerror = () => r(null); im.src = 'img/exercises/' + s + '/' + i + '.webp?v42'; })))""", slug)
            check(dims == [[600, 338], [600, 338]], f"[{tag}] {name}: frames load at 600x338 like the other illustrations", dims)
        attrib = (ROOT / "img/exercises/ATTRIBUTION.md").read_text()
        check("Machine_bench_press_1.svg" in attrib and "Butterfly_machine" not in attrib and "Girl_doing_chest_press_machine_exercise" not in attrib and "| Pec Deck | exact (illustration) | VELA | Original drawing made for VELA |" in attrib, f"[{tag}] ATTRIBUTION.md updated")

        page.locator('[data-testid="workout-tile-chest"]').tap(); page.wait_for_selector('[data-testid="exercise-stack"]'); page.wait_for_timeout(500)
        names = page.evaluate("() => window.VELA_DATA.get().workouts.find(w => w.id === 'chest').exercises.map(e => e.name)")
        check("Cable Fly" in names and "Machine Chest Press" in names, f"[{tag}] chest day has Cable Fly + Machine Chest Press", names)
        fly, mcp = names.index("Cable Fly"), names.index("Machine Chest Press")
        # swap Cable Fly -> Pec Deck through the picker
        page.evaluate("(i) => { const b = document.createElement('button'); b.dataset.action = 'alt'; b.dataset.ex = String(i); document.getElementById('content').appendChild(b); b.click(); b.remove(); }", fly)
        page.wait_for_selector('[data-testid="exercise-picker"]'); page.wait_for_timeout(500)
        for name, slug in EX.items():
            check(page.locator(f'[data-testid="picker-item-{slug}"]').count() == 1, f"[{tag}] {name} is in the Swap picker")
        item = page.locator('[data-testid="picker-item-pec-deck"]')
        item.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        thumbs = page.evaluate("() => [...document.querySelectorAll('[data-testid=\"exercise-picker\"] img')].filter(i => /pec-deck|machine-chest-press/.test(i.src)).map(i => i.complete && i.naturalWidth > 0)")
        check(len(thumbs) >= 1 and all(thumbs), f"[{tag}] picker thumbnails load", thumbs)
        page.screenshot(path=str(SHOTS / f"picker-{tag}.png"))
        page.locator('[data-testid="picker-search"]').fill("chest press"); page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / f"picker-search-chest-press-{tag}.png"))
        page.locator('[data-testid="picker-search"]').fill("pec deck"); page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / f"picker-search-pec-deck-{tag}.png"))
        item.tap(); page.wait_for_timeout(800)
        names2 = page.evaluate("() => window.VELA_DATA.get().workouts.find(w => w.id === 'chest').exercises.map(e => e.name)")
        check(names2[fly] == "Pec Deck", f"[{tag}] swapped Cable Fly -> Pec Deck", names2)
        for name, slug, idx in (("Pec Deck", "pec-deck", fly), ("Machine Chest Press", "machine-chest-press", mcp)):
            scroll_to_card(page, idx)
            loaded = page.evaluate(f"() => [...document.querySelectorAll('img[src*=\"{slug}/\"]')].map(i => i.complete && i.naturalWidth)")
            check(len(loaded) >= 1 and all(loaded), f"[{tag}] {name} card frames load", loaded)
            page.screenshot(path=str(SHOTS / f"workout-card-{slug}-{tag}.png"))
        check(not errs, f"[{tag}] no page errors", errs)
        b.close()
print("FAILS:", fails)
httpd.shutdown()
