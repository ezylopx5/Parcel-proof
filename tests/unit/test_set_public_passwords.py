"""scripts/set_public_passwords.py: own passwords for the public link, kept only in the secrets dir."""

import importlib.util
import json
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EMAILS = ["asha@demo.parcelproof", "ravi@demo.parcelproof", "meera@demo.parcelproof"]


def _script():
    spec = importlib.util.spec_from_file_location("set_public_passwords", ROOT / "scripts" / "set_public_passwords.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_writes_hashes_and_a_private_note_of_the_passwords(tmp_path, capsys):
    from parcelproof.core.crypto import verify_password

    assert _script().main(EMAILS, secrets_dir=tmp_path) == 0
    hashes = json.loads((tmp_path / "public_logins.json").read_text())
    note = (tmp_path / "public_passwords.txt").read_text()
    assert sorted(hashes) == sorted(EMAILS)
    assert _mode(tmp_path / "public_logins.json") == 0o600
    assert _mode(tmp_path / "public_passwords.txt") == 0o600
    for email in EMAILS:
        line = next(ln for ln in note.splitlines() if ln.startswith(email))
        password = line.split()[-1]
        assert verify_password(password, hashes[email])
        assert password != "parcelproof-demo"
        assert len(password.replace("-", "")) >= 12
    out = capsys.readouterr().out
    assert "public_passwords.txt" in out
    for line in note.splitlines():  # the passwords themselves are never printed
        if line.startswith(tuple(EMAILS)):
            assert line.split()[-1] not in out


def test_each_run_makes_new_passwords(tmp_path):
    script = _script()
    script.main(EMAILS[:1], secrets_dir=tmp_path)
    first = (tmp_path / "public_passwords.txt").read_text()
    script.main(EMAILS[:1], secrets_dir=tmp_path)
    assert (tmp_path / "public_passwords.txt").read_text() != first


def test_emails_are_lowercased(tmp_path):
    _script().main(["Asha@Demo.ParcelProof"], secrets_dir=tmp_path)
    assert list(json.loads((tmp_path / "public_logins.json").read_text())) == ["asha@demo.parcelproof"]
