#!/bin/sh
# Daily Vendora backup. Settings come from /etc/vendora.env.
set -eu
set -a
. /etc/vendora.env
set +a
cd /opt/vendora
python3 scripts/backup.py
