"""Public HTTPS link: a request that comes through the Cloudflare tunnel (or from any host that isn't this
machine or the home network) signs in only with the owner's own passwords, never the shared demo one."""

import json

import pytest
from test_capture_api import PASSWORD, client  # noqa: F401  (module-scoped app fixture)

ASHA = "asha@demo.parcelproof"
OWN_PASSWORD = "k7mq-2xpf-9tna"
TUNNEL = {"cf-connecting-ip": "203.0.113.7", "x-forwarded-host": "abc-def.trycloudflare.com"}
HOME = {"x-forwarded-host": "192.168.1.11:3000"}


@pytest.fixture()
def own_passwords():
    from parcelproof.api.routers import auth
    from parcelproof.core.config import settings
    from parcelproof.core.crypto import hash_password

    path = settings().secrets_dir / "public_logins.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({ASHA: hash_password(OWN_PASSWORD)}))
    auth._failures.clear()
    yield path
    path.unlink(missing_ok=True)
    auth._failures.clear()


def _login(c, password, headers=None, email=ASHA):
    return c.post("/api/auth/login", json={"email": email, "password": password}, headers=headers or {})


# ---------------------------------------------------------------- which requests count as public


@pytest.mark.parametrize(
    "headers",
    [
        {"host": "127.0.0.1:8000"},
        {"host": "localhost:8000"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "localhost:3000"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "192.168.1.11:3000"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "10.0.0.5:3000"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "172.20.1.2"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "[::1]:3000"},
    ],
)
def test_this_machine_and_home_network_are_not_public(headers):
    from parcelproof.api.public_link import via_public_link

    assert via_public_link(headers) is False


@pytest.mark.parametrize(
    "headers",
    [
        {"host": "127.0.0.1:8000", "x-forwarded-host": "abc-def.trycloudflare.com"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "parcelproof.vercel.app"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "8.8.8.8:3000"},
        {"host": "testserver"},
        {"host": ""},
        {},
        # Cloudflare adds these to every tunnelled request and a visitor can't remove them,
        # so a home-network host next to them doesn't make the request local.
        {"host": "127.0.0.1:8000", "x-forwarded-host": "192.168.1.11:3000", "cf-connecting-ip": "203.0.113.7"},
        {"host": "127.0.0.1:8000", "x-forwarded-host": "localhost:3000", "cf-ray": "8f1c2d3e4f5a6b7c-BOM"},
    ],
)
def test_tunnel_and_unknown_hosts_are_public(headers):
    from parcelproof.api.public_link import via_public_link

    assert via_public_link(headers) is True


# ---------------------------------------------------------------- signing in


def test_demo_password_is_refused_through_the_tunnel(client, own_passwords):  # noqa: F811
    r = _login(client, PASSWORD, TUNNEL)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "bad_credentials"


def test_own_password_works_through_the_tunnel(client, own_passwords):  # noqa: F811
    r = _login(client, OWN_PASSWORD, TUNNEL)
    assert r.status_code == 200, r.text
    assert r.json()["user"]["email"] == ASHA


def test_account_without_an_own_password_cannot_sign_in_publicly(client, own_passwords):  # noqa: F811
    assert _login(client, PASSWORD, TUNNEL, email="ravi@demo.parcelproof").status_code == 401
    assert _login(client, OWN_PASSWORD, TUNNEL, email="ravi@demo.parcelproof").status_code == 401


def test_no_own_passwords_file_means_no_public_sign_in(client):  # noqa: F811
    from parcelproof.api.routers import auth
    from parcelproof.core.config import settings

    auth._failures.clear()
    assert not (settings().secrets_dir / "public_logins.json").exists()
    assert _login(client, PASSWORD, TUNNEL).status_code == 401
    assert _login(client, OWN_PASSWORD, TUNNEL).status_code == 401
    auth._failures.clear()


def test_home_network_keeps_the_demo_password(client, own_passwords):  # noqa: F811
    assert _login(client, PASSWORD, HOME).status_code == 200
    assert _login(client, PASSWORD).status_code == 200  # straight to the API on this machine


def test_own_password_is_only_for_the_public_link(client, own_passwords):  # noqa: F811
    assert _login(client, OWN_PASSWORD, HOME).status_code == 401
