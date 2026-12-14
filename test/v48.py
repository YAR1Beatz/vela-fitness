"""VELA v48 (draft): swaps last one session; Lineups sheet (save / load / reset / delete with confirm).
Demo data only. Screenshots: 390x844."""
import functools, http.server, json, os, re, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v48-draft")); SHOTS.mkdir(parents=True, exist_ok=True)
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

def boot(p, theme="light"):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA, service_workers="block")
    c.add_init_script("try { if (!sessionStorage.getItem('t')) { localStorage.setItem('vela-theme-v1', '%s'); sessionStorage.setItem('t', '1'); } } catch (e) {}" % theme)
    page = c.new_page(); errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap(); page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS); page.wait_for_selector('[data-testid="tab-home"]'); page.wait_for_timeout(400)
    return b, page, errs

def reload(page):
    page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]'); page.wait_for_timeout(500)

def open_workout(page, wid):
    page.evaluate("() => window.VELA_APP.render && 0")
    page.locator('[data-testid="tab-home"]').tap(); page.wait_for_timeout(300)
    page.locator(f'[data-testid="workout-tile-{wid}"]').tap()
    page.wait_for_selector('[data-testid="exercise-stack"]'); page.wait_for_timeout(500)

def names(page, wid):
    return page.evaluate("(w) => window.VELA_DATA.workoutById(w).exercises.map(e => e.name)", wid)

def info(page, wid, i):
    return page.evaluate("([w, i]) => { const e = window.VELA_DATA.workoutById(w).exercises[i]; return { name: e.name, sets: e.sets.length, range: e.repsRange, pr: e.programReps, sr: e.suggestedReps }; }", [wid, i])

def swap(page, wid, i, name):
    page.evaluate("([w, i, n]) => { window.VELA_DATA.swapExercise(w, i, { name: n }); window.VELA_APP.render(); }", [wid, i, name])
    page.wait_for_timeout(250)

def log_set(page, wid, i, reps, kg):
    page.evaluate("""([wid, i, reps, kg]) => { const D = window.VELA_DATA; const w = D.workoutById(wid); D.ensureSession(w); const ex = w.exercises[i];
      ex.sets[0] = { reps, weight: kg, repsText: String(reps), weightText: String(kg), done: true };
      D.upsertSessionHistory(w); D.saveNow(); window.VELA_APP.render(); }""", [wid, i, reps, kg])
    page.wait_for_timeout(250)

def sheet_open(page):
    return page.locator('[data-testid="lineups-sheet"]').count() == 1

def open_sheet(page):
    page.locator('[data-testid="lineups-btn"]').tap(); page.wait_for_selector('[data-testid="lineups-sheet"]'); page.wait_for_timeout(300)

def hist_json(page):
    # every logged set of every exercise, keyed by session (advanceWeek re-stamps entry times, so those are left out)
    return page.evaluate("() => JSON.stringify(Object.entries(window.VELA_DATA.get().history).sort().map(([k, l]) => [k, l.map(h => [h.sessionId, h.workoutId, h.sets]).sort()]))")

BACK = ["Lat Pulldown", "Seated Cable Row", "Single-Arm Dumbbell Row", "Face Pull", "Straight-Arm Pulldown", "Back Extension"]

with sync_playwright() as p:
    b, page, errs = boot(p, "light")
    v = page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]")
    check(int(v[0]) >= 48 and v[1] == "vela-v" + v[0], "version 48+ / matching cache", v)
    check(('"vela-v%s"' % v[0]) in page.evaluate("() => fetch('sw.js').then(r => r.text())"), "sw.js cache matches the app version")
    check(names(page, "back") == BACK, "Bro Split Back starts with the program's exercises", names(page, "back"))

    # ---- 1. a swap lasts one session ----
    open_workout(page, "back")
    check(page.locator('[data-testid="lineups-btn"]').count() == 1 and page.locator('[data-testid="lineups-count"]').count() == 0, "Lineups button is in the workout, no count badge yet")
    swap(page, "back", 1, "Chest-Supported Row"); swap(page, "back", 3, "Reverse Pec Deck (Machine)")
    check(page.locator('[data-testid="lineups-count"]').inner_text() == "2", "Lineups button shows 2 swaps")
    s1 = info(page, "back", 1)
    check(s1["name"] == "Chest-Supported Row" and s1["sets"] == 3 and s1["pr"] == 8 and s1["sr"] == 8 and s1["range"] == "", "swap keeps the slot's 3 sets x 8 reps (v46 rule)", s1)
    page.locator('[data-ex-block="1"]').evaluate("e => e.scrollIntoView({block: 'start'})"); page.evaluate("() => { document.getElementById('content').scrollTop -= 90; }"); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "1-session-with-swap.png"))
    page.evaluate("() => { document.getElementById('content').scrollTop = 0; }"); page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / "2a-lineups-button-with-count.png"))
    log_set(page, "back", 1, 8, 40)                      # logged on the swapped-in exercise
    log_set(page, "back", 0, 8, 50)                      # and on an untouched one
    hist_before = hist_json(page)
    arrows_ok = page.evaluate("() => { const D = window.VELA_DATA; const w = D.workoutById('back'); return D.setOverload(w.exercises[1], 0, w.sessionId); }")
    page.evaluate("() => { window.VELA_DATA.advanceWeek(); window.VELA_APP.render(); }"); page.wait_for_timeout(300)
    check(names(page, "back") == BACK, "next week: every slot is back to the program's exercise", names(page, "back"))
    check(all(info(page, "back", i)["sets"] == 3 for i in range(6)), "next week: sets are the program's")
    check(hist_json(page) == hist_before, "logged history is exactly as it was (nothing lost or rewritten)")
    hk = page.evaluate("() => Object.keys(window.VELA_DATA.get().history).filter(k => /chest-supported-row|lat-pulldown/.test(k))")
    check(len(hk) == 2, "history of the swapped-in exercise is still there", hk)
    check(page.evaluate("() => window.VELA_DATA.currentSwaps('back').length") == 0, "no swaps are active in the new session")
    ls = page.evaluate("() => window.VELA_DATA.lastSwapsFor('back')")
    check(ls and [(x["from"], x["to"]) for x in ls["swaps"]] == [("Seated Cable Row", "Chest-Supported Row"), ("Face Pull", "Reverse Pec Deck (Machine)")], "last session's swaps are remembered", ls)
    # a reload keeps this
    reload(page)
    check(names(page, "back") == BACK, "still the originals after a reload")
    open_workout(page, "back")
    page.locator('[data-ex-block="1"]').evaluate("e => e.scrollIntoView({block: 'start'})"); page.evaluate("() => { document.getElementById('content').scrollTop -= 90; }"); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "4-next-week-originals.png"))
    page.evaluate("() => { document.getElementById('content').scrollTop = 0; }"); page.wait_for_timeout(200)

    # ---- 2. Lineups sheet ----
    open_sheet(page)
    check(page.locator('[data-testid="lineups-close"]').count() == 1, "sheet has a × close button")
    check(page.locator('[data-testid="lineup-last"]').count() == 1 and "Chest-Supported Row" in page.locator('[data-testid="lineup-last"]').inner_text(), "sheet offers \u201cLast session's swaps\u201d")
    check(page.locator('[data-testid="lineup-save"]').is_disabled() and page.locator('[data-testid="lineup-reset"]').is_disabled(), "with nothing swapped, Save and Reset are disabled")
    page.locator('[data-testid="lineup-load-last"]').tap(); page.wait_for_timeout(500)
    check(not sheet_open(page), "loading closes the sheet")
    check(names(page, "back")[1] == "Chest-Supported Row" and names(page, "back")[3] == "Reverse Pec Deck (Machine)", "Load last session's swaps applies them to this session", names(page, "back"))
    check(info(page, "back", 1)["sets"] == 3 and info(page, "back", 1)["pr"] == 8, "loaded swap keeps the slot's sets and reps", info(page, "back", 1))
    # save, rename-less (auto name)
    open_sheet(page)
    check(page.locator('[data-testid="lineups-current"] li').count() == 2, "sheet lists the 2 current swaps")
    page.locator('[data-testid="lineup-save"]').tap(); page.wait_for_selector('[data-testid="lineups-sheet"]'); page.wait_for_timeout(400)
    lu = page.evaluate("() => window.VELA_DATA.listLineups('back')")
    check(len(lu) == 1 and re.match(r"^Lineup \d{1,2} \w{3}$", lu[0]["name"]) is not None and len(lu[0]["swaps"]) == 2, "saved with an automatic date name", lu)
    # save a second one with a typed name (different swaps)
    page.locator('[data-action="close-sheet"]').first.tap(); page.wait_for_timeout(300)
    swap(page, "back", 1, "Seated Cable Row"); swap(page, "back", 3, "Face Pull")   # swap back by hand -> no active swaps
    check(page.evaluate("() => window.VELA_DATA.currentSwaps('back').length") == 0, "swapping an exercise back to the program's one clears the swap")
    swap(page, "back", 4, "Dumbbell Pullover")
    open_sheet(page)
    page.locator('[data-testid="lineup-name"]').fill("Pullover day")
    page.locator('[data-testid="lineup-save"]').tap(); page.wait_for_timeout(400)
    names_saved = [l["name"] for l in page.evaluate("() => window.VELA_DATA.listLineups('back')")]
    check(names_saved[0] == "Pullover day" and len(names_saved) == 2, "optional name is used", names_saved)
    page.screenshot(path=str(SHOTS / "3-lineups-sheet-saved.png"))
    # reset to program
    page.locator('[data-testid="lineup-reset"]').tap(); page.wait_for_timeout(500)
    check(names(page, "back") == BACK, "Reset to program puts the originals back", names(page, "back"))
    # load the auto-named one
    open_sheet(page)
    auto_id = [l["id"] for l in page.evaluate("() => window.VELA_DATA.listLineups('back')") if l["name"].startswith("Lineup ")][0]
    page.locator(f'[data-testid="lineup-load-{auto_id}"]').tap(); page.wait_for_timeout(500)
    n = names(page, "back")
    check(n[1] == "Chest-Supported Row" and n[3] == "Reverse Pec Deck (Machine)" and n[4] == "Straight-Arm Pulldown", "save -> reset -> load restores the saved swaps", n)
    check(all(info(page, "back", i)["sets"] == 3 for i in range(6)) and info(page, "back", 3)["pr"] == 15 and info(page, "back", 3)["sr"] == 15, "loaded swaps keep the slot's sets and reps (Face Pull slot: 3 x 15)", [info(page, "back", i) for i in (1, 3)])
    # load while another lineup is active replaces, not stacks
    open_sheet(page)
    pid = [l["id"] for l in page.evaluate("() => window.VELA_DATA.listLineups('back')") if l["name"] == "Pullover day"][0]
    page.locator(f'[data-testid="lineup-load-{pid}"]').tap(); page.wait_for_timeout(500)
    n = names(page, "back")
    check(n[1] == "Seated Cable Row" and n[3] == "Face Pull" and n[4] == "Dumbbell Pullover", "loading replaces the current swaps (originals first, then the lineup)", n)
    # logged slot is kept
    log_set(page, "back", 4, 12, 20)
    open_sheet(page)
    page.locator(f'[data-testid="lineup-load-{auto_id}"]').tap(); page.wait_for_timeout(500)
    n = names(page, "back")
    check(n[4] == "Dumbbell Pullover" and info(page, "back", 4)["sets"] == 3 and page.evaluate("() => window.VELA_DATA.workoutById('back').exercises[4].sets[0].done"), "a slot with logged sets is never replaced", n)
    check(n[1] == "Chest-Supported Row", "other slots still load", n)

    # ---- 3. delete needs a confirm ----
    open_sheet(page)
    before_n = len(page.evaluate("() => window.VELA_DATA.listLineups('back')"))
    page.locator(f'[data-testid="lineup-delete-{pid}"]').tap(); page.wait_for_timeout(400)
    check(page.locator(".dialog").count() == 1 and "Delete" in page.locator(".dialog").inner_text(), "delete asks for a confirm")
    check(len(page.evaluate("() => window.VELA_DATA.listLineups('back')")) == before_n, "nothing is deleted before confirming")
    page.locator('.dialog [data-action="close-sheet"]').tap(); page.wait_for_timeout(300)
    check(len(page.evaluate("() => window.VELA_DATA.listLineups('back')")) == before_n, "Cancel keeps the lineup")
    open_sheet(page)
    page.locator(f'[data-testid="lineup-delete-{pid}"]').tap(); page.wait_for_timeout(300)
    page.locator('.dialog [data-confirm="ok"]').tap(); page.wait_for_timeout(500)
    check(len(page.evaluate("() => window.VELA_DATA.listLineups('back')")) == before_n - 1, "Confirm deletes it")
    check(sheet_open(page) and page.locator(f'[data-testid="lineup-{pid}"]').count() == 0, "sheet comes back without the deleted lineup")
    page.locator('[data-testid="lineups-close"]').tap(); page.wait_for_timeout(300)
    check(not sheet_open(page), "× closes the sheet")

    # ---- 4. old saved swaps (no marker, v47 data): ignored for the next session, logs untouched ----
    page.evaluate("""() => { const D = window.VELA_DATA; D.resetSwaps('back'); const w = D.workoutById('back');
      // emulate a v47 swap: replace the exercise in place without an origin marker
      const ex = D.swapExercise('back', 2, { name: 'T-Bar Row' }); delete ex.origin; D.saveNow(); }""")
    check(page.evaluate("() => window.VELA_DATA.workoutById('back').exercises[2].name") == "T-Bar Row", "(setup) old-style swap in place")
    check(any(x["to"] == "T-Bar Row" and x["from"] == "Single-Arm Dumbbell Row" for x in page.evaluate("() => window.VELA_DATA.currentSwaps('back')")), "old-style swap is recognised from the program definition")
    hb = hist_json(page)
    page.evaluate("() => { window.VELA_DATA.advanceWeek(); }")
    check(names(page, "back") == BACK, "old-style swap is reverted for the next session", names(page, "back"))
    check(hist_json(page) == hb, "history unchanged by the migration")
    # user-added extra exercise is not treated as a swap
    page.evaluate("() => { window.VELA_DATA.addExercise('back', { name: 'Preacher Curl' }); }")
    page.evaluate("() => { window.VELA_DATA.advanceWeek(); }")
    check(names(page, "back")[-1] == "Preacher Curl" and len(names(page, "back")) == 7, "an exercise you added (not a swap) stays", names(page, "back"))
    page.evaluate("() => { const D = window.VELA_DATA; const w = D.workoutById('back'); D.removeExercise('back', 6); }")

    # ---- 5. per program ----
    page.evaluate("() => { window.VELA_DATA.switchProgram('max-ot'); }"); reload(page)
    check(page.evaluate("() => window.VELA_DATA.listLineups('maxot-back').length") == 0 and page.evaluate("() => window.VELA_DATA.listLineups('back').length") == 0, "lineups are per program (Max-OT has none)")
    open_workout(page, "maxot-back")
    ri = page.evaluate("() => window.VELA_DATA.workoutById('maxot-back').exercises.findIndex(e => e.name === 'Row Machine')")
    swap(page, "maxot-back", ri, "Hammer Curl")
    ex = info(page, "maxot-back", ri)
    check(ex["sets"] == 2 and ex["range"] == "4-6" and ex["pr"] == 6, "Max-OT swap keeps 2 sets x 4-6", ex)
    open_sheet(page); page.locator('[data-testid="lineup-save"]').tap(); page.wait_for_timeout(400)
    page.locator('[data-testid="lineup-reset"]').tap(); page.wait_for_timeout(500)
    check("Row Machine" in names(page, "maxot-back") and info(page, "maxot-back", ri)["sets"] == 2, "Max-OT reset restores Row Machine (2 sets)")
    open_sheet(page)
    lid = page.evaluate("() => window.VELA_DATA.listLineups('maxot-back')[0].id")
    page.locator(f'[data-testid="lineup-load-{lid}"]').tap(); page.wait_for_timeout(500)
    ex = info(page, "maxot-back", ri)
    check(ex["name"] == "Hammer Curl" and ex["sets"] == 2 and ex["range"] == "4-6" and ex["sr"] == 6, "Max-OT load keeps the slot's 2 sets x 4-6 reps", ex)
    # leaving a program puts its unlogged swaps back
    page.evaluate("() => { window.VELA_DATA.switchProgram('bro-split-4'); window.VELA_DATA.switchProgram('max-ot'); }")
    check("Row Machine" in names(page, "maxot-back"), "switching program drops unlogged swaps of the program you left", names(page, "maxot-back"))
    page.evaluate("() => window.VELA_DATA.switchProgram('bro-split-4')"); reload(page)

    # ---- 6. screenshots: button + sheet, light and dark ----
    open_workout(page, "back")
    swap(page, "back", 1, "Chest-Supported Row")
    page.evaluate("() => { document.getElementById('content').scrollTop = 0; }"); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "2-lineups-button.png"))
    page.locator('[data-testid="lineups-btn"]').tap(); page.wait_for_selector('[data-testid="lineups-sheet"]'); page.wait_for_timeout(400)
    page.screenshot(path=str(SHOTS / "3b-lineups-sheet-light.png"))
    page.locator('[data-testid="lineups-close"]').tap(); page.wait_for_timeout(300)
    page.evaluate("() => { document.documentElement.setAttribute('data-theme', 'dark'); }"); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "5-session-with-swap-dark.png"))
    page.locator('[data-testid="lineups-btn"]').tap(); page.wait_for_selector('[data-testid="lineups-sheet"]'); page.wait_for_timeout(400)
    page.screenshot(path=str(SHOTS / "5b-lineups-sheet-dark.png"))
    check(not errs, "no page errors", errs)
    b.close()

print("FAILS:", fails)
if fails: raise SystemExit(1)
