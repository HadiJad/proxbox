"""ProxBox — self-contained mihomo proxy manager with auto-updating
Shadowmere subscription and per-task proxychains4 configs.

All state lives inside the project folder (venv, runtime, logs); nothing
is written outside it except an optional systemd unit installed by
install.sh.
"""

__version__ = "1.0.2"
PROVIDER_NAME = "shadowmere"  # mihomo proxy-provider id, referenced by CLI
SERVICE_NAME = "proxbox"
