# Vendora AI: Phase 1 security release, migration note

This note is for whoever deploys the update (the Render service or the Linux server). Read it before the first start on the hosted instance. Back up the database first.

## What changes for people using the app

Demo accounts are no longer created on a hosted instance. On the first start after the update, any demo account that still uses its demo password is deactivated. Records created by the demo data (vendors, candidates, employees, invoices) are not removed automatically; see "Demo records" below.

Passwords must now be at least 10 characters and must not be on a short list of common passwords. The 6-character rule is gone everywhere: user creation, password resets, profile changes and the employee first sign-in.

Sign-in throttling no longer locks an account for 15 minutes after five failures. After five failures an account waits 5 seconds before its next attempt, and the wait doubles with each further failure up to 5 minutes. An address is paused for 15 minutes after 30 failed attempts. Administrators can clear a wait with the Unlock endpoint, and a password reset also clears it.

Manual candidates are no longer given a random AI score. Their score stays blank until a CV is analysed or someone enters a score.

Editing the careers consent statement or the privacy notice creates a new notice version automatically. Each application records the version the applicant saw, and every version's wording is kept on record.

CSV exports prefix cells that start with `=`, `+`, `-`, `@`, a tab or a carriage return with an apostrophe, so spreadsheet programs show them as text.

## Before the first start on the hosted instance

1. Add the new dependency. The application now needs the `cryptography` package. Merge the `requirements.txt` in this release into the one already in your GitHub repository, keeping your existing lines. On Render, the build command must install it (`pip install -r requirements.txt`).

2. Create the two secrets. Run this once on any computer with Python, and store both values in your password manager:

       python -c "import secrets; print(secrets.token_urlsafe(32))"

   Use one result as the field key. Use the other, or a password of your choice, as the administrator password. The password must be at least 10 characters and must not be a common word.

3. Set these environment variables on the host:

   - `VENDORA_ADMIN_EMAIL`: the email address of the administrator who will sign in.
   - `VENDORA_ADMIN_PASSWORD`: that administrator's password.
   - `VENDORA_FIELD_KEY`: the first generated value. It must be at least 32 characters.
   - `VENDORA_TRUST_PROXY=1`: only when the app is behind a reverse proxy (Caddy on the Linux server; Render also sits behind a proxy, so set it there too). It makes sign-in throttling and the audit log use the visitor's real address.

   Leave `VENDORA_DEMO` unset. `VENDORA_DEMO_LOGINS` is no longer used and can be removed.

4. Back up the current database file before deploying.

5. Deploy. Then read the start-up log. The lines that matter are these:

   - "Demo account ... is deactivated": expected if the old demo accounts were still in the database.
   - "Administrator account set from VENDORA_ADMIN_EMAIL": expected if the administrator was restored because no active administrator existed.
   - "Singapore identity fields moved to AES-GCM (N profile(s))": expected on the first start with the field key set, when earlier NRIC values exist.
   - Any line beginning "WARNING": act on it before relying on the instance. The usual cause is a missing administrator setting or a missing field key.

6. Sign in with the administrator email and password. Open one Singapore employee profile and reveal the NRIC to confirm the field key works.

## Things to know

Keep `VENDORA_FIELD_KEY` in your password manager. If it is lost, the NRIC and work-pass numbers can no longer be read. If it is changed, the stored values cannot be read with the new key, and this release has no tool to re-key them.

The administrator password is the only way back in if the demo accounts are off and no other administrator exists. If that happens, set the two administrator variables and restart: the administrator is restored from them.

Rolling back is possible only by restoring the backup taken before the update. The field values are re-encrypted and the old key is removed on the first start, so an earlier build cannot read them.

### Demo records

Existing databases keep the demo records created by earlier versions: the sample vendors, requirements, candidates, interviews, employees (including the consultant record), invoices and offers. Their accounts are disabled, but the records are still visible to the people who can see those pages. If you have no real data yet, the simplest route is a new database file: set `VENDORA_DB` to a new path and the instance will start empty. If you have real data, delete the demo records in the app. This release does not include an automatic purge.

### Content Security Policy

Responses carry a Content-Security-Policy. It allows inline scripts and styles because the single-page app uses them. Removing that allowance means moving those scripts and styles into separate files; it is planned work, not part of this release.

### Local use

`start.py` turns the demo accounts on for your computer and uses a development field key that is only for local data. Do not point `start.py` at hosted data or run it on the hosted server. The hosted server runs `server/index.py` with the variables above.
