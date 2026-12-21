"""VELA v52 (draft): Jeff Willet (Max-OT Week-2) session warm-up.
One warm-up per workout session, auto-scaled from the first exercise's working weight,
strictly separate from working-set volume/PRs/overload. Demo data only. Screenshots: 390x844."""
import functools, http.server, json, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-warmup-draft-shots"))
SHOTS.mkdir(parents=True, exist_ok=True)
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

def boot(p, theme="dark"):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(
        viewport={"width": 390, "height": 844},
        screen={"width": 390, "height": 844},
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
        user_agent=UA,
        service_workers="block",
    )
    c.add_init_script(
        "try { if (!sessionStorage.getItem('t')) { localStorage.setItem('vela-theme-v1', '%s'); sessionStorage.setItem('t', '1'); } } catch (e) {}" % theme
    )
    page = c.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')
    page.wait_for_timeout(400)
    return b, page, errs

def open_workout(page, wid):
    page.locator('[data-testid="tab-home"]').tap()
    page.wait_for_timeout(250)
    page.locator(f'[data-testid="workout-tile-{wid}"]').tap()
    page.wait_for_selector('[data-testid="exercise-stack"]')
    page.wait_for_timeout(450)

def no_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")

with sync_playwright() as p:
    b, page, errs = boot(p, "dark")

    # 1. Version & cache check
    v = page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]")
    check(v == ["52", "vela-v52"], "version 52 / cache vela-v52", v)
    check('"vela-v52"' in page.evaluate("() => fetch('sw.js').then(r => r.text())"), "sw.js matches vela-v52")

    # 2. Exact Jeff Willet protocol checks
    proto = page.evaluate("""() => ({
      bench285: window.VELA_DATA.computeWarmupSets(285, 5).map(s => [s.reps, s.weight, s.kind, s.restSec]),
      kg100: window.VELA_DATA.computeWarmupSets(100, 2.5).map(s => [s.reps, s.weight]),
      kg80: window.VELA_DATA.computeWarmupSets(80, 2.5).map(s => [s.reps, s.weight]),
      kg60: window.VELA_DATA.computeWarmupSets(60, 2.5).map(s => [s.reps, s.weight]),
      zero: window.VELA_DATA.computeWarmupSets(0, 2.5).map(s => [s.reps, s.weight, s.pct]),
    })""")
    check(
        proto["bench285"] == [
            [12, 135, "Warm-up", 120],
            [10, 135, "Warm-up", 120],
            [6, 185, "Warm-up", 120],
            [3, 225, "Acclimation", 150],
            [1, 255, "Acclimation", 180],
        ],
        "exact Jeff Willet sample bench ramp (285 lb -> 12x135, 10x135, 6x185, 3x225, 1x255, 2m/2-3m rest)",
        proto["bench285"],
    )
    check(proto["kg100"] == [[12, 47.5], [10, 47.5], [6, 65], [3, 80], [1, 90]], "100 kg rounds cleanly to 2.5 kg steps", proto["kg100"])
    check(proto["kg80"] == [[12, 37.5], [10, 37.5], [6, 52.5], [3, 62.5], [1, 72.5]], "80 kg rounds cleanly to 2.5 kg steps", proto["kg80"])
    check(proto["kg60"] == [[12, 27.5], [10, 27.5], [6, 40], [3, 47.5], [1, 52.5]], "60 kg rounds cleanly to 2.5 kg steps", proto["kg60"])
    check(all(w is None for _, w, _ in proto["zero"]), "0 kg target falls back to percentages cleanly", proto["zero"])

    # 3. Open Chest workout (has 3+ exercises)
    open_workout(page, "chest")
    ex_count = page.locator('[data-testid^="exercise-card-"]').count()
    wu_count = page.locator('[data-testid="warmup-card"]').count()
    check(ex_count >= 3, "workout has 3+ exercises", ex_count)
    check(wu_count == 1, "exactly ONE warm-up card per workout session", wu_count)

    first_ex = page.evaluate("() => window.VELA_DATA.workoutById('chest').exercises[0].name")
    wu_sub = page.locator('[data-testid="warmup-exercise"]').inner_text()
    check(first_ex in wu_sub, "warm-up card is tied to the session's first exercise", wu_sub)

    # 4. Set target working weight to 80 kg live & check input keeps focus + weights update live
    inp = page.locator('[data-testid="warmup-weight-input"]')
    inp.click()
    inp.fill("80")
    page.wait_for_timeout(150)
    still_focused = page.evaluate("() => document.activeElement && document.activeElement.dataset.warmupWeight !== undefined")
    check(still_focused, "working weight input keeps focus while typing")
    row_texts = [page.locator(f'[data-testid="warmup-row-{i}"]').inner_text() for i in range(5)]
    check("12 reps × 37.5 kg" in row_texts[0] and "10 reps × 37.5 kg" in row_texts[1] and "6 reps × 52.5 kg" in row_texts[2] and "3 reps × 62.5 kg" in row_texts[3] and "1 rep × 72.5 kg" in row_texts[4],
          "live target weight update recalculates all 5 sets", row_texts)
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    page.wait_for_timeout(150)

    # 5. Check off 2 sets and verify progress pill & zero pollution of stats
    page.locator('[data-testid="warmup-check-0"]').tap()
    page.locator('[data-testid="warmup-check-1"]').tap()
    page.wait_for_timeout(200)
    check(page.locator('[data-testid="warmup-progress"]').inner_text().strip() == "2/5", "progress shows 2/5 after checking 2 sets")
    check(no_overflow(page), "no horizontal overflow in dark theme")

    # Screenshot 1: Dark theme, expanded warm-up with 2/5 checked
    page.screenshot(path=str(SHOTS / "01-warmup-expanded-dark.png"))

    # 6. Verify Jeff Willet tip dialog opens and shows tips.js content
    page.locator('[data-testid="warmup-tip-btn"]').tap()
    page.wait_for_selector('[data-testid="warmup-tip-dialog"]')
    tip_txt = page.locator('[data-testid="warmup-tip-dialog"]').inner_text()
    check("Jeff Willet" in tip_txt and "Warm up, don’t tire out" in tip_txt and "Don’t warm up the same muscle twice" in tip_txt,
          "warm-up tip dialog shows Jeff Willet advice from tips.js")
    page.locator('[data-testid="warmup-tip-close"]').tap()
    page.wait_for_selector('[data-testid="warmup-tip-dialog"]', state="detached")

    # 7. Verify warm-up rest timer pill launches VELA's rest timer
    page.locator('[data-testid="warmup-rest-3"]').tap()
    page.wait_for_selector('[data-testid="rest-timer"]')
    rest_txt = page.locator('[data-testid="rest-timer"]').inner_text()
    check("2:30" in rest_txt or "2:29" in rest_txt, "warm-up rest pill launches rest timer (150s for set 4)", rest_txt)
    page.locator('[data-action="skip-rest"]').first.tap()
    page.wait_for_timeout(250)

    # 8. Capture stats BEFORE completing all warm-up sets
    stats_before = page.evaluate("""() => {
      const D = window.VELA_DATA;
      const w = D.workoutById('chest');
      const ex = w.exercises[0];
      return {
        wVol: D.workoutVolume(w),
        exVol: D.exerciseVolume(ex),
        pb: D.personalBestWeight(ex.key),
        histLen: D.getHistory(ex.key).length,
        overload: D.exerciseOverloadSummary(ex, w.sessionId),
        doneSets: ex.sets.filter(s => s.done).length,
      };
    }""")

    # Complete remaining 3 warm-up sets -> should auto-collapse to Done · 5/5
    for idx in (2, 3, 4):
        page.locator(f'[data-testid="warmup-check-{idx}"]').tap()
        page.wait_for_timeout(120)

    check(page.locator('[data-testid="warmup-progress"]').inner_text().strip() == "Done · 5/5", "progress shows Done · 5/5")
    check(page.locator('[data-testid="warmup-body"]').count() == 0, "warm-up auto-collapses when all 5 sets are done")

    # Screenshot 3: Completed/collapsed state showing first exercise's working sets cleanly below
    page.screenshot(path=str(SHOTS / "03-warmup-completed-collapsed.png"))

    stats_after = page.evaluate("""() => {
      const D = window.VELA_DATA;
      const w = D.workoutById('chest');
      const ex = w.exercises[0];
      return {
        wVol: D.workoutVolume(w),
        exVol: D.exerciseVolume(ex),
        pb: D.personalBestWeight(ex.key),
        histLen: D.getHistory(ex.key).length,
        overload: D.exerciseOverloadSummary(ex, w.sessionId),
        doneSets: ex.sets.filter(s => s.done).length,
      };
    }""")
    check(stats_before == stats_after, "working-set volume, PRs, history, and overload are 100% untouched by warm-up sets", (stats_before, stats_after))

    # 9. Verify Skip button & expand/collapse toggle
    page.locator('[data-testid="warmup-header"]').tap()
    page.wait_for_timeout(150)
    check(page.locator('[data-testid="warmup-body"]').count() == 1, "tapping collapsed header expands warm-up again")
    page.locator('[data-testid="warmup-skip"]').tap()
    page.wait_for_timeout(150)
    check(page.locator('[data-testid="warmup-body"]').count() == 0, "Skip collapses warm-up card")
    check(page.locator('[data-testid="warmup-progress"]').inner_text().strip() == "Done · 5/5", "completed warm-up stays Done even after Skip")

    check(not errs, "zero page errors in dark theme", errs)
    b.close()

    # 10. White/light theme verification + screenshot 2
    b2, page2, errs2 = boot(p, "light")
    open_workout(page2, "chest")
    inp2 = page2.locator('[data-testid="warmup-weight-input"]')
    inp2.click()
    inp2.fill("80")
    page2.evaluate("() => document.activeElement && document.activeElement.blur()")
    page2.locator('[data-testid="warmup-check-0"]').tap()
    page2.locator('[data-testid="warmup-check-1"]').tap()
    page2.wait_for_timeout(200)
    check(no_overflow(page2), "no horizontal overflow in white/light theme")
    page2.screenshot(path=str(SHOTS / "02-warmup-expanded-white.png"))

    # Test Skip on fresh workout
    page2.locator('[data-testid="warmup-skip"]').tap()
    page2.wait_for_timeout(150)
    check(page2.locator('[data-testid="warmup-progress"]').inner_text().strip() == "Skipped", "Skip shows Skipped on incomplete warm-up")
    check(not errs2, "zero page errors in white theme", errs2)
    b2.close()

httpd.shutdown()
if fails:
    print("\nFAILED:", len(fails))
    for f in fails:
        print(" -", f)
    raise SystemExit(1)
print("\nALL v52 WARM-UP CHECKS PASSED!")
