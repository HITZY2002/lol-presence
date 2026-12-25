"""Local League status and official launcher handoff on Windows."""

from __future__ import annotations

import asyncio
import logging
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

logger = logging.getLogger("lol_presence.client.ops")
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)


def _registry_install_dir() -> str | None:
    """Return the game installation registered by the Chinese client."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Tencent\LoL") as key:
            value, _ = winreg.QueryValueEx(key, "InstallPath")
            return str(value)
    except (OSError, ImportError):
        return None


def _game_root() -> Path | None:
    """Resolve only existing League installations."""
    if sys.platform != "win32":
        return None
    for folder in (
        _registry_install_dir(),
        r"D:\Program Files (x86)\英雄联盟(26)",
        r"C:\Program Files (x86)\英雄联盟",
        r"D:\WeGame\wegame_op\game",
        r"C:\WeGame\wegame_op\game",
        r"E:\WeGame\wegame_op\game",
    ):
        if (
            folder
            and Path(folder).is_absolute()
            and (Path(folder) / "LeagueClient" / "LeagueClient.exe").is_file()
        ):
            return Path(folder)
    return None


def _launcher_candidates() -> list[Path]:
    """Use the installed game-specific WeGame shortcut before the TCLS login shell."""
    root = _game_root()
    if not root:
        return []
    return [
        root / part
        for part in (
            "WeGameLauncher/launcher.exe",
            "Launcher/Client.exe",
            "TCLS/client.exe",
        )
        if (root / part).is_file()
    ]


def _process_status() -> dict:
    """Take a single process snapshot without arguments or private account data."""
    if sys.platform != "win32":
        return {"unknown": True}
    import psutil

    result = {
        "game": False,
        "league_client": False,
        "league_ux": False,
        "wegame": False,
        "launcher": False,
        "updater": False,
        "client_pids": [],
    }
    result["official_pids"] = {}
    launchers = {p.resolve() for p in _launcher_candidates()}
    root = _game_root()
    for proc in psutil.process_iter(["name", "pid"]):
        name = (proc.info.get("name") or "").casefold()
        if name == "league of legends.exe":
            result["game"] = True
        elif name == "leagueclient.exe":
            result["league_client"] = True
            result["client_pids"].append(proc.pid)
        elif name == "leagueclientux.exe":
            result["league_ux"] = True
        elif name in {"wegame.exe", "wglogin.exe"}:
            try:
                path = Path(proc.exe()).resolve()
                if (
                    path.parent.name.casefold() == "wegame"
                    and path.name.casefold() == name
                ):
                    result["wegame"] = True
                    result["official_pids"][proc.pid] = "wegame"
            except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                result["wegame"] = True
        elif name in {"launcher.exe", "client.exe", "tpatcher.exe", "lolpatcher.exe"}:
            try:
                exe = Path(proc.exe()).resolve()
                if exe in launchers:
                    result["launcher"] = True
                    result["official_pids"][proc.pid] = "game"
                elif root and exe.is_relative_to(root.resolve()):
                    result["updater"] = True
            except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                if name in {"tpatcher.exe", "lolpatcher.exe"}:
                    result["updater"] = True
    return result


def client_status() -> dict:
    """Collect process/version hints. Process existence never establishes login."""
    try:
        process = _process_status()
    except Exception as exc:
        logger.warning("[LOL] Process status unavailable: %s", type(exc).__name__)
        process = {"unknown": True}
    root = _game_root()
    version = ""
    if root:
        try:
            import win32api

            info = win32api.GetFileVersionInfo(
                str(root / "Game" / "League of Legends.exe"), "\\"
            )
            high, low = info["FileVersionMS"], info["FileVersionLS"]
            version = f"{high >> 16}.{high & 65535}.{low >> 16}.{low & 65535}"
        except Exception:
            pass
    launchers = _launcher_candidates()
    build = ""
    if root:
        try:
            version_info = root / "rail_files" / "rail_game_build_info.dat"
            doc = json.loads(version_info.read_text(encoding="utf-8-sig"))
            if isinstance(doc, dict) and re.fullmatch(
                r"LOL_[0-9]{1,10}", str(doc.get("version_name"))
            ):
                build = doc["version_name"]
        except (OSError, ValueError):
            pass
    return {
        "launcher_build": build,
        "checked_at": time.time(),
        "process": process,
        "phase": "",
        "game_version": "",
        "installed_version": version,
        "patch": {},
        "lcu": {"online": False},
        "launcher_name": (
            "WeGame" if launchers[0].parent.name == "WeGameLauncher" else "TCLS"
        )
        if launchers
        else "",
        "needs_update": False,
        "healthy": False,
        "reason": "",
    }


def _version(value: object) -> tuple[int, ...]:
    """Normalize build numbers, e.g. 16.24.845.8005 and 16.24.8458005+branch."""
    match = re.match(
        r"^[vV]?(\d+)\.(\d+)(?:\.(\d+)(?:\.(\d+))?)?(?:[+\- ]|$)", str(value).strip()
    )
    if not match:
        return ()
    major, minor, build, revision = match.groups()
    if len(major) > 4 or len(minor) > 4 or len(build or "") + len(revision or "") > 16:
        return ()
    base = (int(major), int(minor))
    return (
        base + (int(build + (revision.zfill(4) if revision else "")),)
        if build
        else base
    )


def _newer(target: object, current: object) -> bool:
    """Compare versions at shared precision, ignoring packaging differences."""
    left, right = _version(target), _version(current)
    size = min(len(left), len(right))
    return size >= 2 and left[:size] > right[:size]


async def enrich_status(status: dict, client) -> dict:
    """Read only non-sensitive state via the already connected League provider.

    Args:
        status: Local process snapshot.
        client: Connected LCU client, possibly absent during rediscovery.

    Returns:
        Public diagnostics and the signals needed by maintenance.
    """
    if client is None:
        return status

    async def read(path):
        try:
            value = await asyncio.wait_for(client.get(path), timeout=4)
            if isinstance(value, dict) and (
                value.get("errorCode") or value.get("httpStatus", 0) >= 400
            ):
                return None
            return value
        except Exception:
            return None

    session, me, phase, version, patch, checking = await asyncio.gather(
        *(
            read(path)
            for path in (
                "/lol-login/v1/session",
                "/lol-chat/v1/me",
                "/lol-gameflow/v1/gameflow-phase",
                "/lol-patch/v1/game-version",
                "/lol-patch/v1/products/league_of_legends/state",
                "/lol-patch/v1/checking-enabled",
            )
        )
    )
    login = str(session.get("state", "")).upper() if isinstance(session, dict) else ""
    signed = bool(
        isinstance(me, dict)
        and (me.get("puuid") or me.get("summonerId") or me.get("id"))
    )
    online = (
        signed
        and login in {"", "SUCCEEDED", "LOGGED_IN"}
        and str(me.get("availability") or "").lower()
        not in {"disconnected", "connecting"}
    )
    status["lcu"] = {"online": online, "login": login, "chat_ready": signed}
    status["healthy"] = online
    status["phase"] = phase if isinstance(phase, str) else ""
    status["game_version"] = (
        re.split(r"[+ -]", version.strip(), 1)[0]
        if isinstance(version, str) and _version(version)
        else ""
    )
    patch = patch if isinstance(patch, dict) else {}
    target = str(patch.get("targetVersion") or patch.get("currentVersion") or "")
    target = re.split(r"[+ -]", target.strip(), 1)[0] if _version(target) else ""
    try:
        percent = float(patch.get("percentComplete"))
        if not math.isfinite(percent) or not 0 <= percent <= 100:
            percent = None
    except (ValueError, TypeError, OverflowError):
        percent = None
    current = status["game_version"]
    status["patch"] = {
        "is_updating": bool(
            patch.get("isUpdating") is True or patch.get("isPatching") is True
        ),
        "is_paused": patch.get("isPaused") is True,
        "percent": percent,
        "version": target,
        "checking": checking if isinstance(checking, bool) else None,
    }
    status["needs_update"] = bool(
        patch.get("isUpdateAvailable") is True
        or patch.get("isUpdateRequired") is True
        or patch.get("isUpToDate") is False
        or _newer(target, current)
        or _newer(status.get("installed_version"), current)
    )
    return status


def launch_client() -> bool:
    """Request a normal startup through the installed game launcher."""
    for launcher in _launcher_candidates():
        try:
            proc = _process_status()
            if any(
                proc.get(k)
                for k in (
                    "unknown",
                    "league_client",
                    "league_ux",
                    "game",
                    "updater",
                    "launcher",
                )
            ):
                return False
            subprocess.Popen(
                [str(launcher)], cwd=str(launcher.parent), creationflags=_DETACHED
            )
            logger.info("[LOL] Game launch requested via %s", launcher.parent.name)
            return True
        except (OSError, RuntimeError) as exc:
            logger.warning("[LOL] Launcher unavailable: %s", type(exc).__name__)
    return False


def restart_client(expected_pids: list[int]) -> bool:
    """Restart only the observed League process after the idle guard has passed.

    Args:
        expected_pids: IDs from the same observation that triggered recovery.

    Returns:
        True if the client has stopped and the launcher took over.
    """
    import psutil

    root = _game_root()
    if not root or len(expected_pids) != 1 or not _launcher_candidates():
        return False
    pid = expected_pids[0]
    try:
        proc = psutil.Process(pid)
        expected = (root / "LeagueClient" / "LeagueClient.exe").resolve()
        if Path(proc.exe()).resolve() != expected:
            return False
        snapshot = _process_status()
        if any(snapshot.get(k) for k in ("game", "updater", "unknown")) or snapshot[
            "client_pids"
        ] != [pid]:
            return False
        proc.terminate()
        proc.wait(timeout=12)
        for _ in range(8):
            snapshot = _process_status()
            if snapshot.get("launcher") or snapshot.get("updater"):
                return True
            if not snapshot.get("league_ux"):
                break
            time.sleep(1)
        return launch_client()
    except (psutil.Error, OSError):
        logger.warning("[LOL] Client restart unavailable for this Windows user")
        return False


def launcher_action(action: str = "inspect") -> str:
    """Inspect or invoke a supported official game action via accessibility controls.

    Args:
        action: inspect, login, start, update or resume. No account data is read.

    Returns:
        A fixed, non-sensitive state label. Unrecognized windows are left alone.
    """
    if sys.platform != "win32" or action not in {
        "inspect",
        "login",
        "start",
        "update",
        "resume",
    }:
        return "unknown"
    current = _process_status()
    if action != "inspect":
        # A logged-out LeagueClient can remain alive while WeGame exposes the
        # QQ-backed quick-login button. Clicking that button is safe and is the
        # preferred recovery path; only block it during an actual game or when
        # process identity is uncertain.
        blocked = any(current.get(k) for k in ("unknown", "game"))
        if action != "login":
            blocked = blocked or any(
                current.get(k) for k in ("league_client", "league_ux")
            )
        if blocked or (current.get("updater") and action != "resume"):
            return "busy"
    if not current.get("official_pids"):
        return "unknown" if current.get("launcher") or current.get("wegame") else "none"
    script = Path(__file__).with_name("wegame_actions.ps1")
    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script.read_text(encoding="utf-8"),
            ],
            capture_output=True,
            timeout=9,
            creationflags=_CREATE_NO_WINDOW,
            env={
                **os.environ,
                "LOL_LAUNCHER_ACTION": action,
                "LOL_VERIFIED_GAME_PIDS": ",".join(
                    f"{pid}:{kind}" for pid, kind in current["official_pids"].items()
                ),
            },
        )
        value = result.stdout.decode("ascii", errors="ignore").strip()
        if not result.returncode and value in {
            "none",
            "manual",
            "login",
            "update",
            "resume",
            "start",
            "downloading",
            "invoked",
            "ambiguous",
        }:
            return value
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "unknown"
