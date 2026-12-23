#!/bin/bash
export TZ="${TZ:-Asia/Kolkata}"
export HOME=/root
mkdir -p /var/lib/hermes

python3 /app/oomguard.py >>/var/log/oomguard.out 2>&1 &
python3 /app/app.py &

while true; do
  pgrep -f /app/oomguard.py >/dev/null || { python3 /app/oomguard.py >>/var/log/oomguard.out 2>&1 & }
  pgrep -f /app/app.py >/dev/null || { python3 /app/app.py & }
  sleep 20
done
