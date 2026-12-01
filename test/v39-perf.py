"""Home<->Program transition profile: swipe AND tap, CPU 6x, cold (latent) images.
Samples every frame: frame dt, scrollTop + rect of each visible pane, layout-shift. Prints/writes JSON."""
import functools, http.server, json, os, socketserver, statistics, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(os.environ.get("ROOT", Path(__file__).resolve().parent.parent))
OUT = Path(os.environ.get("PERF_OUT", ROOT / "drafts" / "tab-perf.json"))
LABEL = os.environ.get("PERF_LABEL", "measure")
RUNS = int(os.environ.get("PERF_RUNS", "3"))
CPU = float(os.environ.get("PERF_CPU", "6"))
LATENCY = int(os.environ.get("PERF_LATENCY", "350"))

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = os.environ.get("URL") or f"http://127.0.0.1:{httpd.server_address[1]}/"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
INSETS = ":root { --safe-top: 62px !important; --safe-bottom: 34px !important; }"

HOOK = """() => {
  window.__tp = { frames: [], cls: 0, on: false, lt: [], click: 0 };
  try { new PerformanceObserver((l) => { for (const e of l.getEntries()) if (window.__tp.on) window.__tp.lt.push(e.duration); }).observe({ entryTypes: ['longtask'] }); } catch (e) {}
  try {
    new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__tp.cls += e.value; })
      .observe({ type: 'layout-shift', buffered: false });
  } catch (e) {}
  const tabOf = (el) => el.querySelector('[data-testid="program-tab"]') ? 'program'
      : (el.querySelector('[data-testid="home-blocks"]') ? 'home' : 'other');
  let last = 0;
  function sample(t, dtv) {
    const panes = [];
    document.querySelectorAll('.content').forEach((el) => {
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || r.width === 0) return;
      if (r.right <= 1 || r.left >= innerWidth - 1) return;
      panes.push({ tab: tabOf(el), y: el.scrollTop, top: Math.round(r.top * 10) / 10, h: Math.round(r.height * 10) / 10, x: Math.round(r.left * 10) / 10, id: el.id || '' });
    });
    const hdr = document.getElementById('header');
    window.__tp.frames.push({ t, dt: dtv, panes,
      hdr: hdr ? (getComputedStyle(hdr).display === 'none' ? 0 : Math.round(hdr.getBoundingClientRect().height)) : -1,
      view: window.VELA_APP && window.VELA_APP.view });
  }
  function tick(t) {
    if (!window.__tp.on) return;
    sample(t, last ? t - last : 0);
    last = t;
    requestAnimationFrame(tick);
  }
  window.__tpStart = () => { window.__tp.frames = []; window.__tp.cls = 0; window.__tp.lt = []; window.__tp.click = 0; window.__tp.on = true; last = 0; sample(performance.now(), 0); requestAnimationFrame(tick); };
  window.__tpStop = () => { window.__tp.on = false; return { frames: window.__tp.frames, cls: window.__tp.cls, lt: window.__tp.lt, click: window.__tp.click }; };
}"""


def boot(p, cpu=True):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--disable-dev-shm-usage"])
    c = b.new_context(viewport={"width": 390, "height": 844}, screen={"width": 390, "height": 844},
                      device_scale_factor=3, is_mobile=True, has_touch=True, user_agent=UA)
    page = c.new_page()
    page.goto(URL, wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.reload(wait_until="networkidle")
    if page.locator('[data-testid="days-setup"]').count():
        page.locator('[data-testid="days-option-4"]').tap()
        page.wait_for_selector('[data-testid="days-setup"]', state="detached")
    page.add_style_tag(content=INSETS)
    page.wait_for_selector('[data-testid="tab-home"]')
    return b, c, page


def set_scroll(page, y):
    return page.evaluate("""(y) => { const c = document.getElementById('content'); c.scrollTop = y; return c.scrollTop; }""", y)


def tap_tab(page, tab):
    page.evaluate("""(t) => { const t0 = performance.now(); document.querySelector('[data-testid="tab-' + t + '"]').click(); if (window.__tp) window.__tp.click = performance.now() - t0; }""", tab)


def swipe(page, dx, frac_x):
    box = page.locator("#content").bounding_box()
    sx = box["x"] + box["width"] * frac_x
    sy = box["y"] + box["height"] * 0.5
    page.mouse.move(sx, sy)
    page.mouse.down()
    steps = 24
    for i in range(1, steps + 1):
        page.mouse.move(sx + dx * i / steps, sy)
        page.wait_for_timeout(10)
    page.mouse.up()


def fstats(frames):
    d = [f["dt"] for f in frames if f["dt"]]
    if not d:
        return {"n": 0}
    s = sorted(d)
    dropped = sum(max(0, int(x / 16.7 + 0.5) - 1) for x in d)
    return {"n": len(d), "mean_ms": round(statistics.fmean(d), 1), "p95_ms": round(s[int(0.95 * (len(s) - 1))], 1),
            "max_ms": round(max(d), 1), "over20": sum(1 for x in d if x > 20), "dropped_est": dropped}


def analyze(frames, start_tab_y, end_tab, end_y_expected):
    """scrollTop / vertical-jump analysis of every visible pane across the frames."""
    series = {}
    for f in frames:
        for pn in f["panes"]:
            series.setdefault(pn["tab"], []).append((f["t"], pn["y"], pn["top"], pn["h"]))
    res = {}
    for tab, rows in series.items():
        ys = [r[1] for r in rows]
        tops = [r[2] for r in rows]
        hs = [r[3] for r in rows]
        ups = [ys[i - 1] - ys[i] for i in range(1, len(ys)) if ys[i - 1] - ys[i] > 2]
        res[tab] = {
            "frames": len(rows), "y_first": round(ys[0], 1), "y_last": round(ys[-1], 1),
            "y_min": round(min(ys), 1), "y_max": round(max(ys), 1),
            "scroll_up_events": len(ups), "max_scroll_up_px": round(max(ups), 1) if ups else 0,
            "top_range_px": round(max(tops) - min(tops), 1),
            "height_range_px": round(max(hs) - min(hs), 1),
        }
    hdrs = sorted(set(f["hdr"] for f in frames))
    return {"panes": res, "header_heights_seen": hdrs}


def scenario(page, client, kind):
    """kind: 'swipe' or 'tap'. Home(scrolled 280) -> Program -> (scroll 145) -> Home. Returns metrics per leg."""
    out = {}
    # make sure we start on Home with scroll
    tap_tab(page, "home"); page.wait_for_timeout(900)
    home_y = set_scroll(page, 280)
    page.wait_for_timeout(120)
    page.evaluate(HOOK)
    # leg 1: Home -> Program
    page.evaluate("() => window.__tpStart()")
    if kind == "swipe":
        swipe(page, -200, 0.78)
    else:
        tap_tab(page, "program")
    page.wait_for_timeout(1100)
    leg = page.evaluate("() => window.__tpStop()")
    view = page.evaluate("() => window.VELA_APP.view")
    prog_y_end = page.evaluate("() => document.getElementById('content').scrollTop")
    out["home_to_program"] = {"view_after": view, "frame": fstats(leg["frames"]), "cls": round(leg["cls"], 4), "longtask_ms": round(sum(leg["lt"]), 1), "longtasks": len(leg["lt"]), "click_ms": round(leg["click"], 1),
                              "end_scrollTop": prog_y_end, **analyze(leg["frames"], home_y, "program", 0)}
    prog_y = set_scroll(page, 145)
    page.wait_for_timeout(120)
    # leg 2: Program -> Home
    page.evaluate("() => window.__tpStart()")
    if kind == "swipe":
        swipe(page, 200, 0.30)
    else:
        tap_tab(page, "home")
    page.wait_for_timeout(1100)
    leg = page.evaluate("() => window.__tpStop()")
    view = page.evaluate("() => window.VELA_APP.view")
    home_end = page.evaluate("() => document.getElementById('content').scrollTop")
    out["program_to_home"] = {"view_after": view, "frame": fstats(leg["frames"]), "cls": round(leg["cls"], 4), "longtask_ms": round(sum(leg["lt"]), 1), "longtasks": len(leg["lt"]), "click_ms": round(leg["click"], 1),
                              "end_scrollTop": home_end, "expected_home": home_y, **analyze(leg["frames"], prog_y, "home", home_y)}
    # leg 3: Home -> Program again (Program should come back at 145, not 0)
    page.evaluate("() => window.__tpStart()")
    if kind == "swipe":
        swipe(page, -200, 0.78)
    else:
        tap_tab(page, "program")
    page.wait_for_timeout(1100)
    leg = page.evaluate("() => window.__tpStop()")
    prog_end = page.evaluate("() => document.getElementById('content').scrollTop")
    out["home_to_program_again"] = {"view_after": page.evaluate("() => window.VELA_APP.view"), "frame": fstats(leg["frames"]),
                                    "cls": round(leg["cls"], 4), "longtask_ms": round(sum(leg["lt"]), 1), "longtasks": len(leg["lt"]), "click_ms": round(leg["click"], 1), "end_scrollTop": prog_end, "expected_program": prog_y,
                                    **analyze(leg["frames"], home_y, "program", prog_y)}
    return out


def render_cost(page):
    return page.evaluate("""() => {
      const A = window.VELA_APP; const t0 = performance.now();
      for (let i = 0; i < 5; i++) A.render();
      const per = (performance.now() - t0) / 5;
      const c = document.getElementById('content');
      return { render_ms_avg: Math.round(per * 10) / 10, dom_nodes_content: c.getElementsByTagName('*').length,
               dom_nodes_total: document.getElementsByTagName('*').length, imgs: c.getElementsByTagName('img').length };
    }""")


with sync_playwright() as p:
    all_runs = []
    for i in range(RUNS):
        b, c, page = boot(p)
        client = c.new_cdp_session(page)
        client.send("Network.enable")
        client.send("Network.setCacheDisabled", {"cacheDisabled": True})
        client.send("Network.emulateNetworkConditions", {"offline": False, "latency": LATENCY, "downloadThroughput": 1.5 * 1024 * 1024 / 8 * 8, "uploadThroughput": 1024 * 1024})
        client.send("Emulation.setCPUThrottlingRate", {"rate": CPU})
        ver = page.evaluate("() => window.VELA_APP.version")
        run = {"version": ver}
        run["render_cost_home"] = render_cost(page)
        for kind in ("swipe", "tap"):
            run[kind] = scenario(page, client, kind)
        errs = []
        run["errors"] = errs
        all_runs.append(run)
        b.close()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"label": LABEL, "cpu": CPU, "latency_ms": LATENCY, "runs": all_runs}, indent=2))
    # compact summary
    def med(vals):
        vals = [v for v in vals if v is not None]
        return round(statistics.median(vals), 2) if vals else None
    summ = {"label": LABEL, "version": all_runs[0]["version"], "cpu": CPU}
    for kind in ("swipe", "tap"):
        for leg in ("home_to_program", "program_to_home", "home_to_program_again"):
            L = [r[kind][leg] for r in all_runs]
            panes = {}
            for tab in ("home", "program"):
                ups = [r["panes"].get(tab, {}).get("scroll_up_events", 0) for r in L]
                mu = [r["panes"].get(tab, {}).get("max_scroll_up_px", 0) for r in L]
                tr = [r["panes"].get(tab, {}).get("top_range_px", 0) for r in L]
                hr = [r["panes"].get(tab, {}).get("height_range_px", 0) for r in L]
                panes[tab] = {"scroll_up_events": med(ups), "max_scroll_up_px": med(mu), "top_range_px": med(tr), "height_range_px": med(hr)}
            summ[f"{kind}.{leg}"] = {
                "end_scrollTop": med([r["end_scrollTop"] for r in L]),
                "mean_ms": med([r["frame"].get("mean_ms") for r in L]), "p95_ms": med([r["frame"].get("p95_ms") for r in L]),
                "max_ms": med([r["frame"].get("max_ms") for r in L]), "dropped": med([r["frame"].get("dropped_est") for r in L]),
                "cls": med([r["cls"] for r in L]), "longtask_ms": med([r["longtask_ms"] for r in L]), "click_ms": med([r["click_ms"] for r in L]), "header_heights": L[0]["header_heights_seen"], "panes": panes,
            }
    summ["render_cost_home"] = all_runs[0]["render_cost_home"]
    print(json.dumps(summ, indent=1))
    (OUT.with_name(OUT.stem + "-summary.json")).write_text(json.dumps(summ, indent=2))
httpd.shutdown()
