"""AstrBot 插件：英雄联盟国服上线提醒 (LOL Presence)

第一优先级：群成员上号 / 开局 / 结算自动播报。
架构：Provider(数据源) -> PresenceService(状态机) -> Event -> NotificationService -> AstrBot。

业务层不直接依赖具体数据源；云端 Provider 可用时优先云端，
否则回退本地 LCU 观察号（数据能力矩阵见 docs/research.md）。
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
import time
from pathlib import Path

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.message_components import At, AtAll, Image
from astrbot.api.star import Context, Star, StarTools, register

from . import commands
from .archive import ArchiveService
from .providers import build_providers
from .services import lol_client_ops
from .services.client_maintenance import ClientMaintenance
from .services.hexdata_browser import HexdataBrowser
from .services.match_service import MatchService
from .services.notification_service import NotificationService
from .services.player_service import PlayerService
from .services.presence_service import PresenceService
from .storage.database import Database
from .utils.champion import ChampionMap
from .utils.formatter import fmt_help

PLUGIN_NAME = "astrbot_plugin_lol_presence"


class _ArchiveHost:
    """把主插件能力以鸭子类型暴露给 archive 模块，避免 archive 反向依赖插件。"""

    def __init__(self, plugin: "LolPresencePlugin") -> None:
        self.plugin = plugin
        self.players = plugin.players
        self.matches = plugin.matches
        self.presence = plugin.presence
        self.data_dir = plugin.data_dir
        config = dict(plugin._cfg("archive", default={}) or {})
        # 配置里用的是 hexdata_read；archive 模块内部读的是 hexdata。
        if "hexdata" not in config:
            config["hexdata"] = bool(config.get("hexdata_read", True))
        self.config = config
        self.vision_provider = None
        self.champions = plugin.champions
        self.qq_names = plugin.qq_names_map
        self.hexdata_cards_dir = plugin.data_dir / "hexdata-cards"
        self.mascot_dir = Path(__file__).resolve().parent / "assets" / "ai_mascots"

    @property
    def provider(self):
        """Follow the current observation source across client restarts."""
        return self.plugin.provider


@register("astrbot_plugin_lol_presence", "HITZY2002", "英雄联盟国服上线提醒", "v1.5.0")
class LolPresencePlugin(Star):
    """英雄联盟国服上线提醒：上号/开局/结算自动播报 + /lol 查询指令。"""

    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.log = logger

        self.db: Database | None = None
        self.champions = ChampionMap(self._cfg("champion_cdn", default="") or None)
        self.players: PlayerService | None = None
        self.matches: MatchService | None = None
        self.hexdata: HexdataBrowser | None = None
        self.archive: ArchiveService | None = None
        self.client_maintenance: ClientMaintenance | None = None
        self._status_lock = asyncio.Lock()
        self._status_image = None
        self.presence: PresenceService | None = None
        self.data_dir = None
        self.notifier: NotificationService | None = None
        self.provider = None
        self.zhangmeng_provider = None
        self.zhangmeng_webhook = None

        self._tasks: list[asyncio.Task] = []
        self._started_at = time.time()
        self._presence_mode = "auto"
        self._presence_poll_interval = 45
        self._presence_reconcile_interval = 300
        self._presence_cfg: dict = {}
        self._qq_names_cache: dict[str, str] = {}
        self._group_names_cache: dict[str, str] = {}
        self._group_names_at = 0.0
        self._group_rosters = {}
        self._qq_names_at = 0.0

    # ---------------- 配置 ----------------

    def _cfg(self, *path: str, default=None):
        node = self.config
        for key in path:
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node

    # ---------------- 生命周期 ----------------

    async def initialize(self) -> None:
        data_dir = StarTools.get_data_dir(PLUGIN_NAME)
        self.db = Database(data_dir)
        await self.db.init()

        self.players = PlayerService(self.db)
        self.matches = MatchService(self.db)
        self.hexdata = HexdataBrowser(data_dir, self._cfg("hexdata", default={}) or {})
        self.presence = PresenceService(self.db)

        online_cooldown = int(
            self._cfg("notification", "online_cooldown_minutes", default=30) or 30
        )
        self.notifier = NotificationService(
            self.context,
            self.db,
            self.players,
            self.matches,
            self.champions,
            online_cooldown_minutes=online_cooldown,
        )
        self.presence.subscribe(self.notifier.on_presence_event)
        self.data_dir = data_dir
        if bool(self._cfg("archive", "enabled", default=False)):
            host = _ArchiveHost(self)
            try:
                host.vision_provider = await self.context.get_using_provider_async()
            except Exception as exc:  # noqa: BLE001
                logger.warning("[LOL] archive 视觉 provider 获取失败: %s", exc)
            self.archive = ArchiveService(host)
            logger.info("[LOL] archive/ranking module enabled")
        # Restore cached state before a provider can emit its first snapshot.
        # Otherwise a fast WebSocket connection can race with initialize().
        await self.presence.initialize()

        self._presence_mode = str(
            self._cfg("presence_provider", "mode", default="auto") or "auto"
        )
        self._presence_poll_interval = max(
            10,
            int(self._cfg("presence_provider", "poll_interval", default=45) or 45),
        )
        self._presence_reconcile_interval = max(
            60,
            int(
                self._cfg("presence_provider", "reconcile_interval", default=300) or 300
            ),
        )
        self._presence_cfg = self._cfg("presence_provider", default={}) or {}
        self.provider = await build_providers(
            mode=self._presence_mode,
            poll_interval=self._presence_poll_interval,
            reconcile_interval=self._presence_reconcile_interval,
            cfg=self._presence_cfg,
        )
        if self.provider is None:
            logger.warning(
                "[LOL] 无可用 Presence 数据源，自动播报停用；绑定与缓存查询仍可用"
            )
        else:
            self.provider.add_callback(self._on_provider_snapshot)
            self.players.register_provider(self.provider, priority=0)
            bindings = await self.players.all_bindings()
            self.provider.set_monitored({b.puuid for b in bindings})
            try:
                await self.provider.start()
            except Exception as e:  # noqa: BLE001
                logger.warning(
                    "[LOL] Provider first start failed: %s", type(e).__name__
                )
                self.players.unregister_provider(self.provider)
                await self.provider.stop()
                self.provider = None
        self._tasks.append(
            asyncio.create_task(
                self._provider_supervisor(), name="lol-provider-supervisor"
            )
        )

        self._setup_match_providers()

        # 资源守护：观察号机可选开启（自动关闭客户端 UI 省 ~70% 资源）
        self._setup_resource_saver()

        # 掌盟通知 Provider（增量接入，不影响现有 LCU/SGP）
        self._setup_zhangmeng()

        # 观察号客户端保活/自动更新：客户端更新后自动退出→更新→重启
        cm_cfg = self._cfg("client_maintenance", default={}) or {}
        local_host = str(
            (self._presence_cfg.get("lcu") or {}).get("host") or "127.0.0.1"
        ).split(":")[0]
        if (
            cm_cfg.get("enabled", False)
            and self._presence_mode in ("lcu", "auto")
            and local_host in ("127.0.0.1", "localhost")
        ):
            self.client_maintenance = ClientMaintenance(
                data_dir,
                cm_cfg,
                lol_client_ops,
                get_client=self._local_client,
            )
            self._tasks.append(
                asyncio.create_task(
                    self.client_maintenance.run_loop(), name="lol-client-maintenance"
                )
            )
            logger.info("[LOL] client maintenance enabled")

        self._tasks.append(
            asyncio.create_task(self.champions.ensure_loaded(), name="lol-champions")
        )
        logger.info(
            "[LOL] plugin initialized provider=%s match_available=%s zhangmeng=%s",
            getattr(self.provider, "name", "none"),
            self.matches.available,
            "enabled" if self.zhangmeng_provider else "disabled",
        )

    async def terminate(self) -> None:
        for t in self._tasks:
            t.cancel()
        if self._tasks:
            await asyncio.wait(self._tasks, timeout=3.0)
        self._tasks.clear()
        if self.client_maintenance:
            await self.client_maintenance.close()
        if self.hexdata:
            await self.hexdata.close()
        if self.provider:
            await self.provider.stop()
        if self.zhangmeng_provider:
            await self.zhangmeng_provider.stop()
        if self.notifier:
            await self.notifier.stop()
        logger.info("[LOL] plugin terminated")

    # ---------------- Provider 管理 ----------------

    async def _on_provider_snapshot(self, updates) -> None:
        if self.db:
            for update in updates:
                if not update.game_name:
                    continue
                binding = await self.db.get_binding_by_puuid(update.puuid)
                if not binding:
                    continue
                identity = (
                    update.game_name or binding.game_name,
                    update.tag_line or binding.tag_line,
                    update.platform or binding.platform,
                )
                if identity != (
                    binding.game_name,
                    binding.tag_line,
                    binding.platform,
                ):
                    binding.game_name, binding.tag_line, binding.platform = identity
                    await self.db.upsert_binding(binding)
                    logger.info(
                        "[LOL] binding identity refreshed puuid=%s name=%s",
                        binding.puuid[:8],
                        binding.display_name,
                    )
        if self.presence:
            await self.presence.on_snapshot(updates)

    async def _provider_supervisor(self) -> None:
        """Rediscover providers after the local League client stops or restarts."""
        while True:
            provider = self.provider
            healthy = False
            if provider is not None and provider.running:
                try:
                    healthy = await provider.health_check()
                except Exception:  # noqa: BLE001
                    healthy = False

            if not healthy:
                if provider is not None:
                    logger.info(
                        "[LOL] provider %s unavailable, rediscovering", provider.name
                    )
                    try:
                        await provider.stop()
                    except Exception:  # noqa: BLE001
                        pass
                    self.provider = None
                    self.players.unregister_provider(provider)
                    if self.matches:
                        self.matches.disconnect()

                try:
                    candidate = await build_providers(
                        mode=self._presence_mode,
                        poll_interval=self._presence_poll_interval,
                        reconcile_interval=self._presence_reconcile_interval,
                        cfg=self._presence_cfg,
                    )
                except Exception as e:  # noqa: BLE001
                    logger.warning("[LOL] provider rediscovery failed: %s", e)
                    candidate = None

                if candidate is not None:
                    candidate.add_callback(self._on_provider_snapshot)
                    bindings = await self.players.all_bindings()
                    candidate.set_monitored({b.puuid for b in bindings})
                    if self.presence:
                        # Seal the first snapshot after recovery to avoid replay.
                        # This must happen before start() can emit anything.
                        self.presence.mark_reconnected()
                    try:
                        await candidate.start()
                    except Exception as e:  # noqa: BLE001
                        logger.warning("[LOL] recovered provider start failed: %s", e)
                        await candidate.stop()
                    else:
                        self.provider = candidate
                        self.players.register_provider(candidate, priority=0)
                        self._setup_match_providers()
                        # 重连后旧 token/旧缓存可能失效：立即清空，避免返回过期数据。
                        if self.matches:
                            self.matches.invalidate_cache()
                        logger.info("[LOL] provider recovered: %s", candidate.name)
            await asyncio.sleep(60)

    def sync_monitored(self) -> None:
        """把当前所有绑定 puuid 同步给 Provider（后台执行）。"""
        self._tasks.append(asyncio.create_task(self._sync_monitored_async()))

    async def _sync_monitored_async(self) -> None:
        await self.refresh_monitored()

    async def refresh_monitored(self, reconcile: bool = False) -> None:
        """Synchronize bindings and optionally refresh query state immediately."""
        if not (self.provider and self.players):
            return
        bindings = await self.players.all_bindings()
        self.provider.set_monitored({b.puuid for b in bindings})
        if reconcile:
            try:
                updates = await self.provider.snapshot()
                if updates:
                    await self._on_provider_snapshot(updates)
            except Exception as e:  # noqa: BLE001
                logger.warning("[LOL] immediate presence refresh failed: %s", e)

    def _setup_match_providers(self) -> None:
        mode = str(self._cfg("match_provider", "mode", default="auto") or "auto")
        if mode == "off":
            return
        from .providers.lcu import LcuMatchProvider, LcuPresenceProvider
        from .providers.sgp import SgpProvider

        if isinstance(self.provider, LcuPresenceProvider):
            # SGP 优先（战绩/段位可靠性高，token 来自本客户端），
            # LCU 旧接口作为兜底。
            try:
                server_id = str(
                    self._cfg("match_provider", "server_id", default="hn1") or "hn1"
                )
                proxy = str(self._cfg("match_provider", "proxy", default="") or "")
                curl_mode = bool(self._cfg("match_provider", "curl", default=False))
                sgp = SgpProvider(
                    self.provider.client,
                    server_id=server_id,
                    proxy=proxy,
                    curl=curl_mode,
                )
                if curl_mode:
                    logger.info("[LOL] SGP 使用 curl.exe 传输（走 WireSock 隧道）")
                if proxy:
                    logger.info("[LOL] SGP 使用代理 = %s", proxy)
                self.matches.register_provider(sgp)
                logger.info("[LOL] match provider=sgp server=%s", server_id)
            except Exception as e:  # noqa: BLE001
                logger.warning("[LOL] sgp provider init failed: %s", e)
            self.matches.register_provider(LcuMatchProvider(self.provider.client))
            logger.info("[LOL] match provider fallback=lcu")
        elif mode == "sgp":
            logger.warning(
                "[LOL] SGP 需要 LCU 观察号提供 token；当前无 LCU，战绩功能不可用"
            )

    def _local_client(self):
        """Return only the active local observer, including UI-less clients."""
        from .providers.lcu import LcuPresenceProvider

        provider = self.provider
        if not isinstance(provider, LcuPresenceProvider) or not provider.running:
            return None
        if str(getattr(provider.client.creds, "host", "127.0.0.1")).split(":")[
            0
        ] not in {"127.0.0.1", "localhost"}:
            return None
        return provider.client

    def _setup_resource_saver(self) -> None:
        rs_cfg = self._cfg("resource_saver", default={}) or {}
        if not rs_cfg.get("enabled"):
            return
        if self._presence_mode not in ("auto", "lcu"):
            return
        from .services.resource_saver import ResourceSaver

        saver = ResourceSaver(
            mode=str(rs_cfg.get("mode") or "kill_ux"),
            delay_seconds=max(10.0, float(rs_cfg.get("delay_seconds") or 90)),
            check_interval=max(30.0, float(rs_cfg.get("check_interval") or 120)),
            set_priority=bool(rs_cfg.get("set_priority", True)),
            get_client=self._local_client,
        )
        self._tasks.append(
            asyncio.create_task(saver.run_loop(), name="lol-resource-saver")
        )
        logger.info("[LOL] resource saver enabled mode=%s", saver.mode)

    # ---------------- 掌盟通知 ----------------

    def _setup_zhangmeng(self) -> None:
        """初始化掌盟通知 Provider 和 Webhook 路由（增量接入，不影响现有 LCU/SGP）。"""
        zm_cfg = self._cfg("zhangmeng", default={}) or {}
        if not zm_cfg.get("enabled", False):
            logger.info(
                "[LOL] zhangmeng notify provider disabled (config zhangmeng.enabled=false)"
            )
            return

        try:
            from .providers.zhangmeng_notify import ZhangMengNotifyProvider
            from .webhook.zhangmeng import ZhangMengWebhookHandler
        except ImportError as e:
            logger.warning("[LOL] zhangmeng module import failed: %s", e)
            return

        plugin_dir = os.path.dirname(os.path.abspath(__file__))
        patterns_path = zm_cfg.get("patterns_path") or os.path.join(
            plugin_dir, "data", "zhangmeng_patterns.json"
        )
        log_dir = zm_cfg.get("log_dir") or os.path.join(plugin_dir, "logs")
        secret = str(zm_cfg.get("secret", "") or "")
        default_cooldown = int(zm_cfg.get("default_cooldown_minutes", 10) or 10)

        self.zhangmeng_provider = ZhangMengNotifyProvider(
            db=self.db,
            patterns_path=patterns_path,
            default_cooldown_minutes=default_cooldown,
        )
        self.zhangmeng_provider.add_callback(self._on_provider_snapshot)
        # 掌盟 Provider 是被动推送模式，不需要轮询，但需要 start() 设置 running 状态
        asyncio.create_task(self.zhangmeng_provider.start())

        self.zhangmeng_webhook = ZhangMengWebhookHandler(
            provider=self.zhangmeng_provider,
            secret=secret,
            log_dir=log_dir,
        )

        # 注册 Webhook 路由：POST /api/plug/astrbot_plugin_lol_presence/zhangmeng/notify
        async def zhangmeng_notify_view():
            return await self.zhangmeng_webhook.handle()

        try:
            self.context.register_web_api(
                route="zhangmeng/notify",
                view_handler=zhangmeng_notify_view,
                methods=["POST"],
                desc="掌盟通知 Webhook（SmsForwarder → AstrBot）",
            )
            logger.info(
                "[LOL] zhangmeng webhook registered: POST /api/plug/%s/zhangmeng/notify (secret=%s)",
                PLUGIN_NAME,
                "set" if secret else "none",
            )
        except Exception as e:
            logger.warning("[LOL] zhangmeng webhook register failed: %s", e)

    # ---------------- 指令 ----------------

    @filter.command("lol", alias={"LOL", "LoL"})
    async def lol_command(self, event: AstrMessageEvent):
        """/lol 指令组。子指令见 /lol 帮助"""
        args = self._parse_args(event)
        sub = args[0] if args else ""

        # 群内自动登记 umo（后续主动播报的基础）
        group_id = event.get_group_id()
        if group_id and self.db is not None:
            await self.db.upsert_group(group_id, event.unified_msg_origin)

        routing = {
            "": commands.status.cmd_me,
            "我的": commands.status.cmd_me,
            "在线": commands.status.cmd_online,
            "谁在玩": commands.status.cmd_whos_playing,
            "状态": commands.status.cmd_status,
            "车队": commands.status.cmd_party,
            "战绩": commands.match.cmd_history,
            "最近": commands.match.cmd_history,
            "段位": commands.match.cmd_ranked,
            "今日": commands.match.cmd_today,
            "查分": commands.hexdata.cmd_score,
            "海斗分": commands.hexdata.cmd_score,
            "战绩卡": commands.hexdata.cmd_score,
            "绑定": commands.bind.cmd_bind,
            "自动绑定": commands.bind.cmd_autobind,
            "解绑": commands.bind.cmd_unbind,
            "帮助": self._cmd_help,
            "help": self._cmd_help,
            "播报": self._cmd_group_switch,
            "上线播报": self._cmd_group_switch,
            "开局播报": self._cmd_group_switch,
            "结算播报": self._cmd_group_switch,
        }
        handler = routing.get(sub)
        if handler is None:
            yield event.plain_result(fmt_help())
            return
        if sub in {
            "",
            "我的",
            "在线",
            "谁在玩",
            "状态",
            "车队",
        } and self._presence_mode in {"auto", "lcu"}:
            if not self.provider or not self.provider.running:
                yield event.plain_result(
                    "观察号正在重连，暂时无法确认在线情况。可用 /lol状态 查看进度。"
                )
                return
            if not getattr(self.provider, "roster_ready", True):
                yield event.plain_result(
                    "观察号正在同步好友列表，暂时无法确认在线情况。请稍后再试。"
                )
                return
        async for res in handler(self, event, args[1:]):
            yield res

    @filter.command("lol状态", alias={"LOL状态"})
    async def cmd_client_status(self, event: AstrMessageEvent):
        """/lol状态 —— 客户端/更新/数据源健康检查。"""
        from .archive import observer, render

        maintenance = self.client_maintenance
        try:
            if maintenance:
                status = await maintenance.observe()
            else:
                status = await asyncio.to_thread(lol_client_ops.client_status)
                status = await lol_client_ops.enrich_status(
                    status, self._local_client()
                )
            data = observer.context(
                status,
                maintenance.state.to_dict() if maintenance else {},
                bool(self.matches and self.matches.available),
                bool(maintenance),
            )
        except Exception as exc:
            logger.warning("[LOL] Status probe failed: %s", type(exc).__name__)
            yield event.plain_result("暂时无法检查客户端，请稍后再试。")
            return
        args = self._tail_args(event, "lol状态", "LOL状态")
        payload = None
        if (
            self.archive
            and self.archive.endpoint
            and not any(x.lower() in ("文字", "文本", "text") for x in args)
        ):
            try:
                async with self._status_lock:
                    if not self._status_image or self._status_image[0] != data:
                        html = await asyncio.to_thread(
                            render.render_html, "client_status.html", data
                        )
                        image = await render.render_image(
                            self.archive.endpoint,
                            self.archive.token,
                            html,
                            width=960,
                            timeout_sec=12,
                            scale_level="high",
                        )
                        self._status_image = (data, image)
                    payload = self._status_image[1]
            except Exception as exc:
                logger.warning("[LOL] Status card unavailable: %s", type(exc).__name__)
        if payload:
            yield event.chain_result([Image.fromBytes(payload)])
        else:
            yield event.plain_result(observer.plain(data))

    # ---------------- 战力档案 / 榜单（archive 模块） ----------------

    @staticmethod
    def _tail_args(event: AstrMessageEvent, *names: str) -> list[str]:
        """取命令名之后的参数（兼容带不带 / 前缀）。"""
        text = (event.message_str or "").strip().lstrip("/／")
        lowered = text.lower()
        for name in names:
            if lowered.startswith(name.lower()):
                text = text[len(name) :]
                break
        return [arg for arg in text.split() if arg.strip()]

    async def _group_display_name(self, event: AstrMessageEvent) -> str:
        """群名：优先 OneBot HTTP（带超时），避免 event.get_group() 卡住整条命令。"""
        group_id = None
        try:
            group_id = event.get_group_id()
        except Exception:  # noqa: BLE001
            group_id = None
        if group_id:
            try:
                data = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._onebot_http,
                        "get_group_info",
                        {"group_id": int(group_id)},
                    ),
                    timeout=5,
                )
                name = str((data or {}).get("group_name") or "").strip()
                if name:
                    return name
            except Exception:  # noqa: BLE001
                pass
        # 兼容 unittest / 其它平台：带超时地回退 event.get_group()。
        try:
            group = await asyncio.wait_for(event.get_group(), timeout=3)
            name = str(getattr(group, "group_name", "") or "").strip()
            if name:
                return name
        except Exception:  # noqa: BLE001
            pass
        for group in self._known_groups():
            if not group_id or str(group.get("group_id")) == str(group_id):
                return str(group.get("name") or "")
        return "本群"

    def _known_groups(self) -> list[dict]:
        """从插件 DB 读已知群（带超时保护，失败返回空）。"""
        if not self.data_dir:
            return []
        try:
            conn = sqlite3.connect(
                f"file:{(self.data_dir / 'lol_presence.db').as_posix()}?mode=ro",
                uri=True,
            )
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "select group_id from groups where enabled = 1"
            ).fetchall()
            conn.close()
            return [dict(row) for row in rows]
        except sqlite3.Error:
            return []

    def _archive_unavailable(self, event: AstrMessageEvent):
        if self.archive is None:
            return event.plain_result(
                "战力档案/榜单未启用，请管理员在插件配置里打开 archive.enabled 后重载插件。"
            )
        return None

    @filter.command("lol榜", alias={"LOL榜", "战力榜"})
    async def cmd_archive_rank(self, event: AstrMessageEvent):
        """/lol榜 —— 全群 LOL 战力分档排名（archive/ranking 模块）。"""
        guard = self._archive_unavailable(event)
        if guard is not None:
            yield guard
            return
        args = self._tail_args(event, "lol榜", "LOL榜", "战力榜")
        force = bool(args) and args[0] in ("刷新", "refresh")
        if force and not await self._is_group_admin(event):
            yield event.plain_result("刷新榜单需要管理员权限。")
            return
        try:
            group_id = getattr(event, "get_group_id", lambda: None)()
            if group_id:
                members = await self._group_roster(event)
                if not members:
                    yield event.plain_result("未能读取本群成员，请稍后重试。")
                    return
            players = await self.archive.players(force=force)
            if group_id:
                players = self.archive.group_view(players, members)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[LOL] archive 数据收集失败: %s", exc)
            yield event.plain_result("战力数据收集失败，请稍后再试。")
            return
        if not players:
            yield event.plain_result(
                "还没有可用的战力数据：先让群友 /lol 绑定，并确保客户端在线。"
            )
            return
        try:
            group_name = await self._group_display_name(event)
            path = await asyncio.wait_for(
                self.archive.render_rank(players, group_name), timeout=150
            )
        except asyncio.TimeoutError:
            logger.warning("[LOL] archive 榜单渲染超时")
            yield event.plain_result("榜单渲染超时，请稍后重试。")
            return
        except Exception as exc:  # noqa: BLE001
            logger.warning("[LOL] archive 榜单渲染失败: %s", exc)
            yield event.plain_result("榜单渲染失败，请检查渲染服务后重试。")
            return
        try:
            await event.send(MessageChain(chain=[Image.fromFileSystem(path)]))
        except Exception as exc:
            logger.warning("[LOL] Ranking image delivery failed: %s", exc)
            yield event.plain_result(
                f"榜单图片发送失败。当前有 {len(players)} 人上榜，请稍后重试。"
            )

    @filter.command("lol档案", alias={"LOL档案", "战力档案"})
    async def cmd_archive_card(self, event: AstrMessageEvent):
        """/lol档案 [@某人/绑定名] —— 单人 LOL 战力档案卡。"""
        guard = self._archive_unavailable(event)
        if guard is not None:
            yield guard
            return
        try:
            group_id = getattr(event, "get_group_id", lambda: None)()
            if group_id:
                members = await self._group_roster(event)
                if not members:
                    yield event.plain_result("未能读取本群成员，请稍后重试。")
                    return
            players = await self.archive.players()
            if group_id:
                players = self.archive.group_view(players, members)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[LOL] archive 数据收集失败: %s", exc)
            yield event.plain_result("战力数据收集失败，请稍后再试。")
            return
        if not players:
            yield event.plain_result(
                "还没有可用的战力数据：先让群友 /lol 绑定，并确保客户端在线。"
            )
            return
        bot_id = str(event.get_self_id())
        at = next(
            (
                qq
                for part in event.get_messages()
                if isinstance(part, At)
                and (qq := str(part.qq)).isdigit()
                and qq != bot_id
            ),
            None,
        )
        args = self._tail_args(event, "lol档案", "LOL档案", "战力档案")
        target = at or (event.get_sender_id() if not args else None)
        if target is None:
            query = " ".join(args).strip()
            binding = await self.players.find_by_display_name(query)
            target = binding.qq_id if binding else None
        if target is None:
            yield event.plain_result("没找到这个人的绑定，可先 /lol 绑定 游戏名#标签。")
            return
        player = next((p for p in players if str(p.get("qq")) == str(target)), None)
        if player is None:
            yield event.plain_result(
                "这个人还没有可用的战力数据（可能未绑定或没有战绩）。"
            )
            return
        try:
            path = await self.archive.render_card(
                player,
                await self._group_display_name(event),
                **({"peers": players} if group_id else {}),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("[LOL] archive 档案卡渲染失败: %s", exc)
            yield event.plain_result("档案卡渲染失败，请检查渲染服务后重试。")
            return
        try:
            await event.send(MessageChain(chain=[Image.fromFileSystem(path)]))
        except Exception as exc:
            logger.warning("[LOL] Player dossier image delivery failed: %s", exc)
            name = player.get("riot_id") or player.get("game_name") or "该群友"
            score = player.get("score")
            details = f"综合战力：{score}/100。" if score is not None else ""
            yield event.plain_result(
                f"「{name}」档案图片发送失败。{details}请稍后重试。"
            )

    # ----- 供 commands/ 模块使用的辅助 -----

    @property
    def logger(self):
        return logger

    @staticmethod
    def _parse_args(event: AstrMessageEvent) -> list[str]:
        """拆出 lol 之后的参数。"""
        text = (event.message_str or "").strip()
        if text.startswith("/"):
            text = text[1:]
        for prefix in ("lol", "LOL", "LoL"):
            if text.lower().startswith(prefix.lower()):
                text = text[len(prefix) :]
                break
        return [a for a in text.split() if a.strip()]

    @staticmethod
    def _at_qq(event: AstrMessageEvent) -> str | None:
        for comp in event.get_messages():
            if isinstance(comp, At) and not isinstance(comp, AtAll):
                return str(comp.qq)
        return None

    async def resolve_target(
        self, event: AstrMessageEvent, args: list[str]
    ) -> tuple[str | None, str]:
        """查询目标：优先 @，其次绑定名，最后自己。返回 (qq_id, 错误提示)。"""
        at = self._at_qq(event)
        if at:
            return at, ""
        name_args = [a for a in args if not a.isdigit()]
        if name_args:
            b = await self.players.find_by_display_name(name_args[0])
            if b:
                return b.qq_id, ""
            return None, f"未找到「{name_args[0]}」的绑定，请让对方先 /lol 绑定"
        return event.get_sender_id(), ""

    def _onebot_http(self, action: str, params: dict) -> dict | None:
        """调用 SnowLuma 的 OneBot HTTP API（只在本机回环使用）。"""
        import json as _json
        import urllib.request

        # data_dir = AstrBot/data/plugin_data/<plugin>；SnowLuma 在 AstrBot 的同级目录。
        snowluma = (
            self.data_dir.parents[3] / "SnowLuma" / "config" if self.data_dir else None
        )
        if snowluma is None or not snowluma.is_dir():
            return None
        server = None
        for cfg_file in snowluma.glob("onebot_*.json"):
            try:
                payload = _json.loads(cfg_file.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            for item in (payload.get("networks") or {}).get("httpServers") or []:
                if item.get("host") and item.get("port"):
                    server = item
                    break
            if server:
                break
        if not server:
            return None
        if str(server.get("host")).lower() not in ("0.0.0.0","127.0.0.1","localhost","::","::1"):
            return None
        if not str(server.get("port")).isdigit():
            return None
        url = f"http://127.0.0.1:{int(server['port'])}/"
        body = _json.dumps(
            {"action": action, "params": params}, ensure_ascii=False
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        token = str(server.get("accessToken") or "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            request = urllib.request.Request(url, data=body, headers=headers)
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=5) as response:
                data = _json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            logger.debug("[LOL] OneBot API %s 失败：%s", action, exc)
            return None
        return data.get("data")

    def group_member_name_map(self) -> dict[str, str]:
        """QQ → 群名片/群昵称（OneBot 群成员列表，缓存 10 分钟）。"""
        now = time.time()
        if self._group_names_cache and now - self._group_names_at < 600:
            return dict(self._group_names_cache)
        if not self.data_dir:
            return dict(self._group_names_cache)
        groups_db = self.data_dir / "lol_presence.db"
        try:
            conn = sqlite3.connect(f"file:{groups_db.as_posix()}?mode=ro", uri=True)
            rows = [
                str(row[0])
                for row in conn.execute(
                    "select group_id from groups where enabled = 1"
                ).fetchall()
            ]
            conn.close()
        except sqlite3.Error:
            rows = []
        mapping: dict[str, str] = {}
        for group_id in rows:
            members = self._onebot_http(
                "get_group_member_list", {"group_id": int(group_id)}
            )
            for member in members or []:
                qq = str(member.get("user_id") or "").strip()
                if not qq:
                    continue
                name = str(member.get("card") or member.get("nickname") or "").strip()
                if name:
                    mapping[qq] = name
        if mapping:
            self._group_names_cache = mapping
            self._group_names_at = now
        return dict(mapping)

    def qq_names_map(self) -> dict[str, str]:
        """从 AstrBot 的 umo_senders 读取 QQ→群昵称，供榜单显示昵称而不是 QQ 号。"""
        now = time.time()
        if self._qq_names_cache and now - self._qq_names_at < 300:
            return dict(self._qq_names_cache)
        if not self.data_dir:
            return {}
        # data_dir = AstrBot/data/plugin_data/<plugin>；v4 库在 AstrBot/data/。
        database = self.data_dir.parents[1] / "data_v4.db"
        if not database.is_file():
            return dict(self._qq_names_cache)
        try:
            conn = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "select sender_id, sender_name, updated_at from umo_senders "
                "where sender_name != '' order by updated_at"
            ).fetchall()
            conn.close()
        except sqlite3.Error as exc:  # noqa: BLE001
            logger.debug("[LOL] 读取群昵称失败: %s", exc)
            return dict(self._qq_names_cache)
        mapping: dict[str, str] = {}
        for row in rows:
            qq = str(row["sender_id"] or "").strip()
            name = str(row["sender_name"] or "").strip()
            if not qq or not name:
                continue
            # 纯 QQ 号不是昵称：只在没有其它名字时兜底，别覆盖真实群名片。
            if name == qq and qq in mapping:
                continue
            mapping[qq] = name
        # 群成员列表里的 card/nickname 最准（新绑定成员可能还没在 umo_senders 里）。
        mapping.update(self.group_member_name_map())
        self._qq_names_cache = mapping
        self._qq_names_at = now
        return dict(mapping)

    async def _group_roster(self, event: AstrMessageEvent) -> dict[str, str]:
        """Retrieve members through the adapter, with a per-group fallback.

        Args:
            event: Requesting group event.

        Returns:
            An empty map when membership cannot be confirmed.
        """
        gid = str(event.get_group_id() or "")
        if not gid:
            return {}
        cache = self._group_rosters
        key = (
            str(getattr(event, "unified_msg_origin", "")).split(":")[0],
            str(event.get_self_id()),
            gid,
        )
        at, previous = cache.get(key, (0, {}))
        if previous and time.monotonic() - at < 90:
            return previous.copy()
        roster = {}
        bot=getattr(event,"bot",None)
        if gid.isdigit() and callable(getattr(bot,"call_action",None)):
            try:
                extra={"self_id":int(key[1])} if key[1].isdigit() else {}
                items=await asyncio.wait_for(bot.call_action("get_group_member_list",group_id=int(gid),**extra),timeout=4)
                if isinstance(items,list):
                    roster={str(m["user_id"]):str(m.get("card") or m.get("nickname") or "").strip() for m in items if isinstance(m,dict) and m.get("user_id")}
            except Exception as exc:
                logger.debug("[LOL] Group card lookup unavailable: %s",type(exc).__name__)
        try:
            group = await asyncio.wait_for(event.get_group(), timeout=4) if not roster else None
            members = getattr(group, "members", None) or []
            for uid, m in (
                members.items()
                if isinstance(members, dict)
                else (("", m) for m in members)
            ):
                if isinstance(m, dict):
                    uid = uid or m.get("user_id") or m.get("id")
                    nick = m.get("card") or m.get("nickname") or m.get("name")
                else:
                    uid = (
                        uid
                        or getattr(m, "user_id", None)
                        or getattr(m, "id", None)
                        or (m if isinstance(m, (int, str)) else None)
                    )
                    nick = (
                        getattr(m, "card", None)
                        or getattr(m, "nickname", None)
                        or getattr(m, "name", None)
                    )
                if uid:
                    roster[str(uid)] = str(nick or "").strip()
        except Exception as exc:
            logger.debug("[LOL] Adapter roster unavailable: %s", type(exc).__name__)
        if len(roster) < 2 and gid.isdigit():
            try:
                items = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._onebot_http,
                        "get_group_member_list",
                        {"group_id": int(gid)},
                    ),
                    timeout=5,
                )
                if isinstance(items, list) and items:
                    roster = {
                        str(m["user_id"]): str(
                            m.get("card") or m.get("nickname") or ""
                        ).strip()
                        for m in items
                        if isinstance(m, dict) and m.get("user_id")
                    }
            except Exception as exc:
                logger.debug(
                    "[LOL] Roster fallback unavailable: %s", type(exc).__name__
                )
        if roster:
            if len(cache) >= 64 and key not in cache:
                cache.pop(next(iter(cache)))
            cache[key] = (time.monotonic(), roster.copy())
        return roster

    async def group_members(self, event: AstrMessageEvent) -> list[str]:
        """Never silently reduce a group query to just the caller."""
        return list(await self._group_roster(event))

    # ----- 帮助与群开关 -----

    async def _cmd_help(self, _plugin, event: AstrMessageEvent, args: list[str]):
        """统一签名 (plugin, event, args)，与 commands/ 模块一致。"""
        yield event.plain_result(fmt_help())

    _FLAG_MAP = {
        "播报": "enabled",
        "上线播报": "online_notification",
        "开局播报": "game_start_notification",
        "结算播报": "game_end_notification",
    }

    async def _is_group_admin(self, event: AstrMessageEvent) -> bool:
        """AstrBot 管理员 或 QQ 群主/群管理。"""
        if event.is_admin():
            return True
        gid = event.get_group_id()
        if not gid:
            return False
        try:
            group = await event.get_group()
            if group:
                sid = event.get_sender_id()
                owner = str(getattr(group, "group_owner", "") or "")
                admins = {str(x) for x in (getattr(group, "group_admins", None) or [])}
                return sid == owner or sid in admins
        except Exception:  # noqa: BLE001
            pass
        return False

    async def _cmd_group_switch(self, plugin, event: AstrMessageEvent, args: list[str]):
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("请在群聊中使用")
            return
        sub = self._parse_args(event)[0]
        column = self._FLAG_MAP.get(sub, "enabled")
        if not await self._is_group_admin(event):
            yield event.plain_result("该指令需要群管理员权限")
            return
        if not args or args[0].lower() not in ("on", "off", "开", "关"):
            yield event.plain_result(f"用法：/lol {sub} on|off")
            return
        value = 1 if args[0].lower() in ("on", "开") else 0
        await plugin.db.upsert_group(group_id, event.unified_msg_origin)
        await plugin.db.set_group_flag(group_id, column, value)
        yield event.plain_result(f"✅ 已{'开启' if value else '关闭'}本群的「{sub}」")
