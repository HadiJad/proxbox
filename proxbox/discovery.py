"""Discover free low-latency Shadowsocks and V2Ray servers.

Configured public sources (free subscription URLs or individual share links)
are downloaded and parsed with the same parsers used by the subscription
fetcher, every candidate is TCP-probed, and the fastest reachable endpoints at
or below ``discovery.max_ms`` are returned.  ``apply_discovery`` writes the
accepted full mihomo proxy dicts into the managed ``discovered:`` block of
``settings.yaml`` (as ``shadowsocks`` / ``v2ray`` lists) while preserving every
other line and comment in the file.  ``load_settings`` merges those lists into
``static_proxies`` after stripping discovery metadata.
"""
from __future__ import annotations

import concurrent.futures
import re
import socket
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import yaml

from .fetcher import body_to_proxies
from .paths import RUNTIME_DIR, SETTINGS_FILE
from .protocols import parse_uri, protocol_matches

DISCOVERY_DIR = RUNTIME_DIR / "discovered"

SECTIONS = ("shadowsocks", "v2ray")
SECTION_SOURCES_KEY = {
    "shadowsocks": "shadowsocks_sources",
    "v2ray": "v2ray_sources",
}
SECTION_PROTOCOLS = {
    "shadowsocks": ("ss",),
    "v2ray": ("v2ray",),
}
SHARE_SCHEMES = (
    "ss://",
    "ssr://",
    "vless://",
    "vmess://",
    "trojan://",
    "hysteria2://",
    "hy2://",
    "tuic://",
    "anytls://",
)
MAX_MS_CAP = 650


# ----------------------------------------------------------------- helpers

def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clamp_max_ms(value) -> int:
    try:
        ms = int(value)
    except (TypeError, ValueError):
        ms = MAX_MS_CAP
    if ms < 1:
        ms = 1
    return min(ms, MAX_MS_CAP)


def _port(host: str, port: int, timeout: float = 2.0) -> float | None:
    """Measure TCP connect latency in ms; return None when unreachable."""
    started = time.monotonic()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return round((time.monotonic() - started) * 1000.0, 1)
    except OSError:
        return None


def _probe_many(candidates: list[dict], timeout: float, workers: int) -> list[dict]:
    if not candidates:
        return []
    workers = max(1, min(int(workers or 1), 64, len(candidates)))

    def probe(item: dict) -> dict:
        out = dict(item)
        out["ms"] = _port(str(item.get("server") or ""), int(item.get("port") or 0), timeout)
        out["reachable"] = out["ms"] is not None
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(probe, candidates))


def _fetch_text(url: str, timeout: float) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _source_text(item) -> str:
    if isinstance(item, dict):
        return str(
            item.get("url")
            or item.get("source")
            or item.get("link")
            or item.get("share_link")
            or ""
        ).strip()
    return str(item or "").strip()


def _parse_body(body: str, section: str) -> list[dict]:
    protocols = SECTION_PROTOCOLS[section]
    proxies = body_to_proxies(body, protocols=list(protocols))
    if section == "shadowsocks":
        return [p for p in proxies if protocol_matches(p, ("ss",))]
    return [p for p in proxies if protocol_matches(p, ("v2ray",))]


def _parse_share_link(link: str, section: str) -> list[dict]:
    proxy = parse_uri(link)
    if not proxy:
        return []
    wanted = SECTION_PROTOCOLS[section]
    if not protocol_matches(proxy, wanted):
        return []
    return [proxy]


def _identity(proxy: dict) -> tuple:
    return (
        str(proxy.get("type") or ""),
        str(proxy.get("server") or ""),
        str(proxy.get("port") or ""),
        str(proxy.get("uuid") or proxy.get("password") or proxy.get("username") or ""),
    )


def _unique_name(name: str, used: set[str], fallback: str) -> str:
    base = str(name or fallback).strip() or fallback
    candidate = base
    i = 2
    while candidate in used:
        candidate = f"{base} #{i}"
        i += 1
    used.add(candidate)
    return candidate


# ------------------------------------------------------------- candidates

def _section_candidates(
    settings: dict, section: str, timeout: float
) -> tuple[list[dict], list[str], list[str], int]:
    """Fetch/parse one discovery section.

    Returns ``(candidates, source_urls, errors, fetched_sources)``.
    ``candidates`` are mihomo proxy dicts with a ``source`` metadata key.
    """
    disc = settings.get("discovery") or {}
    key = SECTION_SOURCES_KEY[section]
    raw_sources = disc.get(key) or []
    if isinstance(raw_sources, (str, dict)):
        raw_sources = [raw_sources]
    sources = [s for s in (_source_text(item) for item in raw_sources) if s]
    fetch_timeout = max(8.0, float(timeout) * 4)
    candidates: list[dict] = []
    errors: list[str] = []
    seen: set[tuple] = set()
    fetched_sources = 0

    for source in sources:
        try:
            low = source.lower()
            if low.startswith(SHARE_SCHEMES):
                parsed = _parse_share_link(source, section)
                if not parsed:
                    errors.append(f"{source[:60]}: not a usable {section} share link")
                    continue
                fetched_sources += 1
            elif low.startswith(("http://", "https://")):
                body = _fetch_text(source, fetch_timeout)
                parsed = _parse_body(body, section)
                fetched_sources += 1
            else:
                # Treat a bare line as a possible share link / inline list.
                parsed = _parse_body(source, section)
                if parsed:
                    fetched_sources += 1
                else:
                    errors.append(f"{source[:60]}: unsupported source entry")
                    continue
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{source}: {exc}")
            continue

        for proxy in parsed:
            if not isinstance(proxy, dict):
                continue
            key_id = _identity(proxy)
            if key_id[1] == "" or key_id in seen:
                continue
            seen.add(key_id)
            item = dict(proxy)
            item["source"] = source
            candidates.append(item)
    return candidates, sources, errors, fetched_sources


def discover_section(
    settings: dict,
    section: str,
    *,
    max_ms: int,
    limit: int,
    timeout: float,
    workers: int,
) -> dict:
    candidates, sources, errors, fetched_sources = _section_candidates(
        settings, section, timeout
    )
    probed = _probe_many(candidates, timeout, workers)
    reachable = sorted(
        (
            item
            for item in probed
            if item.get("reachable") and item.get("ms") is not None and item["ms"] <= max_ms
        ),
        key=lambda item: (item["ms"], str(item.get("name") or "")),
    )

    used_names: set[str] = set()
    accepted: list[dict] = []
    for item in reachable[: max(0, int(limit))]:
        proxy = {
            k: v
            for k, v in item.items()
            if k not in {"ms", "reachable", "source", "latency_ms"}
        }
        fallback = f"{section}-{item.get('server')}:{item.get('port')}"
        proxy["name"] = _unique_name(str(proxy.get("name") or ""), used_names, fallback)
        proxy["latency_ms"] = item["ms"]
        proxy["source"] = str(item.get("source") or "")
        proxy["free"] = True
        accepted.append(proxy)

    return {
        "kind": section,
        "configured_sources": len(sources),
        "sources": sources,
        "fetched_sources": fetched_sources,
        "fetched": fetched_sources > 0,
        "candidates": len(candidates),
        "probed": len(probed),
        "reachable": sum(
            1 for item in probed if item.get("reachable") and item.get("ms") is not None
        ),
        "accepted": accepted,
        "best_ms": accepted[0]["latency_ms"] if accepted else None,
        "errors": errors,
    }


# ------------------------------------------------------------------ runner

def status(settings: dict) -> dict:
    """Cheap configuration status for CLI/dashboard (no network calls)."""
    disc = settings.get("discovery") or {}
    managed = settings.get("discovered") if isinstance(settings.get("discovered"), dict) else {}
    out = {
        "ok": True,
        "enabled": bool(disc.get("enabled", True)),
        "max_ms": _clamp_max_ms(disc.get("max_ms", MAX_MS_CAP)),
        "limit": int(disc.get("limit", 8)),
        "timeout": float(disc.get("timeout", 2.0)),
        "workers": int(disc.get("workers", 16)),
    }
    for section in SECTIONS:
        key = SECTION_SOURCES_KEY[section]
        raw = disc.get(key) or []
        if isinstance(raw, (str, dict)):
            raw = [raw]
        sources = [s for s in (_source_text(i) for i in raw) if s]
        applied = managed.get(section)
        if isinstance(applied, dict):
            applied = applied.get("proxies") or applied.get("servers") or applied.get("nodes") or []
        if not isinstance(applied, list):
            applied = []
        out[section] = {
            "configured_sources": len(sources),
            "sources": sources,
            "applied": len(applied),
        }
    return out


def run_discovery(
    settings: dict,
    *,
    max_ms: int | None = None,
    limit: int | None = None,
    timeout: float | None = None,
    workers: int | None = None,
    kinds: tuple[str, ...] | list[str] | None = None,
) -> dict:
    """Fetch, parse and TCP-probe free Shadowsocks / V2Ray sources."""
    disc = settings.get("discovery") or {}
    max_ms = _clamp_max_ms(max_ms if max_ms is not None else disc.get("max_ms", MAX_MS_CAP))
    try:
        limit = int(limit if limit is not None else disc.get("limit", 8))
    except (TypeError, ValueError):
        limit = 8
    if limit < 1:
        limit = 1
    timeout = float(timeout if timeout is not None else disc.get("timeout", 2.0))
    if timeout <= 0:
        timeout = 2.0
    try:
        workers = int(workers if workers is not None else disc.get("workers", 16))
    except (TypeError, ValueError):
        workers = 16
    if workers < 1:
        workers = 1

    if kinds is None:
        selected = list(SECTIONS)
    else:
        selected_set: set[str] = set()
        for kind in kinds:
            token = str(kind or "").strip().lower()
            if token == "all":
                selected_set.update(SECTIONS)
            elif token in ("ss", "shadowsocks"):
                selected_set.add("shadowsocks")
            elif token in ("v2ray", "vless", "vmess"):
                selected_set.add("v2ray")
        selected = [s for s in SECTIONS if s in selected_set]

    result: dict = {
        "ok": True,
        "generated": _now(),
        "max_ms": max_ms,
        "limit": limit,
        "timeout": timeout,
        "workers": workers,
    }
    for section in selected:
        result[section] = discover_section(
            settings,
            section,
            max_ms=max_ms,
            limit=limit,
            timeout=timeout,
            workers=workers,
        )
    result["accepted"] = {
        section: len((result.get(section) or {}).get("accepted") or [])
        for section in selected
    }
    return result


# ------------------------------------------------------------ persistence

def _settings_path(path=None) -> Path:
    return Path(path) if path else SETTINGS_FILE


def _extract_entries(raw) -> list[dict]:
    if isinstance(raw, dict):
        raw = raw.get("proxies") or raw.get("servers") or raw.get("nodes") or []
    if not isinstance(raw, list):
        return []
    return [dict(item) for item in raw if isinstance(item, dict)]


def _merge_entries(new: list[dict], old: list[dict], cap: int = 100) -> list[dict]:
    merged: list[dict] = []
    seen: set[tuple] = set()
    for item in list(new) + list(old):
        if not isinstance(item, dict):
            continue
        key = _identity(item)
        if key in seen or not key[1] or not key[2]:
            continue
        seen.add(key)
        merged.append(item)
        if len(merged) >= cap:
            break
    return merged


def apply_discovery(result: dict, settings_path=None) -> dict:
    """Write discovered proxies into the managed ``discovered:`` block.

    Comments everywhere else in settings.yaml are preserved by replacing only
    the top-level ``discovered:`` section.  If a section was not fetched
    successfully, its previously applied entries are kept instead of being
    wiped.
    """
    target = _settings_path(settings_path)
    if not target.exists():
        raise FileNotFoundError(f"settings file not found: {target}")
    original = target.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(original) or {}
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"cannot parse settings.yaml: {exc}") from exc
    existing = raw.get("discovered") if isinstance(raw, dict) else None
    if not isinstance(existing, dict):
        existing = {}

    new_disc: dict = {"generated_at": result.get("generated") or _now()}
    for section in SECTIONS:
        if section not in result:
            # A partial run (e.g. only `--kind v2ray`) must not wipe the
            # previously applied entries for the other section.
            old_entries = _extract_entries(existing.get(section))
            if existing.get(section) is not None:
                new_disc[section] = old_entries
            continue
        sec_result = result.get(section) or {}
        old_entries = _extract_entries(existing.get(section))
        incoming = _extract_entries(sec_result.get("accepted"))
        if not sec_result.get("fetched"):
            entries = old_entries
        else:
            entries = _merge_entries(incoming, old_entries)
        if entries or existing.get(section) is not None:
            new_disc[section] = entries

    dump = yaml.safe_dump(
        {"discovered": new_disc},
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    lines = original.splitlines(keepends=True)
    header_idx = None
    for i, line in enumerate(lines):
        if re.match(r"^discovered\s*:\s*(#.*)?$", line.rstrip("\r\n")):
            header_idx = i
            break
    if header_idx is None:
        addition = "\n# Managed free endpoints discovered by ./proxbox-cli discover --apply\n" + dump
        if original and not original.endswith("\n"):
            addition = "\n" + addition
        updated = original + addition
    else:
        end_idx = len(lines)
        for j in range(header_idx + 1, len(lines)):
            raw_line = lines[j].rstrip("\r\n")
            if not raw_line.strip() or raw_line.lstrip().startswith("#"):
                continue
            if not raw_line[0].isspace():
                end_idx = j
                break
        updated = "".join(lines[:header_idx]) + dump + "".join(lines[end_idx:])

    try:
        parsed = yaml.safe_load(updated) or {}
        if not isinstance(parsed, dict) or not isinstance(parsed.get("discovered"), dict):
            raise ValueError("edited settings.yaml has no valid discovered mapping")
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"refusing to write invalid settings.yaml: {exc}") from exc
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(updated, encoding="utf-8")
    tmp.replace(target)
    return {"updated": True, "path": str(target), "discovered": new_disc}
