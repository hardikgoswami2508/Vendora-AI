"""Log in as every role, open every page in the sidebar and record JS errors, failed API calls and broken pages."""
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

WEB = os.environ.get("WEB", "http://localhost:3000")
SHOTS = os.environ.get("SHOTS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots"))
os.makedirs(SHOTS, exist_ok=True)
ROLES = {"admin": ("admin@vendora.ai", "admin123"), "recruiter": ("recruiter@vendora.ai", "demo123"), "hr": ("hr@vendora.ai", "demo123"),
         "hm": ("manager@vendora.ai", "demo123"), "vendor": ("vendor@nexustech.io", "demo123"), "mgmt": ("leadership@vendora.ai", "demo123"),
         "emp": ("consultant@vendora.ai", "demo123")}
OUT = []


def rec(fid, module, feature, ok, detail=""):
    OUT.append({"id": fid, "module": module, "feature": feature, "pass": bool(ok), "detail": str(detail)[:800]})
    if not ok:
        print(f"  FAIL {fid} {feature} :: {str(detail)[:500]}", flush=True)


def wait_idle(page, ms=900):
    page.wait_for_timeout(ms)
    try:
        page.wait_for_load_state("networkidle", timeout=5000)
    except Exception:
        pass


def login(page, role):
    email, pw = ROLES[role]
    page.goto(WEB + "/")
    page.wait_for_selector("#login-email", timeout=10000)
    page.fill("#login-email", email)
    page.fill("#login-pw", pw)
    page.click("#login-btn")
    page.wait_for_function("typeof USER !== 'undefined' && !!USER && document.getElementById('root').style.display !== 'none'", timeout=15000)
    wait_idle(page, 1200)


def main(roles):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for role in roles:
            print(f"== role {role}", flush=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            errors, bad = [], []
            page.on("console", lambda m: errors.append(("console", m.text)) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(("pageerror", str(e))))
            page.on("response", lambda r: bad.append((r.status, r.request.method, r.url.replace(WEB, "").replace("http://localhost:8000", ""))) if r.status >= 400 else None)
            try:
                login(page, role)
            except Exception as e:
                rec(f"UI-LOGIN-{role}", "UI", f"Sign in as {role}", False, e)
                ctx.close()
                continue
            rec(f"UI-LOGIN-{role}", "UI: Sign in", f"Sign in through the login screen as {role}", not errors, errors)
            navs = page.evaluate("[...document.querySelectorAll('.nav-item')].filter(e => e.offsetParent !== null).map(e => e.id.replace('nav-',''))")
            rec(f"UI-NAV-{role}", "UI: Navigation", f"Sidebar for {role}: {', '.join(navs)}", len(navs) > 0, navs)
            for nav in navs:
                errors.clear()
                bad.clear()
                page.evaluate(f"goTo('{nav}')")
                wait_idle(page, 1300)
                txt = page.inner_text("#page-area")
                broken = "Could not load this page" in txt
                page.screenshot(path=f"{SHOTS}/{role}_{nav}.png", full_page=False)
                rec(f"UI-PAGE-{role}-{nav}", "UI: Pages", f"{role}: page '{nav}' renders without errors",
                    not broken and not errors and not [b for b in bad if b[0] >= 400],
                    {"broken": broken, "errors": errors[:5], "http": bad[:5], "text": txt[:150] if broken else ""})
            ctx.close()
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1:] or list(ROLES))
    with open(os.environ.get("OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_ui_crawl.json")), "w") as f:
        json.dump(OUT, f, indent=1)
    print("TOTAL", len(OUT), "FAIL", sum(1 for r in OUT if not r["pass"]))
