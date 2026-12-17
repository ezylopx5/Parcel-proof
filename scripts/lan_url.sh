#!/usr/bin/env bash
# Print the address to open on the Android phone, and the one-time Chrome setup for camera access.
set -euo pipefail
ip=""
for ifc in en0 en1 en2 bridge100; do
  ip=$(ipconfig getifaddr "$ifc" 2>/dev/null || true)
  [ -n "$ip" ] && break
done
if [ -z "$ip" ]; then
  echo "No LAN address found. Join the same Wi-Fi as the phone (or the phone's hotspot)." >&2
  exit 1
fi
url="http://$ip:3000"
cat <<TXT

  Open on the phone:  $url

  One-time Chrome setup on the phone (the camera needs a secure origin):
    1. Open chrome://flags/#unsafely-treat-insecure-origin-as-secure
    2. Enter $url  and set the flag to Enabled
    3. Tap Relaunch

  No Wi-Fi between phone and Mac? Use USB instead:
    adb reverse tcp:3000 tcp:3000   then open http://localhost:3000 on the phone

TXT
if command -v qrencode >/dev/null; then qrencode -t ansiutf8 "$url"; fi
