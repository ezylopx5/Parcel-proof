"""Give accounts their own passwords for the public HTTPS link (the shared demo password is refused there).

Writes scrypt hashes to <secrets>/public_logins.json, and the passwords themselves to
<secrets>/public_passwords.txt (both mode 600, never in git). Running it again makes new passwords.
The passwords are not printed: open the note on this Mac.

Usage: backend/.venv/bin/python scripts/set_public_passwords.py [email ...]
       (default: the three demo accounts)
"""

import json
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from parcelproof.core.config import settings
from parcelproof.core.crypto import hash_password

DEMO_ACCOUNTS = ["asha@demo.parcelproof", "ravi@demo.parcelproof", "meera@demo.parcelproof"]
# No 0/o, 1/l/i: easy to type on a phone. 12 characters, about 59 bits.
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def new_password() -> str:
    chars = "".join(secrets.choice(_ALPHABET) for _ in range(12))
    return "-".join(chars[i : i + 4] for i in range(0, 12, 4))


def _write_private(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)


def main(emails: list[str] | None = None, secrets_dir: Path | None = None) -> int:
    emails = [e.lower() for e in (emails or DEMO_ACCOUNTS)]
    folder = secrets_dir or settings().secrets_dir
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    passwords = {email: new_password() for email in emails}
    _write_private(folder / "public_logins.json", json.dumps({e: hash_password(p) for e, p in passwords.items()}, indent=2))
    note = ["ParcelProof: passwords for the public HTTPS link (the demo password works only at home).", ""]
    note += [f"{email}  {password}" for email, password in passwords.items()]
    _write_private(folder / "public_passwords.txt", "\n".join(note) + "\n")
    print(f"New public-link passwords for {len(passwords)} account(s).")
    print(f"Read them on this Mac: cat {folder / 'public_passwords.txt'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or None))
