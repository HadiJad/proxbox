"""Self-update support (git pull + safe reinstall).

`proxbox-cli upgrade` is the Python-side implementation used by `update.sh`.
The rule is conservative: it only fast-forwards, it refuses to touch a dirty
working tree unless `--stash` is given, and it never overwrites `settings.yaml`
or `runtime/` (the installer only regenerates files derived from settings).

Public entry points:

* ``check``   – fetch and report how far behind the upstream branch we are.
* ``pull``    – fast-forward the checkout (optional stash/ref).
* ``reinstall`` – run ``install.sh --refresh`` against the new checkout.
"""
from __future__ import annotations

import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

from .paths import PROJECT_ROOT


class UpdateError(Exception):
    pass


def _run(
    args: list[str],
    cwd: Path = PROJECT_ROOT,
    timeout: int = 300,
    check: bool = True,
) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            args,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpdateError(f"command failed: {' '.join(args)} ({exc})") from exc
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        tail = f" — {detail[-1]}" if detail else ""
        raise UpdateError(f"command failed: {' '.join(args)}{tail}")
    return result


def _git(*args: str, timeout: int = 120, check: bool = True) -> subprocess.CompletedProcess:
    return _run(["git", "-C", str(PROJECT_ROOT), *args], timeout=timeout, check=check)


def is_git_checkout() -> bool:
    result = _git("rev-parse", "--is-inside-work-tree", check=False)
    return result.returncode == 0 and result.stdout.strip() == "true"


def current_version() -> str:
    """Read __version__ from disk (so it is correct right after a pull)."""
    try:
        text = (PROJECT_ROOT / "proxbox" / "__init__.py").read_text(encoding="utf-8")
    except OSError:
        return "?"
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    return match.group(1) if match else "?"


def _remote_url() -> str:
    result = _git("remote", "get-url", "origin", check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def _branch() -> str:
    return _git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "HEAD"


def _upstream(branch: str) -> str | None:
    result = _git(
        "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False
    )
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip()
    candidate = f"origin/{branch}"
    verify = _git("rev-parse", "--verify", candidate, check=False)
    return candidate if verify.returncode == 0 else None


def _count(range_spec: str) -> int:
    result = _git("rev-list", "--count", range_spec, check=False)
    try:
        return int(result.stdout.strip() or 0)
    except ValueError:
        return 0


def _dirty() -> bool:
    result = _git("status", "--porcelain", "--untracked-files=normal", check=False)
    return bool(result.stdout.strip())


def check(fetch: bool = True) -> dict:
    """Return a JSON-friendly update report (does not change the checkout)."""
    if not is_git_checkout():
        raise UpdateError(
            "this installation is not a git checkout, so automatic updates are "
            "unavailable. Download the new release and run ./install.sh there, "
            "then copy your settings.yaml over."
        )
    branch = _branch()
    upstream = _upstream(branch)
    if fetch:
        _git("fetch", "--all", "--prune", timeout=180)
    behind = _count(f"HEAD..{upstream}") if upstream else 0
    ahead = _count(f"{upstream}..HEAD") if upstream else 0
    return {
        "root": str(PROJECT_ROOT),
        "version": current_version(),
        "branch": branch,
        "upstream": upstream or "-",
        "remote": _remote_url() or "-",
        "commit": _git("rev-parse", "--short", "HEAD").stdout.strip(),
        "dirty": _dirty(),
        "behind": behind,
        "ahead": ahead,
        "update_available": behind > 0,
    }


def pull(ref: str | None = None, stash: bool = False) -> dict:
    """Fast-forward the checkout. Returns old/new commits and stash details."""
    if not is_git_checkout():
        raise UpdateError("not a git checkout — cannot run git pull")
    dirty = _dirty()
    if dirty and not stash:
        raise UpdateError(
            "the working tree has local changes. Commit them, or run "
            "`./proxbox-cli upgrade --stash` to stash them automatically."
        )

    before = _git("rev-parse", "HEAD").stdout.strip()
    stash_name = ""
    if dirty and stash:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        stash_name = f"proxbox-upgrade-{stamp}"
        _git("stash", "push", "-u", "-m", stash_name)

    try:
        _git("fetch", "--all", "--prune", timeout=180)
        if ref:
            _git("fetch", "origin", ref, timeout=180)
            target = "FETCH_HEAD"
        else:
            branch = _branch()
            upstream = _upstream(branch)
            if not upstream:
                raise UpdateError(
                    f"branch '{branch}' has no upstream; set one with: "
                    f"git branch --set-upstream-to=origin/{branch}"
                )
            target = upstream
        _git("merge", "--ff-only", target, timeout=180)
    except Exception:
        if stash_name:
            _git("stash", "pop", check=False)
        raise

    popped = False
    if stash_name:
        pop = _git("stash", "pop", check=False)
        popped = pop.returncode == 0
        if not popped:
            # keep the stash and tell the caller, do not hide user work
            pass

    after = _git("rev-parse", "HEAD").stdout.strip()
    return {
        "before": before,
        "after": after,
        "changed": before != after,
        "stash": stash_name,
        "stash_restored": popped,
    }


def reinstall(extra_args: list[str] | None = None) -> int:
    """Run install.sh --refresh in the updated checkout (interactive output)."""
    install = PROJECT_ROOT / "install.sh"
    if not install.exists():
        raise UpdateError(f"installer not found: {install}")
    env = dict(os.environ)
    env["PROXBOX_UPGRADE"] = "1"
    args = ["bash", str(install), "--refresh", *(extra_args or [])]
    try:
        return subprocess.run(args, cwd=str(PROJECT_ROOT), env=env, check=False).returncode
    except OSError as exc:
        raise UpdateError(f"could not run installer: {exc}") from exc
