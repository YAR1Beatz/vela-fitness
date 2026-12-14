"""VELA v50 (draft): delete foods in My foods (trash button + swipe left, confirm with x, Undo toast).
Logged food on past days is never touched. Favourites tab can un-star foods (with Undo). Demo data only. 390x844."""
import datetime, functools, http.server, json, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/workspace/vela-v50-draft")); SHOTS.mkdir(parents=True, exist_ok=True)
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
def ymd(d): return (datetime.date.today() + datetime.timedelta(days=d)).isoformat()

SEED = """([past, today]) => {
  const F = window.VELA_FOOD;
  const a = F.saveCustomFood({ id: 'my-pancake', name: 'Protein pancake', basis: '100g', kcal: 210, p: 18, c: 22, f: 5 });
  const b = F.saveCustomFood({ id: 'my-shake', name: 'Morning shake', basis: 'serving', servingG: 400, kcal: 320, p: 40, c: 25, f: 6 });
  const c = F.saveCustomFood({ id: 'my-bowl', name: 'Chili bowl', basis: '100g', kcal: 140, p: 11, c: 12, f: 5 });
  F.saveCustomFood({ id: 'my-bar', name: 'Oat bar', basis: 'serving', servingG: 60, kcal: 240, p: 6, c: 32, f: 9 });
  const off = { id: 'off-5701', name: 'Skyr naturel', brand: 'Arla', source: 'off', per100: { kcal: 63, p: 11, c: 4, f: 0.2 }, serving: { g: 100, label: '100 g' } };
  F.logFood(past, 'breakfast', a, 150, 'g');
  F.logFood(past, 'lunch', c, 350, 'g');
  F.logFood(past, 'snacks', off, 250, 'g');
  F.logFood(today, 'breakfast', b, 1, 'serving');
  const s = F.load(); s.favourites = ['my-shake', 'off-5701']; F.save();
}"""

def snapshot(page, days):
    return page.evaluate("(days) => { const F = window.VELA_FOOD; const s = F.load(); return JSON.stringify(days.map((d) => [s.days[d] || null, F.dayTotals(d)])); }", days)

def boot(p, theme):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA, service_workers="block")
    c.add_init_script("try { localStorage.setItem('vela-theme-v1', '%s'); } catch (e) {}" % theme)
    page = c.new_page(); errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap(); page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.wait_for_selector('[data-testid="tab-home"]')
    page.evaluate(SEED, [ymd(-3), ymd(0)])
    page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS); page.wait_for_selector('[data-testid="tab-home"]'); page.wait_for_timeout(300)
    return b, page, errs

def open_mine(page):
    page.evaluate("() => window.VELA_FOOD.openAdd('lunch')"); page.wait_for_selector('[data-testid="add-food-sheet"]')
    page.locator('[data-testid="add-tab-mine"]').tap(); page.wait_for_selector('[data-testid="my-foods"]'); page.wait_for_timeout(250)

def names(page):
    return page.eval_on_selector_all('[data-testid="my-food-row"] .fr-name', "els => els.map(e => e.textContent)")

def row(page, name):
    return page.locator('[data-testid="my-food-row"]', has_text=name)

with sync_playwright() as p:
    b, page, errs = boot(p, "light")
    days = [ymd(-3), ymd(0)]
    before = snapshot(page, days)
    open_mine(page)
    check(names(page) == ["Chili bowl", "Morning shake", "Oat bar", "Protein pancake"], "My foods lists the 4 custom foods", names(page))
    check(page.locator('[data-testid="my-food-delete"]').count() == 4, "every My foods row has a trash button")
    page.screenshot(path=str(SHOTS / "1-my-foods-delete-buttons.png"))

    # cancel keeps the food
    row(page, "Protein pancake").locator('[data-testid="my-food-delete"]').tap()
    page.wait_for_selector('[data-testid="my-food-confirm"]')
    check("Protein pancake" in page.locator('[data-testid="my-food-confirm"] h2').inner_text(), "confirm names the food")
    check(page.locator('[data-testid="my-food-confirm-close"]').is_visible(), "confirm has a x close button")
    page.wait_for_timeout(250); page.screenshot(path=str(SHOTS / "2-confirm-dialog.png"))
    page.locator('[data-testid="my-food-confirm-cancel"]').tap(); page.wait_for_selector('[data-testid="my-foods"]')
    check("Protein pancake" in names(page), "Cancel keeps the food (back on My foods)")
    row(page, "Protein pancake").locator('[data-testid="my-food-delete"]').tap(); page.wait_for_selector('[data-testid="my-food-confirm"]')
    page.locator('[data-testid="my-food-confirm-close"]').tap(); page.wait_for_selector('[data-testid="my-foods"]')
    check("Protein pancake" in names(page), "x close keeps the food too")

    # delete with confirm
    row(page, "Protein pancake").locator('[data-testid="my-food-delete"]').tap(); page.wait_for_selector('[data-testid="my-food-confirm"]')
    page.locator('[data-testid="my-food-confirm-delete"]').tap(); page.wait_for_selector('[data-testid="my-foods"]'); page.wait_for_timeout(250)
    check("Protein pancake" not in names(page) and len(names(page)) == 3, "Delete removes it from My foods", names(page))
    toast = page.locator('#toast')
    check(toast.is_visible() and "deleted" in toast.inner_text() and toast.locator('[data-toast-action]').count() == 1, "Undo toast shows after delete", toast.inner_text())
    page.screenshot(path=str(SHOTS / "3-undo-toast.png"))
    check(snapshot(page, days) == before, "logged entries + day totals unchanged after delete")
    # undo restores
    toast.locator('[data-toast-action]').tap(); page.wait_for_timeout(300)
    check("Protein pancake" in names(page) and len(names(page)) == 4, "Undo brings the food back", names(page))

    # deleting a favourite custom food removes it from Favourites too; undo puts the star back
    row(page, "Morning shake").locator('[data-testid="my-food-delete"]').tap(); page.wait_for_selector('[data-testid="my-food-confirm"]')
    check("Favourites" in page.locator('[data-testid="my-food-confirm"] p').inner_text(), "confirm mentions Favourites for a starred food")
    page.locator('[data-testid="my-food-confirm-delete"]').tap(); page.wait_for_timeout(300)
    fav = page.evaluate("() => window.VELA_FOOD.load().favourites")
    check(fav == ["off-5701"], "deleted custom food leaves Favourites", fav)
    check(snapshot(page, days) == before, "today's logged shake is untouched (totals same)")
    page.locator('#toast [data-toast-action]').tap(); page.wait_for_timeout(300)
    fav = page.evaluate("() => window.VELA_FOOD.load().favourites")
    check(fav == ["my-shake", "off-5701"], "Undo restores the star in its old place", fav)

    # Favourites tab: un-star (food itself is kept), with Undo
    page.locator('[data-testid="add-tab-fav"]').tap(); page.wait_for_selector('[data-testid="fav-row"]')
    check(page.locator('[data-testid="fav-remove"]').count() == 2, "Favourites rows have a remove-star button")
    page.locator('[data-testid="fav-row"]', has_text="Skyr naturel").locator('[data-testid="fav-remove"]').tap(); page.wait_for_timeout(300)
    check(page.locator('[data-testid="fav-row"]').count() == 1 and "removed from favourites" in page.locator('#toast').inner_text(), "un-star removes it from Favourites with an Undo toast")
    check(page.evaluate("() => !!window.VELA_FOOD.load().foods['off-5701'] && !window.VELA_FOOD.load().foods['off-5701'].deleted"), "the searched food itself is kept")
    page.locator('#toast [data-toast-action]').tap(); page.wait_for_timeout(300)
    check(page.locator('[data-testid="fav-row"]').count() == 2, "Undo puts it back in Favourites")

    # swipe left opens the same confirm
    page.locator('[data-testid="add-tab-mine"]').tap(); page.wait_for_selector('[data-testid="my-foods"]')
    page.evaluate("""() => { const row = [...document.querySelectorAll('[data-testid=my-food-row]')].find(r => r.textContent.includes('Oat bar'));
      const r = row.getBoundingClientRect(); const y = r.top + r.height / 2; const ev = (t, x) => row.dispatchEvent(new PointerEvent(t, { bubbles: true, clientX: x, clientY: y, pointerId: 7 }));
      ev('pointerdown', r.right - 60); ev('pointermove', r.right - 120); ev('pointermove', r.right - 200); ev('pointerup', r.right - 200); }""")
    page.wait_for_timeout(300)
    check(page.locator('[data-testid="my-food-confirm"]').count() == 1 and "Oat bar" in page.locator('[data-testid="my-food-confirm"] h2').inner_text(), "swipe left on a row opens the delete confirm")
    page.locator('[data-testid="my-food-confirm-cancel"]').tap(); page.wait_for_timeout(200)
    check("Oat bar" in names(page), "swipe + Cancel keeps the food")

    # delete for real, reload: stays deleted, history still there and shown on the Food page
    row(page, "Protein pancake").locator('[data-testid="my-food-delete"]').tap(); page.wait_for_selector('[data-testid="my-food-confirm"]')
    page.locator('[data-testid="my-food-confirm-delete"]').tap(); page.wait_for_timeout(200)
    page.reload(wait_until="networkidle"); page.wait_for_timeout(400)
    check(snapshot(page, days) == before, "after reload: logged history + totals unchanged")
    check(page.evaluate("() => window.VELA_FOOD.customFoods().map(f => f.name)") == ["Chili bowl", "Morning shake", "Oat bar"], "after reload: deletion persisted")
    page.evaluate("(d) => { window.VELA_FOOD.day = d; window.VELA_APP.openFood && window.VELA_APP.openFood(); }", ymd(-3)); page.wait_for_timeout(500)
    if page.locator('[data-testid="food-page"]').count():
        check("Protein pancake" in page.locator('[data-testid="food-page"]').inner_text(), "past day on the Food page still shows the deleted food's entry")
    sw = page.evaluate("() => fetch('sw.js', { cache: 'no-store' }).then(r => r.text())")
    check('const CACHE = "vela-v50"' in sw, "service worker cache is vela-v50")
    check(not errs, "[light] no page errors", errs)
    b.close()


    # ---------- v50 (added scope): tsp / tbsp / ml units, exact maths ----------
    b, page, errs = boot(p, "light")
    T = ymd(0); PAST = ymd(-3)
    page.evaluate("""() => { const F = window.VELA_FOOD;
      F.saveCustomFood({ id: 'my-oats', name: 'Rolled oats', basis: '100g', kcal: 372, p: 13.3, c: 60.1, f: 7.1 });
      F.saveCustomFood({ id: 'my-milk', name: 'Oat milk', basis: '100ml', kcal: 46, p: 1.1, c: 6.7, f: 1.5 }); }""")
    past_before = snapshot(page, [PAST])
    M = lambda food, a, u: page.evaluate("([id, a, u]) => window.VELA_FOOD.macrosFor(window.VELA_FOOD.load().foods[id], a, u)", [food, a, u])
    check(M('my-oats', 2, 'tbsp') == M('my-oats', 30, 'g'), "2 tbsp of a per-100 g food = exactly 30 g worth (kcal, P, C, F)", [M('my-oats', 2, 'tbsp'), M('my-oats', 30, 'g')])
    check(M('my-oats', 2, 'tbsp')['kcal'] == 372 * 30 / 100 or abs(M('my-oats', 2, 'tbsp')['kcal'] - 111.6) < 1e-9, "2 tbsp oats = 111.6 kcal", M('my-oats', 2, 'tbsp'))
    check(M('my-oats', 1, 'tsp') == M('my-oats', 5, 'g'), "1 tsp = 5 g", M('my-oats', 1, 'tsp'))
    check(M('my-oats', 250, 'ml') == M('my-oats', 250, 'g'), "250 ml = 250 g (1 ml = 1 g by default)")
    check(M('my-oats', 1.5, 'tbsp') == M('my-oats', 22.5, 'g'), "1,5 tbsp = 22,5 g")
    check(M('my-milk', 2, 'tbsp') == M('my-milk', 30, 'ml'), "per-100 ml food: 2 tbsp = 30 ml worth")
    dens = page.evaluate("() => { const F = window.VELA_FOOD; const f = Object.assign({}, F.load().foods['my-oats'], { density: 0.4 }); return [F.macrosFor(f, 1, 'tbsp'), F.macrosFor(f, 6, 'g'), F.gramsFor(f, 1, 'tbsp')]; }")
    check(dens[0] == dens[1] and abs(dens[2] - 6) < 1e-9, "a food with its own density uses it (1 tbsp at 0,4 g/ml = 6 g)", dens)

    # log 2 tbsp through the amount sheet
    page.evaluate("() => window.VELA_FOOD.openAdd('lunch')"); page.wait_for_selector('[data-testid="add-food-sheet"]')
    page.locator('[data-testid="add-tab-mine"]').tap(); page.wait_for_selector('[data-testid="my-foods"]')
    row(page, "Rolled oats").locator('[data-testid="food-result"]').tap(); page.wait_for_selector('[data-testid="amount-sheet"]')
    check(all(page.locator(f'[data-testid="unit-{u}"]').count() == 1 for u in ("g", "ml", "tsp", "tbsp")), "amount picker offers g, ml, tsp and tbsp")
    page.locator('[data-testid="unit-tbsp"]').tap(); page.fill('[data-testid="amount-input"]', "2"); page.wait_for_timeout(200)
    check(page.locator('[data-testid="amount-kcal"]').inner_text() == "112", "live preview: 2 tbsp oats = 112 kcal (111,6 rounded)", page.locator('[data-testid="amount-kcal"]').inner_text())
    check("2 tbsp = 30 ml" in page.locator('[data-testid="amount-conv"]').inner_text() and "30 g" in page.locator('[data-testid="amount-conv"]').inner_text(), "conversion line shows 2 tbsp = 30 ml ≈ 30 g", page.locator('[data-testid="amount-conv"]').inner_text())
    page.screenshot(path=str(SHOTS / "7-amount-picker-units.png"))
    page.locator('[data-testid="amount-save"]').tap(); page.wait_for_timeout(300)
    it = page.evaluate("(t) => window.VELA_FOOD.load().days[t].lunch.slice(-1)[0]", T)
    exp = M('my-oats', 30, 'g')
    check(it["amount"] == 2 and it["unit"] == "tbsp", "entry stores amount 2 + unit tbsp", it)
    check(all(it[k] == exp[k] for k in ("kcal", "p", "c", "f")), "logged 2 tbsp entry = exactly 30 g worth of every macro", [it, exp])
    page.evaluate("(t) => { const F = window.VELA_FOOD; F.logFood(t, 'snacks', F.load().foods['my-milk'], 250, 'ml'); F.logFood(t, 'snacks', F.load().foods['my-oats'], 1, 'tsp'); window.VELA_APP.render(); }", T)

    # day totals = sum of entries; Home shows the same numbers
    tot = page.evaluate("""(t) => { const F = window.VELA_FOOD, d = F.load().days[t]; const s = { kcal: 0, p: 0, c: 0, f: 0 };
      Object.values(d).flat().forEach((x) => { s.kcal += x.kcal; s.p += x.p; s.c += x.c; s.f += x.f; }); return [s, F.dayTotals(t), F.targets()]; }""", T)
    check(all(abs(tot[0][k] - tot[1][k]) < 1e-9 for k in ("kcal", "p", "c", "f")), "day totals = sum of the entries (kcal, P, C, F)", tot[:2])
    page.evaluate("() => { window.VELA_APP.closeSheet(); document.querySelector('[data-testid=tab-home]').click(); }"); page.wait_for_timeout(400)
    fmt0 = lambda n: page.evaluate("(n) => window.VELA_CATALOG.formatNumber(Math.round(n))", n)
    check(page.locator('[data-testid="food-kcal-eaten"]').inner_text() == fmt0(tot[1]["kcal"]), "Home kcal eaten = rounded day total", [page.locator('[data-testid="food-kcal-eaten"]').inner_text(), tot[1]["kcal"]])
    left = round(tot[2]["kcal"]) - int(tot[1]["kcal"] + 0.5)
    check(page.locator('[data-testid="food-kcal-left"] b').inner_text() == fmt0(abs(left)), "Home kcal left = shown target - shown eaten (adds up exactly)", [page.locator('[data-testid="food-kcal-left"] b').inner_text(), left])
    for k in ("p", "c", "f"):
        txt = page.locator(f'[data-testid="macro-{k}"] .mbar-top b').inner_text()
        check(txt.startswith(fmt0(tot[1][k]) + "/"), f"Home {k} bar number = rounded day total", [txt, tot[1][k]])
        w = page.evaluate("(k) => parseFloat(document.querySelector('[data-testid=macro-' + k + '] .mbar-track i').style.width)", k)
        g = tot[2][k]; expw = min(100, tot[1][k] / g * 100) if g else 0
        check(abs(w - round(expw, 1)) < 0.051, f"Home {k} bar width = total / goal", [w, expw])

    # editing an entry's unit recalculates it (UI: Food page -> Edit -> entry -> tsp, 3)
    page.evaluate("(t) => { window.VELA_FOOD.day = t; window.VELA_APP.openFood(); }", T); page.wait_for_timeout(500)
    check("2 tbsp" in page.locator('[data-testid="food-page"]').inner_text() and "250 ml" in page.locator('[data-testid="food-page"]').inner_text() and "1 tsp" in page.locator('[data-testid="food-page"]').inner_text(), "Food log shows '2 tbsp', '250 ml' and '1 tsp'")
    page.locator('[data-testid="food-edit-toggle"]').tap(); page.wait_for_timeout(300)
    page.locator('[data-testid="food-item"]', has_text="2 tbsp").locator('[data-testid="food-item-edit"]').tap(); page.wait_for_selector('[data-testid="amount-sheet"]')
    check(page.locator('[data-testid="unit-tbsp"].on').count() == 1 and page.input_value('[data-testid="amount-input"]') == "2", "edit sheet opens on 2 tbsp")
    page.locator('[data-testid="unit-tsp"]').tap(); page.fill('[data-testid="amount-input"]', "3"); page.wait_for_timeout(150)
    page.locator('[data-testid="amount-save"]').tap(); page.wait_for_timeout(300)
    it2 = page.evaluate("(id) => Object.values(window.VELA_FOOD.load().days[window.VELA_FOOD.day]).flat().find((x) => x.id === id)", it["id"])
    exp2 = M('my-oats', 15, 'g')
    check(it2["unit"] == "tsp" and it2["amount"] == 3 and all(it2[k] == exp2[k] for k in ("kcal", "p", "c", "f")), "switching the entry to 3 tsp recalculates it to exactly 15 g worth", [it2, exp2])
    page.evaluate("(a) => window.VELA_FOOD.updateItem(window.VELA_FOOD.day, 'lunch', a, 40, 'g')", it["id"])
    it3 = page.evaluate("(id) => Object.values(window.VELA_FOOD.load().days[window.VELA_FOOD.day]).flat().find((x) => x.id === id)", it["id"])
    check(it3["unit"] == "g" and it3["kcal"] == M('my-oats', 40, 'g')["kcal"], "switching back to 40 g recalculates again", it3)

    # old gram entries are unaffected
    check(snapshot(page, [PAST]) == past_before, "old (gram) entries on past days are unchanged")
    old = page.evaluate("(d) => { const F = window.VELA_FOOD; return Object.values(F.load().days[d]).flat().filter(x => x.foodId && F.load().foods[x.foodId]).map((x) => [x, F.macrosFor(F.load().foods[x.foodId], x.amount, x.unit)]); }", PAST)
    check(all(abs(x[k] - m[k]) < 1e-9 for x, m in old for k in ("kcal", "p", "c", "f")) and all(x["unit"] == "g" for x, m in old), "old gram entries still compute the same as before", len(old))
    check(not errs, "[units] no page errors", errs)
    b.close()


    # ---------- v50 (added scope): Day plans under the Home food card ----------
    b, page, errs = boot(p, "light")
    T = ymd(0); Y = ymd(-1)
    page.evaluate("""([t, y]) => { const F = window.VELA_FOOD, s = F.load();
      F.saveCustomFood({ id: 'my-oats', name: 'Rolled oats', basis: '100g', kcal: 372, p: 13.3, c: 60.1, f: 7.1 });
      F.saveCustomFood({ id: 'my-milk', name: 'Oat milk', basis: '100ml', kcal: 46, p: 1.1, c: 6.7, f: 1.5 });
      const fd = F.load().foods;
      F.logFood(y, 'breakfast', fd['my-oats'], 2, 'tbsp'); F.logFood(y, 'breakfast', fd['my-milk'], 250, 'ml'); F.logFood(y, 'dinner', fd['my-bowl'], 400, 'g');
      F.logFood(t, 'breakfast', fd['my-oats'], 1, 'tsp'); F.logFood(t, 'lunch', fd['my-pancake'], 180, 'g'); }""", [T, Y])
    page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS); page.wait_for_selector('[data-testid="food-card"]'); page.wait_for_timeout(300)
    TOT = lambda d: page.evaluate("(d) => window.VELA_FOOD.dayTotals(d)", d)
    ENT = lambda d: page.evaluate("(d) => { const x = window.VELA_FOOD.load().days[d] || {}; return ['breakfast','lunch','dinner','snacks'].flatMap(m => (x[m] || []).map(it => Object.assign({ meal: m }, it))); }", d)
    close = lambda a, b2: all(abs(a[k] - b2[k]) < 1e-9 for k in ("kcal", "p", "c", "f"))
    plus = lambda a, b2: {k: a[k] + b2[k] for k in ("kcal", "p", "c", "f")}
    check(page.locator('[data-testid="food-card"] [data-testid="dayplans-btn"]').count() == 1, "Day plans button sits in/under the Home food card")
    page.evaluate("() => document.querySelector('[data-testid=food-card]').scrollIntoView({ block: 'center' })"); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "8-dayplans-button.png"))
    page.locator('[data-testid="dayplans-btn"]').tap(); page.wait_for_selector('[data-testid="dayplans-sheet"]')
    check(page.locator('[data-testid="dayplans-close"]').is_visible(), "Day plans sheet has a x close")
    check(page.input_value('[data-testid="dayplan-name"]') == "Standard day", "default plan name is 'Standard day'")
    check(page.locator('[data-testid="dayplan-copy-yesterday"]').is_enabled(), "Copy yesterday is enabled when yesterday has food")
    # save today (renamed)
    page.fill('[data-testid="dayplan-name"]', "Workday"); page.locator('[data-testid="dayplan-save"]').tap(); page.wait_for_timeout(300)
    plan = page.evaluate("() => window.VELA_FOOD.dayPlans()[0]")
    NP = sum(len(v) for v in plan["items"].values())
    check(plan["name"] == "Workday" and NP == len(ENT(T)) == 3, "Save today stores all of today's entries under the new name", [plan["name"], NP])
    check(any(it["unit"] == "tsp" and it["amount"] == 1 for it in plan["items"]["breakfast"]), "plan keeps amount + unit (1 tsp)")
    check(page.locator('[data-testid="dayplan-row"]').count() == 1 and "kcal" in page.locator('[data-testid="dayplan-row"]').inner_text(), "saved plan listed with kcal and P/C/F")
    page.fill('[data-testid="dayplan-name"]', "Standard day"); page.wait_for_timeout(100)
    page.screenshot(path=str(SHOTS / "9-dayplans-sheet.png"))
    page.locator('[data-testid="dayplans-close"]').tap(); page.wait_for_timeout(200)
    # load: today goes up by exactly the plan totals; undo restores
    t0, n0 = TOT(T), len(ENT(T)); IDS0 = {e["id"] for e in ENT(T)}; ptot = page.evaluate("() => window.VELA_FOOD.planTotals(window.VELA_FOOD.dayPlans()[0])")
    page.locator('[data-testid="dayplans-btn"]').tap(); page.wait_for_selector('[data-testid="dayplans-sheet"]')
    page.locator('[data-testid="dayplan-load"]').first.tap(); page.wait_for_timeout(300)
    e1 = ENT(T)
    check(len(e1) == n0 + NP, "Load adds exactly the plan's entries", len(e1))
    check(close(TOT(T), plus(t0, ptot)), "today's totals go up by exactly the plan totals", [TOT(T), t0, ptot])
    new = [e for e in e1 if e["id"] not in IDS0]
    check(len(new) == NP, "loaded entries are independent new entries (new ids)", len(new))
    check(sorted((n["meal"], n["name"], n["amount"], n["unit"], n["kcal"]) for n in new) == sorted((m, it["name"], it["amount"], it["unit"], it["kcal"]) for m, l in plan["items"].items() for it in l), "loaded entries match the plan (meal, food, amount, unit, kcal)")
    check("Loaded" in page.locator('#toast').inner_text(), "Load shows an Undo toast")
    page.locator('#toast [data-toast-action]').tap(); page.wait_for_timeout(300)
    check(close(TOT(T), t0) and len(ENT(T)) == n0, "Undo removes exactly the loaded entries (totals back)", TOT(T))
    # copy yesterday = yesterday's totals; undo
    yt = TOT(Y)
    page.locator('[data-testid="dayplans-btn"]').tap(); page.wait_for_selector('[data-testid="dayplans-sheet"]')
    page.locator('[data-testid="dayplan-copy-yesterday"]').tap(); page.wait_for_timeout(300)
    e2 = ENT(T)
    check(close(TOT(T), plus(t0, yt)), "Copy yesterday adds exactly yesterday's totals", [TOT(T), yt])
    check(sorted((n["unit"], n["amount"]) for n in e2 if n["id"] not in IDS0) == sorted((x["unit"], x["amount"]) for x in ENT(Y)), "copied entries keep their units (tbsp / ml / g)")
    check(close(TOT(Y), yt), "yesterday itself is unchanged")
    home = page.locator('[data-testid="food-kcal-eaten"]').inner_text()
    check(home == page.evaluate("(n) => window.VELA_CATALOG.formatNumber(Math.round(n))", TOT(T)["kcal"]), "Home kcal updates after copy", home)
    page.locator('#toast [data-toast-action]').tap(); page.wait_for_timeout(300)
    check(close(TOT(T), t0) and len(ENT(T)) == n0, "Undo after copy restores the previous totals")
    # delete needs a confirm
    page.locator('[data-testid="dayplans-btn"]').tap(); page.wait_for_selector('[data-testid="dayplans-sheet"]')
    page.locator('[data-testid="dayplan-delete"]').first.tap(); page.wait_for_selector('[data-testid="dayplan-confirm"]')
    check(page.locator('[data-testid="dayplan-confirm-close"]').is_visible(), "delete confirm has a x close")
    page.screenshot(path=str(SHOTS / "10-dayplan-delete-confirm.png"))
    page.locator('[data-testid="dayplan-confirm-cancel"]').tap(); page.wait_for_selector('[data-testid="dayplans-sheet"]')
    check(page.evaluate("() => window.VELA_FOOD.dayPlans().length") == 1, "Cancel keeps the plan")
    page.locator('[data-testid="dayplan-delete"]').first.tap(); page.wait_for_selector('[data-testid="dayplan-confirm"]')
    page.locator('[data-testid="dayplan-confirm-delete"]').tap(); page.wait_for_timeout(300)
    check(page.evaluate("() => window.VELA_FOOD.dayPlans().length") == 0 and len(ENT(T)) == n0, "Delete removes the plan (logged food untouched)")
    page.locator('[data-testid="dayplans-close"]').tap(); page.wait_for_timeout(200)
    # a plan still loads after its food is deleted from My foods
    page.evaluate("(t) => { const F = window.VELA_FOOD; F.saveDayPlan(t, 'Pancake day'); F.deleteCustomFood('my-pancake'); }", T)
    page.reload(wait_until="networkidle"); page.add_style_tag(content=INSETS); page.wait_for_selector('[data-testid="food-card"]'); page.wait_for_timeout(300)
    t0 = TOT(T); n0 = len(ENT(T)); ptot = page.evaluate("() => window.VELA_FOOD.planTotals(window.VELA_FOOD.dayPlans()[0])")
    page.locator('[data-testid="dayplans-btn"]').tap(); page.wait_for_selector('[data-testid="dayplans-sheet"]')
    page.locator('[data-testid="dayplan-load"]').first.tap(); page.wait_for_timeout(300)
    names2 = [e["name"] for e in ENT(T)[n0:]]
    check("Protein pancake" in names2 and close(TOT(T), plus(t0, ptot)), "plan still loads (exact totals) after its food was deleted from My foods", names2)
    check(not errs, "[day plans] no page errors", errs)
    b.close()

    b, page, errs = boot(p, "dark")
    open_mine(page)
    page.screenshot(path=str(SHOTS / "4-my-foods-dark.png"))
    row(page, "Chili bowl").locator('[data-testid="my-food-delete"]').tap(); page.wait_for_selector('[data-testid="my-food-confirm"]'); page.wait_for_timeout(250)
    page.screenshot(path=str(SHOTS / "5-confirm-dialog-dark.png"))
    page.locator('[data-testid="my-food-confirm-delete"]').tap(); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "6-undo-toast-dark.png"))
    page.evaluate("(t) => { window.VELA_APP.closeSheet(); window.VELA_FOOD.saveDayPlan(t, 'Standard day'); window.VELA_APP.render(); document.getElementById('toast').classList.add('hidden'); }", ymd(0)); page.wait_for_timeout(300)
    page.evaluate("() => document.querySelector('[data-testid=food-card]').scrollIntoView({ block: 'center' })"); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "11-dayplans-button-dark.png"))
    page.locator('[data-testid="dayplans-btn"]').tap(); page.wait_for_selector('[data-testid="dayplans-sheet"]')
    check(page.locator('[data-testid="dayplan-copy-yesterday"]').is_disabled(), "[dark] Copy yesterday is disabled when yesterday is empty")
    page.wait_for_timeout(250); page.screenshot(path=str(SHOTS / "12-dayplans-sheet-dark.png"))
    check(not errs, "[dark] no page errors", errs)
    b.close()

print("FAILS:", fails)
