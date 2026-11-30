#!/usr/bin/env python3
"""
Prepare a QA database for the browser and API suites.

Sets each demo account back to its demo password, clears the forced password change and clears recorded
sign-in failures. Run it after start.py has created the database and before each suite:

    python3 qa-tests/prepare_db.py /tmp/qa-api.db

This writes passwords directly, bypassing the password rules. Use it on test databases only.
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
import security  # noqa: E402


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 qa-tests/prepare_db.py <database file>")
    conn = sqlite3.connect(sys.argv[1])
    prepared = 0
    for email, password in security.DEMO_DEFAULT_PASSWORDS.items():
        row = conn.execute("SELECT id FROM users WHERE LOWER(email)=?", (email,)).fetchone()
        if not row:
            continue
        conn.execute("UPDATE users SET password_hash=?, must_change_password=0, active=1 WHERE id=?",
                     (security.hash_password(password), row[0]))
        prepared += 1
    conn.execute("DELETE FROM login_attempts WHERE success=0")
    conn.commit()
    conn.close()
    print(f"prepare_db: {prepared} demo account(s) reset to their demo passwords; sign-in failures cleared")


if __name__ == "__main__":
    main()
