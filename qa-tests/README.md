# Vendora AI: QA regression suite

Automated checks used for the 1.6.1 review, plus the 1.7.0 Singapore MOM employment-compliance module. Run them before every release.

| Script | What it checks | Checks |
|--------|----------------|--------|
| `api_test.py` | Every API endpoint and workflow for all seven roles, permissions, scoping, validation, SMTP delivery | 480 |
| `sgc_test.py` | Singapore MOM compliance module (sgc.py): every module A-K, RBAC matrix, boundary/rounding cases (Part IV salary caps, OT/rest-day band edges, leave-proration half-up rounding), timezone/date-arithmetic edge cases (overnight and year-boundary shifts, leap-day retention), rule versioning never rewriting history, and a documented architectural finding on tenant isolation (this app has no tenant concept - see the test's own docstring) | 102 |
| `ui_e2e.py` | Real browser workflows: forms, uploads, offers and e-signature, careers page, HR, invoicing, admin | 140 |
| `ui_crawl.py` | Signs in as each role and opens every page in the sidebar, failing on any JavaScript error or failed request | 124 |
| `ui_modals.py` | Opens every dialog as Admin and records errors | 50 |

`sgc_test.py` also surfaces two findings worth specialist review rather than silently asserting around them (see checks `SGC-07` and `SGT-01` in its output): a numeric coincidence between the non-workman overtime rate-cap and the non-workman Part-IV eligibility cap that may make part of the OT rate-capping logic unreachable in practice, and the confirmed single-tenant architecture (the original task brief assumed multi-tenancy; the real codebase has none).

## Setup (once)

```bash
pip install playwright
playwright install chromium
```

## Running

The demo accounts start with a forced password change on a new database. `prepare_db.py` resets them to their demo passwords and clears the forced change, so run it after `start.py` has created the database and before each browser or API suite. It writes passwords directly and is for test databases only.

`policy_test.py` starts its own API servers on temporary databases (it needs no running server) and checks the Phase 1 security rules: demo accounts and the administrator bootstrap, the password rules, sign-in throttling and unlock, forced password change, security headers and CORS, careers consent versions, manual candidate scores, Singapore field encryption, CSV formula escaping and HSTS.

```bash
python3 qa-tests/policy_test.py
```

Each suite expects a **fresh demo database** (the demo data is created relative to today's date). Use a separate database file for the API suite and the browser suite.

```bash
# API suite
VENDORA_DB=/tmp/qa-api.db VENDORA_UPLOADS=/tmp/qa-api-uploads VENDORA_NO_BROWSER=1 python3 start.py &
python3 qa-tests/prepare_db.py /tmp/qa-api.db
VENDORA_DB=/tmp/qa-api.db python3 qa-tests/api_test.py
# stop the server (Ctrl+C or kill), then:

# Singapore compliance suite (needs its own fresh database, same reason as the API suite)
VENDORA_DB=/tmp/qa-sgc.db VENDORA_UPLOADS=/tmp/qa-sgc-uploads VENDORA_NO_BROWSER=1 python3 start.py &
VENDORA_DB=/tmp/qa-sgc.db python3 qa-tests/sgc_test.py
# stop the server, then:

# Browser suites
VENDORA_DB=/tmp/qa-ui.db VENDORA_UPLOADS=/tmp/qa-ui-uploads VENDORA_NO_BROWSER=1 python3 start.py &
python3 qa-tests/prepare_db.py /tmp/qa-ui.db
python3 qa-tests/ui_e2e.py
python3 qa-tests/prepare_db.py /tmp/qa-ui.db
python3 qa-tests/ui_crawl.py
python3 qa-tests/prepare_db.py /tmp/qa-ui.db
python3 qa-tests/ui_modals.py
```

Each script prints failures as it runs and writes a `results_*.json` file next to itself. The API suite uses port 2525 for a local test mail server and `VENDORA_DB` to back-date one record for the retention test. `sgc_test.py` also reads `VENDORA_DB` directly (for its own schema-introspection check) - run it against the same database the server was started with, exactly like `api_test.py`.
