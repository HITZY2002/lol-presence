"""Safe, read-only observer status for image and plain responses."""

from __future__ import annotations
import time
from .rank_view import load_cover


def context(status: dict, state: dict, match_ok: bool, auto: bool) -> dict:
    """Combine the immediate health probe with the last maintenance outcome.

    Args:
        status: Current process and login snapshot.
        state: Last completed check.
        match_ok: Whether a match source is registered.
        auto: Whether automatic maintenance is running.

    Returns:
        Screenshot fields stripped of process IDs and account identifiers.
    """
    patch = status.get("patch") or {}
    process = status.get("process") or {}
    live = status.get("healthy", False)
    login = status.get("lcu") or {}
    phase = state.get("phase", "unknown")
    manual = phase in {"action_failed", "manual", "error", "update_stalled"}
    progress = (
        patch.get("percent")
        if patch.get("is_updating") or patch.get("is_paused")
        else None
    )
    reason = state.get("reason", "") if auto else ""
    if patch.get("is_paused"):
        headline, reason, tone = "更新暂停", "等待启动器继续下载", "watch"
    elif patch.get("is_updating") or process.get("updater"):
        headline, reason, tone = "正在更新", "下载或安装期间暂停重启", "watch"
        if progress is not None:
            reason += f" · {progress:g}%"
    elif (status.get("phase") or "") not in ("", "None") or process.get("game"):
        headline, reason, tone = (
            "对局保护中",
            "正在组队、匹配或游戏，维护操作已暂停",
            "watch",
        )
    elif manual and state.get("needs_update") and auto:
        headline, tone = "需要确认", "manual"
    elif status.get("needs_update") or (
        auto and state.get("needs_update") and phase == "update_required"
    ):
        headline, reason, tone = (
            "有可用更新",
            reason if phase == "update_required" else "已发现新版本，等待启动器处理",
            "watch",
        )
    elif live:
        headline, reason, tone = "连接正常", "观察号已登录，聊天服务可用", "good"
    elif manual and auto:
        headline, tone = "需要确认", "manual"
    elif phase in {"restarting", "starting", "logging_in", "updating", "waiting_login"}:
        headline, tone = "正在恢复", "watch"
    else:
        headline, tone = "等待连接", "watch"
        if phase == "lcu_online" or not reason:
            reason = "暂时无法确认观察号已登录"
    checks = [
        (
            "观察号登录",
            "已登录" if live or login.get("login") == "SUCCEEDED" else "待确认",
        ),
        ("聊天连接", "正常" if login.get("chat_ready") and live else "未就绪"),
        ("战绩数据源", "已连接" if live and match_ok else "未就绪"),
    ]
    details = [
        ("运行版本", status.get("game_version") or "未读取"),
        ("本机游戏版本", status.get("installed_version") or "未读取"),
        (
            "更新渠道",
            "WeGame 接管"
            if patch.get("checking") is False
            and status.get("launcher_name") == "WeGame"
            else patch.get("version") or "等待启动器确认",
        ),
    ]
    if status.get("launcher_build"):
        details.append(("本机游戏包", status["launcher_build"]))
    for label, key in [
        ("最近巡检", "checked_at"),
        ("最近在线", "last_online"),
        ("冷却结束", "next_attempt"),
    ]:
        t = state.get(key, 0)
        if t and (key != "next_attempt" or (not live and t > time.time())):
            details.append((label, time.strftime("%m-%d %H:%M", time.localtime(t))))
    return dict(
        headline=headline,
        reason=reason,
        tone=tone,
        progress=progress,
        checks=checks,
        details=details,
        auto="自动维护已开启" if auto else "自动维护已关闭",
        launcher=status.get("launcher_name") or "观察号",
        actions=list(reversed(state.get("actions", [])[-3:])),
        timestamp=time.strftime("%Y-%m-%d %H:%M"),
        art=load_cover("beacon") or "",
    )


def plain(data: dict) -> str:
    """Return the same diagnostic fields as the image in text form."""
    return "\n".join(
        [f"【LOL 观察号】{data['headline']} · {data['auto']}", data["reason"]]
        + [f"{k}：{v}" for k, v in data["checks"] + data["details"]]
        + data["actions"]
    )
