"""VELA v40 (draft): White theme. Functional checks + screenshots (demo data only)."""
import functools, http.server, json, os, socketserver, threading, datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-white-draft"))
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
URL = f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 54px !important; --safe-bottom: 34px !important; }"
DEMO = os.environ.get("DEMO", "1") == "1"

def boot(p, theme=None, w=390, h=844):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": w, "height": h}, screen={"width": w, "height": h}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA)
    if theme:
        c.add_init_script("try { if (!sessionStorage.getItem('t')) { localStorage.setItem('vela-theme-v1', '%s'); sessionStorage.setItem('t', '1'); } } catch (e) {}" % theme)
    page = c.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')
    page.wait_for_timeout(700)
    return b, c, page, errs

def ymd(delta):
    return (datetime.date.today() + datetime.timedelta(days=delta)).isoformat()

def seed_demo(page):
    page.evaluate("""(days) => {
      const D = window.VELA_DATA;
      const w = [84.2, 83.9, 83.6, 83.8, 83.1, 82.9, 82.6, 82.8, 82.2, 81.9, 81.7, 81.4];
      days.forEach((d, i) => D.logBodyWeight(w[i], d));
      D.saveNow();
      const F = window.VELA_FOOD;
      const t = days[days.length - 1];
      const mk = (id, name, brand, k, p, c, f) => ({ id, name, brand, source: 'custom', per100: { kcal: k, p, c, f }, serving: { g: 100, label: '100 g' } });
      try {
        F.logFood(t, 'breakfast', mk('demo-oats', 'Rolled oats', 'Demo', 372, 13, 60, 7), 80, 'g');
        F.logFood(t, 'breakfast', mk('demo-skyr', 'Skyr natural', 'Demo', 63, 11, 4, 0.2), 250, 'g');
        F.logFood(t, 'lunch', mk('demo-chicken', 'Chicken breast', 'Demo', 120, 23, 0, 2.6), 200, 'g');
        F.logFood(t, 'lunch', mk('demo-rice', 'Basmati rice', 'Demo', 350, 8, 77, 1), 90, 'g');
      } catch (e) { window.__foodErr = String(e); }
    }""", [ymd(-i * 7) for i in range(11, -1, -1)])

def seed_history(page):
    page.evaluate("""(dates) => {
      const D = window.VELA_DATA, st = D.get();
      const seen = new Set();
      (st.workouts || []).forEach((w) => (w.exercises || []).forEach((ex) => {
        const key = ex.key; if (!key || seen.has(key)) return; seen.add(key);
        const base = Number(ex.suggestedWeight) || 20, reps = Number(ex.suggestedReps) || 10;
        st.history[key] = dates.map((d, i) => ({
          date: d, datetime: d + 'T17:30:00.000Z', workout: w.name, workoutId: w.id, week: 1, programId: st.activeProgramId,
          sessionId: 'demo-' + key + '-' + i,
          sets: [0, 1, 2].map((k) => ({ reps: reps - (k === 2 ? 1 : 0), weight: Math.max(2.5, base - (dates.length - 1 - i) * 2.5) })),
        })).reverse();
        st.lastLogged[key] = { reps: reps, weight: Math.max(2.5, base) };
      }));
      st.sessions = st.sessions || [];
      dates.forEach((d, i) => st.sessions.unshift({ programId: st.activeProgramId, workoutId: 'chest', workoutName: 'Chest', week: 1, sessionId: 'demo-s-' + i, date: d, datetime: d + 'T17:30:00.000Z', durationMs: 3400000 + i * 60000, volumeKg: 3200 + i * 420, completed: true, finished: true }));
      D.saveNow();
    }""", [ymd(-i * 7 - 2) for i in range(5, -1, -1)])

def shot(page, name):
    page.wait_for_timeout(350)
    page.screenshot(path=str(SHOTS / name))

def tap_tab(page, t):
    page.evaluate("(t) => document.querySelector('[data-testid=\"tab-' + t + '\"]').click()", t)
    page.wait_for_timeout(700)

with sync_playwright() as p:
    # ---- defaults: Dark unless chosen; no flash (attribute set before first paint)
    b, c, page, errs = boot(p)
    check(page.evaluate("() => document.documentElement.getAttribute('data-theme')") == "dark", "default theme is dark")
    check(page.evaluate("() => localStorage.getItem('vela-theme-v1')") is None, "nothing stored until the user picks")
    check(page.evaluate("() => document.querySelector('meta[name=theme-color]').content") == "#07111F", "dark theme-color unchanged")
    check(page.evaluate("() => document.querySelector('meta[name=apple-mobile-web-app-status-bar-style]').content") == "black-translucent", "dark status bar style unchanged")
    check(page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]") == ["40", "vela-v40"], "version 40 / cache vela-v40")
    if DEMO: seed_demo(page); seed_history(page)
    page.evaluate("() => window.VELA_APP.render()"); page.wait_for_timeout(500)
    shot(page, "home-dark.png")
    # data fingerprint before switching
    before = page.evaluate("() => localStorage.getItem('vela-fitness-v1')")
    foodb = page.evaluate("() => localStorage.getItem('vela-food-v1')")
    # ---- settings: switch to White
    tap_tab(page, "settings")
    check(page.locator('[data-testid="theme-seg"]').count() == 1, "Appearance switch is in Settings")
    check(page.locator('[data-testid="theme-dark"]').get_attribute("aria-pressed") == "true", "Dark is selected by default")
    page.locator('[data-testid="theme-light"]').tap(); page.wait_for_timeout(300)
    check(page.evaluate("() => document.documentElement.getAttribute('data-theme')") == "light", "tapping White applies it live")
    check(page.evaluate("() => localStorage.getItem('vela-theme-v1')") == "light", "choice saved in localStorage")
    check(page.evaluate("() => document.querySelector('meta[name=theme-color]').content") in ("#F3F6FA", "#E8E4DF"), "light theme-color meta (v47: warm greige #E8E4DF)")
    check(page.evaluate("() => document.querySelector('meta[name=apple-mobile-web-app-status-bar-style]').content") == "default", "light status bar style = default (dark content)")
    check(page.evaluate("() => getComputedStyle(document.body).backgroundColor") in ("rgb(243, 246, 250)", "rgb(232, 228, 223)"), "page background is light (v47: warm greige)")
    shot(page, "settings-white.png")
    page.evaluate("() => { document.getElementById('content').scrollTop = 0; }")
    # data untouched by switching theme
    after_food = page.evaluate("() => localStorage.getItem('vela-food-v1')")
    check(after_food == foodb, "food data identical after switching theme")
    d0 = json.loads(before); d1 = json.loads(page.evaluate("() => localStorage.getItem('vela-fitness-v1')"))
    for k in ("history", "sessions", "checkIns"):
        check(d0.get(k) == d1.get(k), "state." + k + " identical after switching theme")
    # reload: no flash, theme applied from first paint
    page.add_init_script("document.addEventListener('DOMContentLoaded', () => { window.__themeAtDCL = document.documentElement.getAttribute('data-theme'); });")
    page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS); page.wait_for_timeout(700)
    check(page.evaluate("() => window.__themeAtDCL") == "light", "theme applied before first paint after reload")
    check(page.evaluate("() => window.VELA_THEME.get()") == "light", "choice persists across reload")
    # ---- White screens
    tap_tab(page, "home"); shot(page, "home-white.png")
    page.evaluate("() => { document.getElementById('content').scrollTop = 520; }"); shot(page, "home-white-scrolled.png")
    page.evaluate("() => { document.getElementById('content').scrollTop = 0; }")
    tap_tab(page, "program"); shot(page, "program-white.png")
    page.evaluate("() => { document.getElementById('content').scrollTop = 420; }"); shot(page, "program-white-scrolled.png")
    page.evaluate("() => { document.getElementById('content').scrollTop = 0; }")
    tap_tab(page, "progress"); shot(page, "history-white.png")
    page.evaluate("() => { document.getElementById('content').scrollTop = 520; }"); shot(page, "history-white-scrolled.png")
    page.evaluate("() => { const b = document.querySelector('[data-action=\"open-progress-ex\"]'); if (b) b.click(); }"); page.wait_for_timeout(800)
    shot(page, "history-exercise-white.png")
    page.evaluate("() => window.VELA_APP.closeSheet && window.VELA_APP.closeSheet()"); page.wait_for_timeout(400)
    tap_tab(page, "home")
    page.evaluate("() => { const b = document.querySelector('[data-action=\"weight-history\"]'); if (b) b.click(); }"); page.wait_for_timeout(800)
    shot(page, "weight-history-white.png")
    page.evaluate("() => window.VELA_APP.closeSheet && window.VELA_APP.closeSheet()"); page.wait_for_timeout(400)
    tap_tab(page, "checkin"); shot(page, "checkin-white.png")
    tap_tab(page, "home")
    # food tracker
    page.evaluate("() => document.querySelector('[data-food=\"open\"]').click()"); page.wait_for_timeout(800)
    shot(page, "food-white.png")
    page.evaluate("() => { document.getElementById('content').scrollTop = 400; }"); shot(page, "food-white-scrolled.png")
    page.evaluate("() => window.VELA_APP.render && 0")
    page.evaluate("() => document.querySelector('[data-testid=\"add-food-dinner\"], [data-testid=\"add-food-breakfast\"]').click()"); page.wait_for_timeout(800)
    shot(page, "food-add-white.png")
    page.evaluate("() => window.VELA_APP.closeSheet && window.VELA_APP.closeSheet()")
    page.evaluate("() => { const b = document.querySelector('[data-action=\"food-back\"]'); if (b) b.click(); }"); page.wait_for_timeout(600)
    # workout with sets tracking
    page.evaluate("() => { window.VELA_APP.view !== 'home' && document.querySelector('[data-testid=\"tab-home\"]').click(); }"); page.wait_for_timeout(500)
    page.locator('[data-action="open-workout"]').first.tap(); page.wait_for_selector('[data-testid="exercise-stack"]'); page.wait_for_timeout(600)
    shot(page, "workout-white.png")
    page.locator('[data-testid="set-chip-0-0"]').tap(); page.wait_for_selector('[data-testid="sets-tracking"]'); page.wait_for_timeout(600)
    shot(page, "sets-tracking-white.png")
    page.locator('[data-testid="reps-input"]').fill("8")
    page.locator('[data-testid="weight-input"]').fill("65")
    page.locator('[data-testid="track-reps"]').tap(); page.wait_for_timeout(900)
    shot(page, "workout-tracked-white.png")
    # rest timer
    shot(page, "rest-white.png")
    page.locator('[data-testid="rest-handle"]').tap(); page.wait_for_timeout(600)
    check(page.locator('[data-testid="rest-mini"]').is_visible(), "minimised rest bar visible in White")
    shot(page, "rest-mini-white.png")
    b.close()
print("FAILS:", fails)
httpd.shutdown()
