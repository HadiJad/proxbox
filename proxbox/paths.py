"""Absolute filesystem locations used across the project.

Everything is anchored to PROJECT_ROOT = the folder the project was
extracted to, so the project is fully relocatable.
"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# user-facing
SETTINGS_FILE = PROJECT_ROOT / "settings.yaml"
TEMPLATES_DIR = PROJECT_ROOT / "templates"
PROXYCHAINS_TMPL = TEMPLATES_DIR / "proxychains.conf.tmpl"
SERVICE_TMPL = TEMPLATES_DIR / "proxbox.service.tmpl"

# binaries
BIN_DIR = PROJECT_ROOT / "bin"
MIHOMO_BIN = BIN_DIR / "mihomo"
MIHOMO_SHA256 = BIN_DIR / "mihomo.sha256"

# generated at runtime (mihomo home dir is RUNTIME_DIR)
RUNTIME_DIR = PROJECT_ROOT / "runtime"
CONFIG_FILE = RUNTIME_DIR / "config.yaml"
PROXYCHAINS_DIR = RUNTIME_DIR / "proxychains"
PROVIDERS_DIR = RUNTIME_DIR / "providers"
MIHOMO_PID = RUNTIME_DIR / "mihomo.pid"
LOGS_DIR = PROJECT_ROOT / "logs"
MIHOMO_LOG = LOGS_DIR / "mihomo.log"

# generated convenience wrappers (px1, sx1, ...) and shell functions
ALIASES_DIR = BIN_DIR / "aliases"
TASKS_FILE = RUNTIME_DIR / "tasks.tsv"
ALIASES_SH = RUNTIME_DIR / "aliases.sh"

# systemd (only used when install.sh was run with root privileges)
SERVICE_NAME = "proxbox"
SERVICE_FILE = Path("/etc/systemd/system/proxbox.service")


def ensure_dirs() -> None:
    """Create runtime/ and logs/ if missing (idempotent)."""
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    PROXYCHAINS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
