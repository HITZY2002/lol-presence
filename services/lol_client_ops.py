"""平台相关的 LOL 客户端探测 / 启动 / 更新操作（Windows 国服）。

单独抽出便于单测与在非 Windows 环境导入：所有函数在不支持的系统上安全降级。
"""

from __future__ import annotations

import base64
import json
import logging
import subprocess
import time
import urllib.request
from pathlib import Path

logger = logging.getLogger("lol_presence.client.ops")

_LOCKFILE_DIRS = (
    r"C:\WeGame\wegame_op\game\TCLS\LeagueClient",
    r"D:\WeGame\wegame_op\game\TCLS\LeagueClient",
    r"E:\WeGame\wegame_op\game\TCLS\LeagueClient",
    r"C:\Riot Games\League of Legends",
    r"D:\Riot Games\League of Legends",
)

_LAUNCHER_DIRS = (
    r"D:\Program Files (x86)\英雄联盟(26)\TCLS",
    r"C:\Program Files (x86)\英雄联盟\TCLS",
    r"D:\WeGame\wegame_op\game\TCLS",
    r"C:\WeGame\wegame_op\game\TCLS",
    r"E:\WeGame\wegame_op\game\TCLS",
)

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)


def _registry_install_dir() -> str | None:
    """Read the CN client install path from the per-user registry key."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Tencent\LoL") as key:
            value, _ = winreg.QueryValueEx(key, "InstallPath")
            return str(value)
    except Exception:  # noqa: BLE001
        return None


def find_lockfile() -> Path | None:
    """Locate the LeagueClient lockfile (registry first, then common dirs)."""
    install = _registry_install_dir()
    if install:
        candidate = Path(install) / "LeagueClient" / "lockfile"
        if candidate.exists():
            return candidate
    for folder in _LOCKFILE_DIRS:
        candidate = Path(folder) / "lockfile"
        if candidate.exists():
            return candidate
    return None


def _parse_lockfile(path: Path) -> dict | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return None
    if not raw:
        return None
    parts = raw.split(":")
    if len(parts) < 5:
        return None
    try:
        return {
            "pid": int(parts[1]),
            "port": int(parts[2]),
            "password": parts[3],
            "protocol": parts[4],
        }
    except (ValueError, IndexError):
        return None


def _lcu_get(info: dict, path: str, timeout: float = 6.0):
    import ssl

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    auth = base64.b64encode(f"riot:{info['password']}".encode()).decode()
    url = f"https://127.0.0.1:{info['port']}{path}"
    request = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}"})
    with urllib.request.urlopen(request, context=ctx, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))


def _process_running(name: str) -> bool:
    """Return whether a Windows image is currently running."""
    try:
        output = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        ).stdout
        return name.lower() in output.lower()
    except Exception:  # noqa: BLE001
        return False


def _client_launcher_window() -> bool:
    """Whether the CN game login window (Launcher\\Client.exe) is open.

    直接按 image name 匹配 ``client.exe`` 可能误伤其它软件；这里用
    ``tasklist /V`` 读窗口标题，只认“英雄联盟”/League 登录窗口。
    """
    try:
        output = subprocess.run(
            ["tasklist", "/V", "/FI", "IMAGENAME eq client.exe", "/NH"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        ).stdout
        if "英雄联盟" in output or "League of Legends" in output:
            return True
        if "client.exe" in output.lower():
            # 读不到窗口标题时（会话隔离等），退化为进程存在即视为登录器已开。
            return True
        return False
    except Exception:  # noqa: BLE001
        return _process_running("client.exe")


def launcher_running() -> bool:
    """Whether a real login/launcher window is open (waiting for login).

    注意：WeGame / ``tcls_core.exe`` 会长期驻留托盘（甚至开机自启），
    不能作为“正在等待登录”的依据，否则客户端没开时也会被判定为
    waiting_login，自动启动永远不会触发。这里只看：
    * RiotClientServices.exe（Riot 登录器）
    * Launcher\\Client.exe / TCLS client.exe 的登录窗口
    """
    if _process_running("RiotClientServices.exe"):
        return True
    return _client_launcher_window()


def client_status() -> dict:
    """Return observe-client health, patch state and whether update is needed."""
    status = {
        "checked_at": time.time(),
        "process": {
            "league_client": _process_running("LeagueClient.exe"),
            "league_ux": _process_running("LeagueClientUx.exe"),
            "riot_client": _process_running("RiotClientServices.exe"),
            "launcher": launcher_running(),
        },
        "lockfile": {"path": "", "valid": False},
        "lcu": {"online": False},
        "phase": "",
        "game_version": "",
        "patch": {},
        "needs_update": False,
        "healthy": False,
        "reason": "",
    }
    lockfile = find_lockfile()
    if not lockfile:
        status["reason"] = "找不到 lockfile（客户端可能没装/路径未知）"
        return status
    status["lockfile"]["path"] = str(lockfile)
    info = _parse_lockfile(lockfile)
    if not info:
        # 国服客户端常见 lockfile 0 字节但 LeagueClientUx 在线：presence 可以通过
        # UX 日志发现 LCU。不要误判成卡死并反复重启客户端。
        if status["process"]["league_ux"] or status["process"]["league_client"]:
            status["healthy"] = True
            status["lcu"]["online"] = True
            status["reason"] = "客户端在线（lockfile 为空，UX 进程在运行）"
            return status
        status["reason"] = (
            "lockfile 为空：客户端还没登录 / 正在更新 / 已被关闭（节省模式下 UX 被关不影响这里）"
        )
        return status
    status["lockfile"]["valid"] = True
    try:
        summoner = _lcu_get(info, "/lol-summoner/v1/current-summoner")
        status["lcu"]["online"] = True
        status["lcu"]["name"] = summoner.get("displayName") or summoner.get("gameName") or ""
        status["phase"] = _lcu_get(info, "/lol-gameflow/v1/gameflow-phase") or ""
        try:
            status["game_version"] = _lcu_get(info, "/lol-patch/v1/game-version") or ""
        except Exception:  # noqa: BLE001
            status["game_version"] = ""
        try:
            patch = _lcu_get(info, "/lol-patch/v1/products/league_of_legends/state")
            status["patch"] = {
                "is_updating": bool(patch.get("isUpdating")),
                "is_paused": bool(patch.get("isPaused")),
                "percent": patch.get("percentComplete"),
                "version": patch.get("currentVersion") or "",
            }
            status["needs_update"] = bool(patch.get("isUpdating")) or (
                patch.get("currentVersion") and status["game_version"]
                and patch.get("currentVersion") != status["game_version"]
            )
        except Exception:  # noqa: BLE001
            status["patch"] = {}
        status["healthy"] = True
    except Exception as exc:  # noqa: BLE001
        status["reason"] = f"LCU 连不上：{exc}"
    return status


def _launcher_candidates() -> list[Path]:
    """启动器候选；优先 Launcher\\Client.exe（无需提权，直接出登录窗）。"""
    candidates: list[Path] = []
    install = _registry_install_dir()
    roots: list[Path] = []
    if install:
        roots.append(Path(install))
    roots += [Path(folder).parent for folder in _LAUNCHER_DIRS]
    seen: set[str] = set()
    for root in roots:
        for relative in (
            Path("Launcher") / "Client.exe",
            Path("TCLS") / "client.exe",
            Path("TCLS") / "Client.exe",
        ):
            candidate = root / relative
            key = str(candidate).lower()
            if key in seen:
                continue
            seen.add(key)
            candidates.append(candidate)
    return candidates


def launch_client() -> bool:
    """Start the TCLS launcher (it checks/updates and opens the login window)."""
    for launcher in _launcher_candidates():
        if not launcher.exists():
            continue
        try:
            subprocess.Popen(
                [str(launcher)],
                cwd=str(launcher.parent),
                creationflags=_DETACHED,
            )
            logger.info("[LOL] 已尝试启动客户端启动器：%s", launcher)
            return True
        except OSError as exc:
            # WinError 740: 该 exe 需要管理员权限（TCLS\client.exe 常见），
            # 继续尝试下一个候选（Launcher\Client.exe 不需要提权）。
            logger.warning("[LOL] 启动器 %s 失败：%s", launcher.name, exc)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[LOL] 启动客户端失败：%s", exc)
    logger.warning("[LOL] 未找到可用的 TCLS/WeGame 启动器，无法自动启动客户端")
    return False


def ensure_riot_client() -> bool:
    """Start Riot Client when present (some CN installs update through it)."""
    if _process_running("RiotClientServices.exe"):
        return True
    install = _registry_install_dir()
    candidates: list[Path] = []
    if install:
        candidates.append(Path(install) / "Riot Client" / "RiotClientServices.exe")
    candidates += [
        Path(r"C:\Riot Games\Riot Client\RiotClientServices.exe"),
        Path(r"D:\Riot Games\Riot Client\RiotClientServices.exe"),
    ]
    for exe in candidates:
        if exe.exists():
            try:
                subprocess.Popen([str(exe)], cwd=str(exe.parent), creationflags=_DETACHED)
                logger.info("[LOL] 已启动 Riot 客户端：%s", exe)
                return True
            except Exception:  # noqa: BLE001
                pass
    return False


def _taskkill(image: str) -> None:
    try:
        subprocess.run(
            ["taskkill", "/IM", image, "/F"],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception:  # noqa: BLE001
        pass


def kill_client() -> None:
    """Force-close League client processes before an update/restart."""
    _taskkill("LeagueClientUx.exe")
    _taskkill("LeagueClient.exe")
    time.sleep(2)


def kill_launcher() -> None:
    """Close a stuck TCLS/Riot updater so it can restart cleanly."""
    _taskkill("tcls_core.exe")
    _taskkill("RiotClientServices.exe")
    time.sleep(2)


def restart_client() -> bool:
    """Restart the client (also lets the launcher finish a pending update)."""
    logger.warning("[LOL] 客户端疑似卡死，执行重启")
    kill_client()
    time.sleep(2)
    return launch_client()
