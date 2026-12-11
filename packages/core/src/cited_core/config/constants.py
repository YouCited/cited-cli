from __future__ import annotations

from pathlib import Path

ENVIRONMENTS: dict[str, str] = {
    "prod": "https://api.youcited.com",
    "local": "http://localhost:8000",
}

FRONTEND_URLS: dict[str, str] = {
    "prod": "https://app.youcited.com",
    "local": "http://localhost:3000",
}

MCP_URLS: dict[str, str] = {
    "prod": "https://mcp.youcited.com",
    "local": "http://localhost:8080",
}

DEFAULT_ENV = "prod"
CONFIG_DIR = Path.home() / ".cited"
CONFIG_FILE = CONFIG_DIR / "config.toml"
CREDENTIALS_FILE = CONFIG_DIR / "credentials.json"
KEYRING_SERVICE = "cited-cli"
