# ADR-008: Phone capture over LAN with a Chrome flag

**Status:** Accepted, 15 Dec 2026 (recorded in the repo 17 Dec 2026)

- **Context:** A phone's browser allows the camera only on HTTPS or localhost.
- **Decision:** Next.js listens on `0.0.0.0:3000`. On the Android phone, `chrome://flags/#unsafely-treat-insecure-origin-as-secure` lists `http://<mac-lan-ip>:3000`. Next.js rewrites `/api/*` to FastAPI on `localhost:8000`, so the phone talks to one origin only. `scripts/lan_url.sh` prints the URL and a QR code in the terminal.
- **Fallback:** USB `adb reverse tcp:3000 tcp:3000`, so the phone opens `http://localhost:3000`. If campus Wi-Fi blocks device-to-device traffic, put the Mac on the phone's hotspot.
- **Consequences:** No certificates. Anyone on the same network can reach the login page, so every route needs auth and Cedar.
