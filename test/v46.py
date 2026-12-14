"""VELA v46 (draft): program sets/reps stick to the slot (also after a swap), volume 'vs last' is like-for-like text only
(no arrow, neutral colour), kg/reps arrows unchanged, Max-OT working sets match the AST schedule.
Demo data only. REPRO=1 + ROOT=<main checkout> reproduces the old behaviour for the 'before' screenshot."""
import functools, http.server, json, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v46-draft"))
SHOTS.mkdir(parents=True, exist_ok=True)
REPRO = os.environ.get("REPRO") == "1"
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
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mobile/15E148 Safari/604.1".replace("like Mobile", "like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile")
INSETS = ":root { --safe-top: 54px !important; --safe-bottom: 34px !important; }"

# Jeff Willet's Max-OT schedule (AST Sports Science, "Mass PROvisions - Training Schedule"):
# workout id -> [(exercise name in VELA, working sets, rep range)]. Warm-up / acclimation sets are not listed.
ARTICLE = {
    "maxot-shoulders": [("Standing Barbell Shoulder Press", 3, "4-6"), ("Seated Dumbbell Press", 2, "4-6"), ("Side Lateral Dumbbell Raise", 2, "4-6"), ("Rear Lateral Dumbbell Raise", 2, "4-6"), ("Barbell Shrug", 3, "4-6")],
    "maxot-legs": [("Calf Raises on Leg Press", 3, "6-8"), ("Seated Calf Raise", 2, "6-8"), ("Barbell Back Squat", 3, "4-6"), ("Front Squat", 2, "4-6"), ("Stiff-Leg Deadlift", 2, "4-6")],
    "maxot-back": [("Swiss Ball Leg Raise", 2, "15-20"), ("Cable Crunch", 3, "8-12"), ("Swiss Ball Crunch", 2, "15-20"), ("Cable Row", 2, "4-6"), ("Lat Pulldown", 2, "4-6"), ("Row Machine", 2, "4-6"), ("Pull-Up", 2, "to positive failure")],
    "maxot-chest": [("Incline Bench Press", 3, "4-6"), ("Flat Barbell Bench Press", 3, "4-6"), ("Weighted Dip", 1, "4-6"), ("Incline Dumbbell Tricep Extension", 2, "4-6"), ("Lying Tricep Extension", 1, "4-6"), ("Cable Pushdown", 1, "4-6")],
    "maxot-arms": [("Barbell Curl", 2, "4-6"), ("Dumbbell Alternate Curl", 2, "4-6"), ("Hammer Curl", 2, "4-6"), ("Barbell Wrist Curl", 2, "6-8"), ("Standing Dumbbell Wrist Curl", 2, "6-8")],
}

SEED = r"""() => {
  const D = window.VELA_DATA, C = window.VELA_CATALOG;
  const s = D.get();
  const k = (n) => C.canonicalKey(n);
  const add = (name, row) => { const key = k(name); (s.history[key] = s.history[key] || []).unshift(row); };
  // Last week, in Bro Split: 3 sets of Seated Cable Row (= Max-OT "Cable Row"), 60 kg x 6,5,5 = 960 kg
  add('Seated Cable Row', { date: '2026-12-06', datetime: '2026-12-06T17:00:00.000Z', workout: 'Back', workoutId: 'back', week: 2, programId: 'bro-split-4', sessionId: 'ses-bro-back',
    sets: [{reps:6,weight:60},{reps:5,weight:60},{reps:5,weight:60}] });
  s.lastLogged[k('Seated Cable Row')] = { reps: 5, weight: 60 };
  // Chest-Supported Row done at 8 reps x3 in Bro Split
  add('Chest-Supported Row', { date: '2026-12-06', datetime: '2026-12-06T17:30:00.000Z', workout: 'Back', workoutId: 'back', week: 2, programId: 'bro-split-4', sessionId: 'ses-bro-back',
    sets: [{reps:8,weight:40},{reps:8,weight:40},{reps:8,weight:40}] });
  s.lastLogged[k('Chest-Supported Row')] = { reps: 8, weight: 40 };
  // Hammer Curl: last time (Bro Split) only ONE set, 24 kg x 8
  add('Hammer Curl', { date: '2026-12-05', datetime: '2026-12-05T18:00:00.000Z', workout: 'Biceps, Triceps & Delts', workoutId: 'arms', week: 2, programId: 'bro-split-4', sessionId: 'ses-bro-arms',
    sets: [{reps:8,weight:24}] });
  s.lastLogged[k('Hammer Curl')] = { reps: 8, weight: 24 };
  D.saveNow();
  D.switchProgram('max-ot');
  D.saveNow();
}"""

def boot(p):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA)
    c.add_init_script("try { localStorage.setItem('vela-theme-v1', 'dark'); } catch (e) {}")
    page = c.new_page(); errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')
    return b, c, page, errs

def reload(page):
    page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]'); page.wait_for_timeout(500)

def open_workout(page, wid):
    page.locator('[data-testid="tab-home"]').tap(); page.wait_for_timeout(300)
    page.locator(f'[data-testid="workout-tile-{wid}"]').tap()
    page.wait_for_selector('[data-testid="exercise-stack"]'); page.wait_for_timeout(500)

def show_card(page, key, shot=None):
    loc = page.locator(f'[data-testid="exercise-card-{key}"]')
    loc.evaluate("e => e.scrollIntoView({block: 'start'})")
    page.evaluate("() => { const c = document.getElementById('content'); if (c) c.scrollTop -= 70; }")
    page.wait_for_timeout(350)
    if shot:
        page.screenshot(path=str(SHOTS / shot))

def set_sets(page, wid, ex_i, sets):
    page.evaluate("""({ wid, i, sets }) => {
      const D = window.VELA_DATA; const w = D.workoutById(wid); D.ensureSession(w);
      const ex = w.exercises[i];
      ex.sets = ex.sets.map((s, n) => sets[n] ? { reps: sets[n][0], weight: sets[n][1], repsText: String(sets[n][0]), weightText: String(sets[n][1]), done: true } : s);
      D.upsertSessionHistory(w); D.saveNow(); window.VELA_APP.render();
    }""", {"wid": wid, "i": ex_i, "sets": sets})
    page.wait_for_timeout(300)

with sync_playwright() as p:
    b, c, page, errs = boot(p)
    if not REPRO:
        v = page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]")
        check(int(v[0]) >= 46 and v[1] == "vela-v" + v[0], "version 46+ / matching cache", v)
        check(('"vela-v%s"' % v[0]) in page.evaluate("() => fetch('sw.js').then(r => r.text())"), "sw.js cache matches the app version")
    page.evaluate(SEED); reload(page)

    # ---- 1. Max-OT program = the schedule's working sets and rep ranges (every day) ----
    prog = page.evaluate("() => window.VELA_PROGRAMS['max-ot'].workouts.map(w => ({ id: w.id, ex: w.exercises.map(e => [e.name, e.sets, e.repsRange]) }))")
    for w in prog:
        want = ARTICLE[w["id"]]
        check([tuple(x) for x in w["ex"]] == want, f"program.js {w['id']} matches the schedule (names, working sets, rep ranges)", [w["ex"], want])
    live = page.evaluate("() => window.VELA_DATA.get().workouts.map(w => ({ id: w.id, ex: w.exercises.map(e => [e.name, e.sets.length, e.repsRange]) }))")
    for w in live:
        check([tuple(x) for x in w["ex"]] == ARTICLE[w["id"]], f"fresh Max-OT state {w['id']} has the schedule's set counts", w)
    check(page.evaluate("() => !JSON.stringify(window.VELA_PROGRAMS['max-ot']).toLowerCase().includes('warm')"), "program has no warm-up sets (nothing to leak into volume)")

    # Friday card shows 2 chips for Barbell Curl, Thursday pushdown 1
    open_workout(page, "maxot-arms")
    n = page.locator('[data-testid="exercise-card-barbell-curl"] [data-chips] button').count()
    check(n == 2 and "4–6" in page.locator('[data-testid="exercise-card-barbell-curl"] .aim').inner_text(), "Friday Barbell Curl card: 2 set chips, aim 4–6 reps", n)
    if not REPRO:
        show_card(page, "barbell-curl", "1-maxot-friday-barbell-curl-2-sets.png")
    open_workout(page, "maxot-chest")
    check(page.locator('[data-testid="exercise-card-cable-push-down-straight-bar"] [data-chips] button').count() == 1, "Thursday Cable Pushdown card: 1 set chip")

    # ---- 2. Swapping keeps the slot's sets / reps, and writes no history ----
    if not REPRO:
        before = page.evaluate("() => JSON.stringify([window.VELA_DATA.get().history, window.VELA_DATA.get().lastLogged])")
        open_workout(page, "maxot-back")
        # Row Machine slot (2 sets, 4-6): swap in Cable Row via the alternative button / picker
        ri = page.evaluate("() => window.VELA_DATA.workoutById('maxot-back').exercises.findIndex(e => e.name === 'Row Machine')")
        page.evaluate("(i) => { const D = window.VELA_DATA; D.swapExercise('maxot-back', i, { name: 'Cable Row', reps: 8, sets: 3, weight: 50 }); window.VELA_APP.render(); }", ri)
        ex = page.evaluate("(i) => { const e = window.VELA_DATA.workoutById('maxot-back').exercises[i]; return { name: e.name, sets: e.sets.length, range: e.repsRange, pr: e.programReps, sr: e.suggestedReps }; }", ri)
        check(ex["sets"] == 2 and ex["range"] == "4-6" and ex["pr"] == 6 and ex["sr"] == 6, "swap in Max-OT: Row Machine slot -> Cable Row keeps 2 sets, 4-6, 6 reps (callers' reps/sets/defaults ignored)", ex)
        # Cable Row's own Bro Split history (3 sets, 5-6 reps) must not change the slot; the alt button path (Cable Row -> Chest-Supported Row, history 8 reps)
        ci = page.evaluate("() => window.VELA_DATA.workoutById('maxot-back').exercises.findIndex(e => e.name === 'Cable Row' && e.programSets === 2)")
        page.locator(f'[data-ex-block="{ci}"] [data-action="alt"]').first.tap(); page.wait_for_selector('[data-testid="suggested-alt"]')
        page.locator('[data-testid="suggested-alt"]').tap(); page.wait_for_timeout(500)
        ex = page.evaluate("(i) => { const e = window.VELA_DATA.workoutById('maxot-back').exercises[i]; return { name: e.name, sets: e.sets.length, range: e.repsRange, pr: e.programReps, sr: e.suggestedReps }; }", ci)
        check(ex["name"] == "Chest-Supported Row" and ex["sets"] == 2 and ex["range"] == "4-6" and ex["sr"] == 6, "UI swap to Chest-Supported Row (its Bro Split history is 3x8) still shows 2 sets, 4-6, 6 reps", ex)
        check(page.locator(f'[data-ex-block="{ci}"] [data-chips] button').count() == 2 and "4–6" in page.locator(f'[data-ex-block="{ci}"] .aim').inner_text(), "swapped card shows 2 chips and 'Aim for 4–6 reps'")
        if not REPRO:
            show_card(page, "chest-supported-row", "2-swapped-exercise-keeps-slot.png")
        # next week: suggestions are recomputed; the slot's reps must still win over last-logged reps of the new exercise
        page.evaluate("""() => { const D = window.VELA_DATA; D.get().lastLogged['chest-supported-row'] = { reps: 8, weight: 40 }; D.advanceWeek(); }""")
        ex = page.evaluate("(i) => { const e = window.VELA_DATA.workoutById('maxot-back').exercises[i]; return { name: e.name, sets: e.sets.length, range: e.repsRange, sr: e.suggestedReps }; }", ci)
        # v48: swaps last one session only - next week the slot is back to the program's exercise (2 sets, 4-6)
        check(ex["name"] == "Cable Row" and ex["sets"] == 2 and ex["range"] == "4-6", "after 'next week' (v48) the swapped slot is back to the program's Cable Row, 2 sets, 4-6", ex)
        after = page.evaluate("() => JSON.stringify([window.VELA_DATA.get().history, window.VELA_DATA.get().lastLogged])")
        check(json.loads(after)[0] == json.loads(before)[0], "saved history is untouched by swapping / next week")
        # swap in Bro Split (not only Max-OT): slot 3 sets x 8 reps, library default of the new exercise is 12 reps with a 12-15 range
        page.evaluate("() => { const D = window.VELA_DATA; D.switchProgram('bro-split-4'); }")
        bs = page.evaluate("""() => { const D = window.VELA_DATA; const w = D.get().workouts[0]; const prev = w.exercises[3];
          const n = D.swapExercise(w.id, 3, { name: 'Reverse Pec Deck (Machine)', reps: 12, sets: 5, weight: 25 });
          return { prev: [prev.name, prev.sets.length, prev.programReps], now: [n.name, n.sets.length, n.programReps, n.suggestedReps, n.repsRange] }; }""")
        check(bs["now"][1] == bs["prev"][1] == 3 and bs["now"][2] == bs["prev"][2] and bs["now"][3] == bs["prev"][2] and bs["now"][4] == "", "swap in Bro Split keeps the slot's sets and reps, not the library's 12-15 reps", bs)
        page.evaluate("() => window.VELA_DATA.switchProgram('max-ot')")
    
    # ---- 3. The reported volume case ----
    # fresh state for the card: reload from scratch with only the seed
    b.close(); b, c, page, errs = boot(p)   # brand-new browser context = untouched saved data
    page.evaluate(SEED); reload(page)
    open_workout(page, "maxot-back")
    ci = page.evaluate("() => window.VELA_DATA.workoutById('maxot-back').exercises.findIndex(e => e.name === 'Cable Row')")
    set_sets(page, "maxot-back", ci, [(6, 70), (6, 70)])
    r = page.evaluate("""(i) => { const D = window.VELA_DATA; const w = D.workoutById('maxot-back'); const ex = w.exercises[i];
      const vol = D.exerciseVolume(ex); const prev = D.previousExerciseVolume(ex, w.sessionId);
      return { vol: vol.kg, prev: prev && prev.kg, cmp: D.volumeCompare(vol, prev), sum: D.exerciseOverloadSummary(ex, w.sessionId),
               arrows: [0, 1].map(n => D.setOverload(ex, n, w.sessionId)) }; }""", ci)
    vs = page.locator(f'[data-ex-block="{ci}"] [data-testid^="volume-vs-last"]')
    vs_txt = vs.inner_text() if vs.count() else ""
    sm = page.locator(f'[data-ex-block="{ci}"] [data-testid^="overload-summary"]').inner_text()
    if REPRO:
        print("REPRO (old code):", r, repr(vs_txt), repr(sm))
    else:
        check(r["vol"] == 840, "volume is 840 kg for 2 x 6 x 70", r)
        check(r["prev"] == 660, "volume compares only sets 1-2 of last time (60 x (6+5) = 660), not all 3 sets (960)", r)
        check(r["cmp"]["delta"] == 180 and r["cmp"]["sign"] == "up", "so it is +180, not the false -120", r["cmp"])
        check(vs_txt.strip() == "+180 kg vs last", "volume line is plain text '+180 kg vs last'", vs_txt)
        check(vs.locator(".badge, svg").count() == 0, "volume line has no arrow icon")
        col = vs.evaluate("e => getComputedStyle(e).color")
        mut = page.evaluate("() => { const t = document.createElement('i'); t.style.color = getComputedStyle(document.documentElement).getPropertyValue('--muted'); document.body.appendChild(t); const c = getComputedStyle(t).color; t.remove(); return c; }")
        up = page.evaluate("() => { const t = document.createElement('i'); t.style.color = getComputedStyle(document.documentElement).getPropertyValue('--up'); document.body.appendChild(t); const c = getComputedStyle(t).color; t.remove(); return c; }")
        check(col == mut and col != up, "volume line uses the neutral muted colour (not green / red)", [col, mut, up])
        check(r["arrows"] == ["up", "up"], "the kg arrows on the sets are still green up", r["arrows"])
        check("+10" in sm and "kg vs last week" in sm, "'+10 kg vs last week' line unchanged", sm)
        check(page.locator(f'[data-ex-block="{ci}"] [data-testid="set-chip-{ci}-0"] [data-overload="up"]').count() == 1, "set chip keeps its green up arrow")
        # a real volume drop is text only, no red
        set_sets(page, "maxot-back", ci, [(4, 60), (4, 60)])
        vs2 = page.locator(f'[data-ex-block="{ci}"] [data-testid^="volume-vs-last"]').inner_text()
        check(vs2.strip().startswith("−") and "kg vs last" in vs2 and page.locator(f'[data-ex-block="{ci}"] [data-testid^="volume-vs-last"] svg').count() == 0, "a volume drop is text only ('−… kg vs last'), no arrow", vs2)
        set_sets(page, "maxot-back", ci, [(6, 70), (6, 70)])
    show_card(page, c_key := "seated-cable-row", "3-volume-line-report-case.png" if not REPRO else "0-before-v45-volume-line.png")
    # ---- 3b. Every working set gets a kg / reps arrow (Hammer Curl, last time only 1 set) ----
    hi = page.evaluate("() => { const D = window.VELA_DATA; const w = D.workoutById('maxot-back'); const i = w.exercises.findIndex(e => e.name === 'Row Machine'); D.swapExercise('maxot-back', i, { name: 'Hammer Curl' }); return i; }")
    set_sets(page, "maxot-back", hi, [(6, 28), (8, 28)])
    card = f'[data-ex-block="{hi}"]'
    marks = page.evaluate("(sel) => [...document.querySelectorAll(sel + ' [data-chips] .badge')].map(b => b.dataset.overload)", card)
    if REPRO:
        print("REPRO hammer marks (old code):", marks, repr(page.locator(card + ' [data-testid^="volume-vs-last"]').inner_text()))
    else:
        check(marks == ["up", "up"], "Hammer Curl 28x6 and 28x8 vs last time's single 24x8: BOTH sets get a green up arrow (set 2 compares with last time's only set, no check mark)", marks)
        check("24kg" in page.locator(card + " .aim").inner_text(), "Hammer Curl aim shows 24kg", page.locator(card + " .aim").inner_text())
        hv = page.locator(card + ' [data-testid^="volume-vs-last"]')
        check(hv.inner_text().strip() == "+200 kg vs last" and hv.locator("svg, .badge").count() == 0, "Hammer Curl volume line is neutral text '+200 kg vs last', no arrow", hv.inner_text())
        # fallbacks: closest earlier logged set; same kg + more reps = up; fewer = down; nothing earlier = no mark
        fb = page.evaluate("""() => { const D = window.VELA_DATA; const mk = (r, w) => ({ done: true, reps: r, weight: w });
          const prev = { sets: [{ reps: 6, weight: 50 }, { reps: null, weight: null }] };
          return { s3: D.previousSetFor(prev, 2), s2: D.previousSetFor(prev, 1), s1: D.previousSetFor(prev, 0), none: D.previousSetFor({ sets: [] }, 0),
                   moreReps: D.compareSet(mk(7, 50), prev.sets[0]), moreKg: D.compareSet(mk(6, 52.5), prev.sets[0]), lessReps: D.compareSet(mk(5, 50), prev.sets[0]), same: D.compareSet(mk(6, 50), prev.sets[0]) }; }""")
        check(fb["s3"] == fb["s2"] == fb["s1"] and fb["s1"]["reps"] == 6 and fb["none"] is None, "previousSetFor: same set number, else the closest earlier logged set of last time", fb)
        check([fb["moreReps"], fb["moreKg"], fb["lessReps"], fb["same"]] == ["up", "up", "down", "same"], "same kg + more reps = up, more kg = up, fewer = down, equal = same", fb)
        # an exercise with no earlier session at all keeps the neutral check (nothing to compare)
        set_sets(page, "maxot-back", 0, [(15, 0)])
        first = page.evaluate("() => [...document.querySelectorAll('[data-ex-block=\"0\"] [data-chips] .badge')].map(b => b.dataset.overload)")
        check(first == ["same"], "an exercise never logged before shows the yellow '=' baseline badge, not a grey check", first)
        allmarks = page.evaluate("() => [...document.querySelectorAll('.chips .badge')].map(b => b.dataset.overload)")
        check(allmarks and "check" not in allmarks, "no grey check badge on any logged set", allmarks)
        col = page.evaluate("() => getComputedStyle(document.querySelector('[data-ex-block=\"0\"] .badge')).backgroundColor")
        check(col == "rgb(224, 177, 92)", "the baseline badge is the yellow 'same' colour", col)
    show_card(page, "hammer-curl", "4-hammer-curl-both-sets-arrows.png" if not REPRO else "0-before-v45-hammer-curl-check-mark.png")

    if not REPRO:
        # ---- 4. previous session prefers the same program ----
        res = page.evaluate("""() => { const D = window.VELA_DATA, C = window.VELA_CATALOG; const s = D.get(); const key = C.canonicalKey('Cable Row');
          s.history[key].unshift({ date: '2026-12-09', datetime: '2026-12-09T17:00:00.000Z', workout: 'Abs & Back', workoutId: 'maxot-back', week: 1, programId: 'max-ot', sessionId: 'ses-maxot-old', sets: [{reps:6,weight:65},{reps:6,weight:65}] });
          s.history[key].push({ date: '2026-12-10', datetime: '2026-12-10T17:00:00.000Z', workout: 'Back', workoutId: 'back', week: 2, programId: 'bro-split-4', sessionId: 'ses-bro-newer', sets: [{reps:8,weight:50}] });
          const cur = D.workoutById('maxot-back').sessionId; return { maxot: D.previousSession(key, cur, 'max-ot').sessionId, bro: D.previousSession(key, cur, 'bro-split-5').sessionId, any: D.previousSession(key, cur).sessionId }; }""")
        check(res["maxot"] == "ses-maxot-old" and res["bro"] == "ses-bro-newer" and res["any"] == "ses-bro-newer", "'last time' prefers the latest session of the same program, else the latest overall", res)

    check(not errs, "no page errors", errs)
    b.close()

print("FAILS:", fails)
if fails and not REPRO:
    raise SystemExit(1)
