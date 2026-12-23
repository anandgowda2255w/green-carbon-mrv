"""Compose entry point. Refuses to start a real installation with demo settings."""

import os

import uvicorn

from .auth import demo_enabled, secret
from .seed import seed

DEMO_DATABASE_PASSWORD = "mrv-local-only"


def check_settings():
    """Demo mode is for one computer. Anything else needs its own secrets."""
    if demo_enabled():
        return
    if not os.getenv("AUTH_SECRET"):
        raise SystemExit("Set AUTH_SECRET (see .env.example), or DEMO_AUTH=1 for a local demo.")
    secret()  # checks the length
    if DEMO_DATABASE_PASSWORD in os.getenv("DATABASE_URL", ""):
        raise SystemExit("Set POSTGRES_PASSWORD: the default one is public.")


def main():
    check_settings()
    if demo_enabled():
        seed()  # fictional fields never go into a real installation's database
    uvicorn.run(
        "greencarbon.api.main:app",
        host="0.0.0.0",
        port=8000,
        # The visitor's address for login limits. Only the bundled nginx can reach this port.
        proxy_headers=True,
        forwarded_allow_ips=os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1"),
    )


if __name__ == "__main__":
    main()
