"""API keys: environment variable, then .env in the app folder, then the macOS Keychain.

Keys are stored in the Keychain under service "paintx". If a key is not there, the one AiMovie
Studio stored (service "aimovie") is used, so keys you already entered there work here too.
Keys are never written into project folders.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Optional

from paintx.config import root_dir

ENV_NAMES = {"gemini": ["GEMINI_API_KEY", "GOOGLE_API_KEY"], "tmdb": ["TMDB_API_KEY", "TMDB_READ_TOKEN"],
             "brave": ["BRAVE_API_KEY", "BRAVE_SEARCH_API_KEY"]}
SERVICE = "paintx"
FALLBACK_SERVICES = ["aimovie"]


def _dotenv() -> dict[str, str]:
    f = root_dir() / ".env"
    out: dict[str, str] = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _keychain_get(service: str, provider: str) -> Optional[str]:
    if not shutil.which("security"):
        return None
    r = subprocess.run(["security", "find-generic-password", "-s", service, "-a", provider, "-w"],
                       capture_output=True, text=True)
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def lookup(provider: str) -> tuple[Optional[str], Optional[str]]:
    """(key, where it came from)."""
    names = ENV_NAMES.get(provider, [f"{provider.upper()}_API_KEY"])
    for n in names:
        if os.environ.get(n):
            return os.environ[n], "environment"
    env = _dotenv()
    for n in names:
        if env.get(n):
            return env[n], ".env"
    for svc in [SERVICE, *FALLBACK_SERVICES]:
        v = _keychain_get(svc, provider)
        if v:
            return v, "keychain" if svc == SERVICE else f"keychain ({svc})"
    return None, None


def get_key(provider: str) -> Optional[str]:
    return lookup(provider)[0]


def set_key(provider: str, value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("empty key")
    if shutil.which("security"):
        subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", provider, "-w", value],
                       check=True, capture_output=True)
        return "keychain"
    f = root_dir() / ".env"
    name = ENV_NAMES.get(provider, [f"{provider.upper()}_API_KEY"])[0]
    lines = [ln for ln in (f.read_text().splitlines() if f.exists() else []) if not ln.startswith(f"{name}=")]
    f.write_text("\n".join([*lines, f"{name}={value}"]) + "\n")
    os.chmod(f, 0o600)
    return ".env"
