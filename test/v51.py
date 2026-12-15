"""VELA v51 (draft): edit a food you created (name, calories, protein, carbs, fat, serving size, per 100 g / per 100 ml).

Tap still logs the food. Edit opens the form. Saving updates that food only:
diary entries, saved meals and day plans keep the name and numbers they stored.
Favourites point at the food, so they show the new name and numbers.
Demo data only. 390x844.
"""
import datetime, functools, http.server, os, socketserver, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
SHOTS = Path(os.environ.get("SHOTS", "/opt/cursor/artifacts"))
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
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 54px !important; --safe-bottom: 34px !important; }"

def ymd(d):
    return (datetime.date.today() + datetime.timedelta(days=d)).isoformat()

SEED = """([past, today]) => {
  const F = window.VELA_FOOD;
  const cottage = F.saveCustomFood({ id: 'my-cottage', name: 'Cottage cheese', basis: '100g', servingG: 150, kcal: 98, p: 11, c: 3.4, f: 4.3 });
  F.saveCustomFood({ id: 'my-oats', name: 'Rolled oats', basis: '100g', kcal: 372, p: 13, c: 60, f: 7 });
  F.load().foods['my-cottage'].density = 0.4; F.save();
  F.logFood(past, 'breakfast', cottage, 200, 'g');
  const s = F.load(); s.favourites = ['my-cottage']; F.save();
  F.saveMealFromDay(past, 'breakfast', 'Morning bowl');
  F.saveDayPlan(past, 'Old plan');
}"""

def boot(p, theme):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent=UA, service_workers="block")
    c.add_init_script("try { localStorage.setItem('vela-theme-v1', '%s'); } catch (e) {}" % theme)
    page = c.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.wait_for_selector('[data-testid="tab-home"]')
    page.evaluate(SEED, [ymd(-3), ymd(0)])
    page.reload(wait_until="networkidle")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')
    page.wait_for_timeout(300)
    return b, page, errs

def open_mine(page):
    page.evaluate("() => window.VELA_FOOD.openAdd('lunch')")
    page.wait_for_selector('[data-testid="add-food-sheet"]')
    page.locator('[data-testid="add-tab-mine"]').tap()
    page.wait_for_selector('[data-testid="my-foods"]')
    page.wait_for_timeout(250)

def names(page):
    return page.eval_on_selector_all('[data-testid="my-food-row"] .fr-name', "els => els.map(e => e.textContent)")

def row(page, name):
    return page.locator('[data-testid="my-food-row"]', has_text=name)

def blur(page):
    page.evaluate("document.activeElement && document.activeElement.blur()")

def shot(page, name):
    blur(page)
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / name))

def fill_edit(page):
    page.fill('[data-testid="cf-name"]', "High protein cottage")
    page.locator('[data-testid="cf-basis-100ml"]').tap()
    page.fill('[data-testid="cf-serving"]', "180")
    page.fill('[data-testid="cf-kcal"]', "110")
    page.fill('[data-testid="cf-p"]', "14")
    page.fill('[data-testid="cf-c"]', "2")
    page.fill('[data-testid="cf-f"]', "3")

with sync_playwright() as p:
    b, page, errs = boot(p, "light")
    PAST, TODAY = ymd(-3), ymd(0)
    open_mine(page)
    check(names(page) == ["Cottage cheese", "Rolled oats"], "My foods lists the created foods", names(page))
    check(page.locator('[data-testid="my-food-edit"]').count() == 2, "every created food has an Edit button")
    check(page.locator('[data-testid="my-food-delete"]').count() == 2, "trash buttons are still there")
    check("Edit changes the name" in page.locator('[data-testid="my-foods-hint"]').inner_text(), "My foods explains Edit vs tap-to-log")
    shot(page, "v51_my_foods_edit_light.png")

    # tap still logs (amount sheet), it does not open the editor
    row(page, "Cottage cheese").locator('[data-testid="food-result"]').tap()
    page.wait_for_selector('[data-testid="amount-sheet"]')
    check(page.locator('[data-testid="custom-food-sheet"]').count() == 0, "tapping the food opens the amount sheet, not the editor")
    page.locator('[data-testid="amount-sheet"] [data-food="back-to-add"]').tap()
    page.wait_for_selector('[data-testid="my-foods"]')

    # delete from the edit screen still confirms, and x closes without deleting
    row(page, "Rolled oats").locator('[data-testid="my-food-edit"]').tap()
    page.wait_for_selector('[data-testid="custom-food-sheet"]')
    check(page.locator('[data-testid="custom-food-sheet"] h2').inner_text() == "Edit food", "editor title is Edit food")
    check(page.locator('[data-testid="cf-close"]').is_visible(), "edit screen has a x close button")
    page.locator('[data-testid="cf-delete"]').tap()
    page.wait_for_selector('[data-testid="my-food-confirm"]')
    check("Rolled oats" in page.locator('[data-testid="my-food-confirm"] h2').inner_text(), "delete confirm from the editor names the food")
    check(page.locator('[data-testid="my-food-confirm-close"]').is_visible(), "delete confirm still has a x close button")
    page.locator('[data-testid="my-food-confirm-close"]').tap()
    page.wait_for_selector('[data-testid="my-foods"]')
    check("Rolled oats" in names(page), "x on the delete confirm keeps the food")

    # x on the editor discards unsaved changes
    row(page, "Cottage cheese").locator('[data-testid="my-food-edit"]').tap()
    page.wait_for_selector('[data-testid="cf-name"]')
    check(page.locator('[data-testid="cf-name"]').input_value() == "Cottage cheese", "name is filled in")
    check(page.locator('[data-testid="cf-kcal"]').input_value() == "98", "calories are filled in", page.locator('[data-testid="cf-kcal"]').input_value())
    check(page.locator('[data-testid="cf-p"]').input_value() == "11", "protein is filled in")
    check(page.locator('[data-testid="cf-c"]').input_value() == "3,4", "carbs are filled in", page.locator('[data-testid="cf-c"]').input_value())
    check(page.locator('[data-testid="cf-f"]').input_value() == "4,3", "fat is filled in", page.locator('[data-testid="cf-f"]').input_value())
    check(page.locator('[data-testid="cf-serving"]').input_value() == "150", "serving size is filled in")
    check("on" in (page.locator('[data-testid="cf-basis-100g"]').get_attribute("class") or ""), "per 100 g is selected")
    check("already logged" in page.locator('[data-testid="cf-logged-note"]').inner_text().lower(), "editor says logged food keeps its old numbers")
    page.fill('[data-testid="cf-name"]', "Nope")
    page.locator('[data-testid="cf-close"]').tap()
    page.wait_for_selector('[data-testid="my-foods"]')
    check(names(page) == ["Cottage cheese", "Rolled oats"], "x close discards the rename", names(page))

    before = page.evaluate("""(past) => {
      const s = window.VELA_FOOD.load();
      const copy = JSON.parse(JSON.stringify(s));
      const edited = copy.foods['my-cottage'];
      delete copy.foods['my-cottage'];
      return { rest: JSON.stringify(copy), entry: JSON.stringify(s.days[past].breakfast[0]), oats: JSON.stringify(s.foods['my-oats']) };
    }""", PAST)

    row(page, "Cottage cheese").locator('[data-testid="my-food-edit"]').tap()
    page.wait_for_selector('[data-testid="cf-name"]')
    fill_edit(page)
    check("on" in (page.locator('[data-testid="cf-basis-100ml"]').get_attribute("class") or ""), "per 100 ml can be selected")
    check("on" not in (page.locator('[data-testid="cf-basis-100g"]').get_attribute("class") or "").split(), "per 100 g is no longer selected")
    shot(page, "v51_edit_food_filled_light.png")
    page.locator('[data-testid="cf-save"]').tap()
    page.wait_for_selector('[data-testid="my-foods"]')
    page.wait_for_timeout(250)
    toast = page.locator("#toast")
    check(toast.is_visible() and "Food updated" in toast.inner_text(), "save confirms the food was updated", toast.inner_text())
    page.evaluate("document.getElementById('toast').classList.add('hidden')")
    check(names(page) == ["High protein cottage", "Rolled oats"], "My foods shows the new name", names(page))
    meta = row(page, "High protein cottage").locator(".fr-meta").inner_text()
    check("110 kcal" in meta and "100 ml" in meta, "My foods shows the new calories per 100 ml", meta)
    shot(page, "v51_my_foods_after_save_light.png")

    after = page.evaluate("""(past) => {
      const F = window.VELA_FOOD, s = F.load(), food = s.foods['my-cottage'];
      const copy = JSON.parse(JSON.stringify(s));
      delete copy.foods['my-cottage'];
      const meal = s.meals[0].items[0], plan = s.dayPlans[0].items.breakfast[0];
      return {
        rest: JSON.stringify(copy),
        entry: JSON.stringify(s.days[past].breakfast[0]),
        oats: JSON.stringify(s.foods['my-oats']),
        food: { name: food.name, basis: food.basis, perMl: !!food.perMl, density: food.density, kcal: food.per100.kcal, p: food.per100.p, c: food.per100.c, f: food.per100.f, sg: food.serving && food.serving.g, label: food.serving && food.serving.label, id: food.id },
        fav: s.favourites.slice(),
        meal: { name: meal.name, kcal: meal.kcal, p: meal.p, c: meal.c, f: meal.f },
        plan: { name: plan.name, kcal: plan.kcal, p: plan.p, c: plan.c, f: plan.f },
      };
    }""", PAST)
    check(after["rest"] == before["rest"], "nothing else in saved data changed (days, meals, plans, the other food)")
    check(after["entry"] == before["entry"], "the logged breakfast entry is byte-for-byte unchanged")
    check(after["oats"] == before["oats"], "the other created food is unchanged")
    check(after["food"] == {"name": "High protein cottage", "basis": "100ml", "perMl": True, "density": 0.4, "kcal": 110, "p": 14, "c": 2, "f": 3, "sg": 180, "label": "180 ml", "id": "my-cottage"}, "saved food has the new name, per 100 ml numbers, serving, and its old density", after["food"])
    check(after["fav"] == ["my-cottage"], "it stays a favourite")
    check(after["meal"]["name"] == "Cottage cheese" and after["meal"]["kcal"] == 196, "saved meal keeps the old name and 196 kcal", after["meal"])
    check(after["plan"]["name"] == "Cottage cheese" and after["plan"]["kcal"] == 196, "day plan keeps the old name and 196 kcal", after["plan"])

    page.locator('[data-testid="add-tab-fav"]').tap()
    page.wait_for_selector('[data-testid="fav-row"]')
    fav_txt = page.locator('[data-testid="fav-row"]').inner_text()
    check("High protein cottage" in fav_txt and "110 kcal" in fav_txt and "100 ml" in fav_txt, "Favourites shows the updated food", fav_txt)

    # a new log uses the new name and numbers; the past entry still does not
    page.locator('[data-testid="add-tab-mine"]').tap()
    page.wait_for_selector('[data-testid="my-foods"]')
    row(page, "High protein cottage").locator('[data-testid="food-result"]').tap()
    page.wait_for_selector('[data-testid="amount-sheet"]')
    per = page.locator('[data-testid="per100"]').inner_text()
    check("100 ml" in per.lower() and "110" in per, "amount sheet shows the edited per 100 ml", per)
    page.fill('[data-testid="amount-input"]', "100")
    page.wait_for_timeout(150)
    check(page.locator('[data-testid="amount-kcal"]').inner_text() == "110", "100 ml of the edited food is 110 kcal", page.locator('[data-testid="amount-kcal"]').inner_text())
    page.locator('[data-testid="amount-save"]').tap()
    page.wait_for_timeout(300)
    logged = page.evaluate("""(t) => { const it = window.VELA_FOOD.load().days[t].lunch.slice(-1)[0]; return { name: it.name, amount: it.amount, unit: it.unit, kcal: it.kcal, p: it.p, c: it.c, f: it.f }; }""", TODAY)
    check(logged == {"name": "High protein cottage", "amount": 100, "unit": "ml", "kcal": 110, "p": 14, "c": 2, "f": 3}, "the new log stores the new name and numbers", logged)
    check(page.evaluate("(past) => JSON.stringify(window.VELA_FOOD.load().days[past].breakfast[0])", PAST) == before["entry"], "logging again did not rewrite the past entry")

    page.reload(wait_until="networkidle")
    page.wait_for_timeout(400)
    persisted = page.evaluate("""(past) => {
      const s = window.VELA_FOOD.load(), food = s.foods['my-cottage'], old = s.days[past].breakfast[0];
      return { name: food.name, kcal: food.per100.kcal, basis: food.basis, perMl: !!food.perMl, sg: food.serving.g, density: food.density,
        oldName: old.name, oldKcal: old.kcal, meal: s.meals[0].items[0].name, plan: s.dayPlans[0].items.breakfast[0].name, fav: s.favourites.slice() };
    }""", PAST)
    today_item = page.evaluate("(t) => { const it = window.VELA_FOOD.load().days[t].lunch.slice(-1)[0]; return { name: it.name, kcal: it.kcal }; }", TODAY)
    check(persisted["name"] == "High protein cottage" and persisted["kcal"] == 110 and persisted["basis"] == "100ml" and persisted["perMl"] and persisted["sg"] == 180 and persisted["density"] == 0.4, "after reload the edited food is still saved", persisted)
    check(persisted["oldName"] == "Cottage cheese" and persisted["oldKcal"] == 196, "after reload the past entry is still the old name and 196 kcal", persisted)
    check(persisted["meal"] == "Cottage cheese" and persisted["plan"] == "Cottage cheese" and persisted["fav"] == ["my-cottage"], "after reload the meal, day plan and favourite are intact", persisted)
    check(today_item == {"name": "High protein cottage", "kcal": 110}, "after reload the new log is intact", today_item)

    page.evaluate("(d) => { window.VELA_FOOD.day = d; window.VELA_APP.openFood(); }", PAST)
    page.wait_for_selector('[data-testid="food-page"]')
    page.wait_for_timeout(300)
    item = page.locator('[data-testid="meal-breakfast"] [data-testid="food-item"]').inner_text()
    check("Cottage cheese" in item and "196" in item, "the past day on the Food page still shows the old name and 196 kcal", item)
    check("High protein cottage" not in page.locator('[data-testid="food-page"]').inner_text(), "the past day does not show the new name")

    sw = page.evaluate("() => fetch('sw.js', { cache: 'no-store' }).then(r => r.text())")
    ver = page.evaluate("() => [window.VELA_APP.version, window.VELA_APP.cache]")
    check('const CACHE = "vela-v51"' in sw, "service worker cache is vela-v51")
    check(ver == ["51", "vela-v51"], "app version 51 / cache vela-v51", ver)
    check(not errs, "[light] no page errors", errs)
    b.close()

    # dark theme: the filled editor
    b, page, errs = boot(p, "dark")
    open_mine(page)
    row(page, "Cottage cheese").locator('[data-testid="my-food-edit"]').tap()
    page.wait_for_selector('[data-testid="cf-name"]')
    fill_edit(page)
    check(page.locator('[data-testid="cf-close"]').is_visible(), "[dark] edit screen has a x close button")
    shot(page, "v51_edit_food_filled_dark.png")
    check(not errs, "[dark] no page errors", errs)
    b.close()

httpd.shutdown()
print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
