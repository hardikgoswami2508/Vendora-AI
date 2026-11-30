#!/usr/bin/env python3
"""
Vendora AI backup and restore (Python standard library only).

Creates one archive containing a consistent copy of the SQLite database and every uploaded
CV file, optionally encrypted with a passphrase. Old backups are removed automatically.
Run it while the app is running; the database is copied with SQLite's online backup API.

Backup (default):
    python3 scripts/backup.py

Restore (stop the app first, or restore to a new location):
    python3 scripts/backup.py restore BACKUP_FILE [--db PATH] [--uploads PATH] [--force]

Settings, all optional, as environment variables:
    VENDORA_DB           database file to back up            (default: server/vendora.db)
    VENDORA_UPLOADS      folder of uploaded CV files          (default: server/uploads)
    VENDORA_BACKUP_DIR   where backups are written            (default: backups/ in the project)
    BACKUP_KEEP_DAYS     delete backups older than N days     (default: 14)
    BACKUP_PASSPHRASE    encrypt backups with AES-256 when set (openssl must be installed)
    BACKUP_COPY_DIR      also copy each backup to this folder (for example a mounted drive)

Example daily job on a Linux server (crontab -e), runs at 02:00:
    0 2 * * * cd /opt/vendora && BACKUP_PASSPHRASE='...' python3 scripts/backup.py >> /var/log/vendora-backup.log 2>&1

Backups contain candidate personal data. Keep them off the public web and out of GitHub.
"""
import argparse
import datetime as dt
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_DIR = os.path.join(ROOT, "server")
DB_PATH = os.environ.get("VENDORA_DB", os.path.join(SERVER_DIR, "vendora.db"))
UPLOAD_DIR = os.environ.get("VENDORA_UPLOADS", os.path.join(SERVER_DIR, "uploads"))
BACKUP_DIR = os.environ.get("VENDORA_BACKUP_DIR", os.path.join(ROOT, "backups"))
KEEP_DAYS = int(os.environ.get("BACKUP_KEEP_DAYS", "14"))
PASSPHRASE = os.environ.get("BACKUP_PASSPHRASE", "")
COPY_DIR = os.environ.get("BACKUP_COPY_DIR", "")
PREFIX = "vendora-backup-"


def fail(message):
    sys.exit(f"ERROR: {message}")


def count_candidates(db_file):
    conn = sqlite3.connect(db_file)
    try:
        return conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def copy_database(src_path, dst_path):
    """Consistent copy of a live SQLite database, verified before use."""
    if not os.path.isfile(src_path):
        fail(f"database not found: {src_path}")
    src = sqlite3.connect(src_path, timeout=30)
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    conn = sqlite3.connect(dst_path)
    try:
        verdict = conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        conn.close()
    if verdict != "ok":
        fail(f"the copied database failed the integrity check: {verdict}")


def count_files(folder):
    total = 0
    for _root, _dirs, files in os.walk(folder):
        total += len(files)
    return total


def openssl(args):
    try:
        subprocess.run(["openssl", *args], check=True, capture_output=True)
    except FileNotFoundError:
        fail("openssl is not installed, so the backup cannot be encrypted")
    except subprocess.CalledProcessError:
        fail("openssl could not process the backup (check BACKUP_PASSPHRASE)")


def encrypt(path):
    out = path + ".enc"
    openssl(["enc", "-aes-256-cbc", "-pbkdf2", "-salt", "-in", path, "-out", out, "-pass", "env:BACKUP_PASSPHRASE"])
    os.remove(path)
    return out


def decrypt(path, out):
    openssl(["enc", "-d", "-aes-256-cbc", "-pbkdf2", "-in", path, "-out", out, "-pass", "env:BACKUP_PASSPHRASE"])


def prune(folder):
    cutoff = time.time() - KEEP_DAYS * 86400
    removed = []
    if not os.path.isdir(folder):
        return removed
    for name in os.listdir(folder):
        if name.startswith(PREFIX) and (name.endswith(".tar.gz") or name.endswith(".tar.gz.enc")):
            path = os.path.join(folder, name)
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
                removed.append(name)
    return removed


def backup():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    work = tempfile.mkdtemp(prefix="vendora-backup-")
    try:
        db_copy = os.path.join(work, "vendora.db")
        copy_database(DB_PATH, db_copy)
        manifest = {
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "candidates": count_candidates(db_copy),
            "cv_files": count_files(UPLOAD_DIR) if os.path.isdir(UPLOAD_DIR) else 0,
            "encrypted": bool(PASSPHRASE),
        }
        archive = os.path.join(BACKUP_DIR, f"{PREFIX}{stamp}.tar.gz")
        number = 2
        while os.path.exists(archive) or os.path.exists(archive + ".enc"):  # never overwrite an earlier backup
            archive = os.path.join(BACKUP_DIR, f"{PREFIX}{stamp}-{number}.tar.gz")
            number += 1
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(db_copy, arcname="vendora.db")
            if os.path.isdir(UPLOAD_DIR):
                tar.add(UPLOAD_DIR, arcname="uploads")
            data = json.dumps(manifest, indent=2).encode()
            info = tarfile.TarInfo("manifest.json")
            info.size = len(data)
            info.mtime = time.time()
            tar.addfile(info, io.BytesIO(data))
        final = encrypt(archive) if PASSPHRASE else archive
        os.chmod(final, 0o600)
        copied = None
        if COPY_DIR:
            os.makedirs(COPY_DIR, exist_ok=True)
            copied = os.path.join(COPY_DIR, os.path.basename(final))
            shutil.copy2(final, copied)
            os.chmod(copied, 0o600)
            prune(COPY_DIR)
        removed = prune(BACKUP_DIR)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f"Backup written: {final}")
    print(f"  candidates: {manifest['candidates']}   CV files: {manifest['cv_files']}   encrypted: {manifest['encrypted']}")
    if copied:
        print(f"  copied to: {copied}")
    if removed:
        print(f"  removed {len(removed)} backup(s) older than {KEEP_DAYS} days")


def restore(archive_path, db_path, uploads_path, force):
    if not os.path.isfile(archive_path):
        fail(f"backup file not found: {archive_path}")
    has_data = os.path.exists(db_path) or (os.path.isdir(uploads_path) and os.listdir(uploads_path))
    if has_data and not force:
        fail("the target already has data. Stop the app and move the old files aside, or pass --force")
    work = tempfile.mkdtemp(prefix="vendora-restore-")
    try:
        source = archive_path
        if archive_path.endswith(".enc"):
            if not PASSPHRASE:
                fail("this backup is encrypted: set BACKUP_PASSPHRASE and try again")
            source = os.path.join(work, "backup.tar.gz")
            decrypt(archive_path, source)
        extract_kwargs = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
        with tarfile.open(source, "r:gz") as tar:
            tar.extractall(work, **extract_kwargs)
        restored_db = os.path.join(work, "vendora.db")
        if not os.path.isfile(restored_db):
            fail("the backup does not contain a database")
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        shutil.copy2(restored_db, db_path)
        restored_uploads = os.path.join(work, "uploads")
        if os.path.isdir(restored_uploads):
            shutil.copytree(restored_uploads, uploads_path, dirs_exist_ok=True)
        else:
            os.makedirs(uploads_path, exist_ok=True)
        manifest_path = os.path.join(work, "manifest.json")
        manifest = json.load(open(manifest_path)) if os.path.isfile(manifest_path) else {}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f"Restored database to {db_path}")
    print(f"Restored CV files to {uploads_path}")
    print(f"  backup created {manifest.get('created', 'unknown')}, candidates: {count_candidates(db_path)}")


def main(argv):
    if argv and argv[0] == "restore":
        parser = argparse.ArgumentParser(prog="backup.py restore")
        parser.add_argument("archive", help="backup file (.tar.gz or .tar.gz.enc)")
        parser.add_argument("--db", default=DB_PATH, help="where to restore the database")
        parser.add_argument("--uploads", default=UPLOAD_DIR, help="where to restore the CV files")
        parser.add_argument("--force", action="store_true", help="allow restoring over existing data")
        args = parser.parse_args(argv[1:])
        restore(args.archive, args.db, args.uploads, args.force)
    else:
        backup()


if __name__ == "__main__":
    main(sys.argv[1:])
