"""
Vendora AI - account security: password hashing and rules, the demo account policy and the bootstrap administrator.
"""
import hashlib
import hmac
import secrets

import config

PBKDF2_ITERATIONS = 200_000
PASSWORD_MIN_LENGTH = 10

# Demo accounts and the default password each was seeded with. At start-up, an account that still uses its
# default password is treated as a demo account (see apply_account_policy). Accounts whose owners changed the
# password are never touched.
DEMO_DEFAULT_PASSWORDS = {
    "admin@vendora.ai": "admin123",
    "recruiter@vendora.ai": "demo123",
    "hr@vendora.ai": "demo123",
    "manager@vendora.ai": "demo123",
    "vendor@nexustech.io": "demo123",
    "leadership@vendora.ai": "demo123",
    "consultant@vendora.ai": "demo123",
}

# Passwords too common to accept, compared case-insensitively.
COMMON_PASSWORDS = {
    "password", "password1", "password12", "password123", "password1234", "passw0rd", "p@ssword", "p@ssw0rd",
    "qwerty", "qwerty123", "qwerty1234", "qwertyuiop", "letmein", "letmein123", "welcome", "welcome1", "welcome123",
    "123456", "1234567", "12345678", "123456789", "1234567890", "111111", "000000", "abc123", "iloveyou",
    "monkey123", "dragon123", "football1", "baseball1", "admin123", "administrator", "adminadmin", "changeme",
    "changeme1", "secret123", "vendora", "vendora123", "vendora2026", "vendoraai", "vendora-ai", "vendora@123",
    "company123", "office123", "hello1234", "trustno1", "sunshine1", "princess1", "master1234",
}


# Content Security Policy for every response. The app's pages use inline scripts and style attributes, so
# 'unsafe-inline' is needed for now; moving them to external files would let us drop it (see CHANGELOG).
CSP_DIRECTIVES = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
                  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                  "font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data: blob:; media-src 'self' blob:; "
                  "connect-src 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'")


def security_headers():
    """Headers sent with every response. Pages may be framed only by this site (and the local frontend in start.py)."""
    frame_sources = " ".join(["'self'"] + config.CORS_ORIGINS)
    return [
        ("Content-Security-Policy", f"{CSP_DIRECTIVES}; frame-ancestors {frame_sources}"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
    ]


def hash_password(pw):
    """Salted PBKDF2-SHA256 in the form pbkdf2$<salt>$<hex digest>."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), PBKDF2_ITERATIONS).hex()
    return f"pbkdf2${salt}${dk}"


def verify_password(pw, stored):
    if not stored:
        return False
    if stored.startswith("pbkdf2$"):
        try:
            _, salt, dk = stored.split("$", 2)
        except ValueError:
            return False
        test = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), PBKDF2_ITERATIONS).hex()
        return hmac.compare_digest(test, dk)
    # Legacy format from earlier builds (unsalted SHA-256). Upgraded to PBKDF2 on the next successful sign-in.
    return hmac.compare_digest(hashlib.sha256(pw.encode()).hexdigest(), stored)


def password_problem(pw):
    """Return a message when pw cannot be used as a new password, otherwise None."""
    if len(pw) < PASSWORD_MIN_LENGTH:
        return f"Password must be at least {PASSWORD_MIN_LENGTH} characters"
    if pw.lower() in COMMON_PASSWORDS:
        return "That password is too common. Choose a less predictable password"
    return None


def apply_account_policy(conn, log=print):
    """Start-up policy, run after every migration.

    1. VENDORA_DEMO on: a demo account that still uses its default password must choose a new password
       at its next sign-in.
    2. VENDORA_DEMO off: a demo account that still uses its default password is deactivated and signed out.
    3. No active administrator: the account named by VENDORA_ADMIN_EMAIL and VENDORA_ADMIN_PASSWORD is
       created or restored. Without those settings a warning is printed and nobody can sign in as administrator.
    """
    c = conn.cursor()
    for email, default_pw in DEMO_DEFAULT_PASSWORDS.items():
        row = c.execute("SELECT id, active, password_hash FROM users WHERE LOWER(email)=?", (email,)).fetchone()
        if not row or not verify_password(default_pw, row["password_hash"]):
            continue
        if config.DEMO:
            c.execute("UPDATE users SET must_change_password=1 WHERE id=?", (row["id"],))
        elif row["active"]:
            c.execute("UPDATE users SET active=0 WHERE id=?", (row["id"],))
            c.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))
            log(f"   Demo account {email} is deactivated: it still uses its demo password and VENDORA_DEMO is off.")

    if not c.execute("SELECT 1 FROM users WHERE role='admin' AND active=1").fetchone():
        if not config.ADMIN_EMAIL:
            log("   WARNING: no active administrator. Set VENDORA_ADMIN_EMAIL and VENDORA_ADMIN_PASSWORD, then restart.")
        elif password_problem(config.ADMIN_PASSWORD):
            log(f"   WARNING: VENDORA_ADMIN_PASSWORD is not acceptable ({password_problem(config.ADMIN_PASSWORD)}). "
                f"No administrator was set.")
        else:
            digest = hash_password(config.ADMIN_PASSWORD)
            existing = c.execute("SELECT id FROM users WHERE LOWER(email)=?", (config.ADMIN_EMAIL,)).fetchone()
            if existing:
                c.execute("UPDATE users SET role='admin', active=1, password_hash=?, must_change_password=0 WHERE id=?",
                          (digest, existing["id"]))
                c.execute("DELETE FROM sessions WHERE user_id=?", (existing["id"],))
            else:
                c.execute("INSERT INTO users (name, email, password_hash, role, active, must_change_password) "
                          "VALUES ('Administrator', ?, ?, 'admin', 1, 0)", (config.ADMIN_EMAIL, digest))
            log(f"   Administrator account set from VENDORA_ADMIN_EMAIL: {config.ADMIN_EMAIL}")
    conn.commit()
