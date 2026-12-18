"""The public HTTPS link (a Cloudflare tunnel to this Mac) versus this machine and the home network.

On the public link the shared demo password is refused: each account signs in with its own password, kept as a
scrypt hash in `<secrets>/public_logins.json` (written by `scripts/set_public_passwords.py`). No file, no
public sign-in. Requests from this machine or the home network keep working as before.
"""

import ipaddress
import json
from collections.abc import Mapping

from parcelproof.core.config import settings

# Cloudflare adds these to every request through the tunnel; a visitor can't remove them.
_CLOUDFLARE_HEADERS = ("cf-connecting-ip", "cf-ray", "cf-visitor", "cdn-loop")


def _hostname(host: str) -> str:
    host = host.strip().lower()
    if host.startswith("["):  # [::1]:3000
        return host[1 : host.find("]")] if "]" in host else ""
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def _is_local(host: str) -> bool:
    name = _hostname(host)
    if name == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private


def via_public_link(headers: Mapping[str, str]) -> bool:
    """True unless the request plainly came from this machine or the home network. Fails closed.

    The Next.js proxy sets x-forwarded-host to the address the browser used (replacing any value a visitor
    sent); a request straight to the API has only its Host header.
    """
    lower = {k.lower(): v for k, v in headers.items()}
    if any(h in lower for h in _CLOUDFLARE_HEADERS):
        return True
    return not _is_local(lower.get("x-forwarded-host") or lower.get("host") or "")


def own_password_hash(email: str) -> str | None:
    """The account's own password hash for the public link, or None if it has none."""
    path = settings().secrets_dir / "public_logins.json"
    try:
        stored = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    value = stored.get(email.lower()) if isinstance(stored, dict) else None
    return value if isinstance(value, str) else None
