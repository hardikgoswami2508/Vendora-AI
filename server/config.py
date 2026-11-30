"""
Vendora AI - runtime settings, read once from environment variables.

The defaults are safe for a hosted instance. start.py (local use) turns the demo accounts on.
See deploy/vendora.env.example and README.md for the full list.
"""
import os


def _flag(name, default):
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


# Demo accounts (admin@vendora.ai, recruiter@vendora.ai, ...) and the demo sign-in panel on the login screen.
# Off unless set, so a hosted instance never has accounts that use known passwords.
DEMO = _flag("VENDORA_DEMO", False)

# Administrator created on a database with no administrator, and restored if no active administrator exists.
ADMIN_EMAIL = os.environ.get("VENDORA_ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD = os.environ.get("VENDORA_ADMIN_PASSWORD", "")

# Browser origins allowed to call the API directly, comma-separated. A hosted instance serves the app from
# the same origin, so it needs none. start.py adds its frontend address automatically for local use.
CORS_ORIGINS = [o.strip() for o in os.environ.get("VENDORA_CORS_ORIGINS", "").split(",") if o.strip()]

# Set to 1 when a reverse proxy (deploy/Caddyfile) sits in front of the app. Client addresses are then read from
# the X-Forwarded-For entry the proxy adds, so sign-in throttling and audit logs see the real visitor.
TRUST_PROXY = _flag("VENDORA_TRUST_PROXY", False)

# Key that encrypts Singapore identity fields (NRIC and work pass numbers). It is never stored in the database.
FIELD_KEY = os.environ.get("VENDORA_FIELD_KEY", "").strip()
