# astrbot_plugin_lol_presence 开发报告（2026-08-29）

## 1. 调研结论

**2026 年 8 月当前，国服不存在"无需本地 League Client、仅凭 QQ/WeGame 云端认证即可查询其他用户实时 LOL Presence"的稳定公开接口。**

关键证据（详见 docs/research.md）：

- 旧 TGP 接口（`get_battle_topbar_info` 曾含 `online_status` 字段）凭据体系随"掌上 WeGame"App 2022-09 停运断链 → **legacy / unusable**（2026-08-29 实测 code 500）。
- 新 WeGame pallas 接口（`wegame.pallas.game.LolBattle/*`）2026-06 实测可用，但**只能查 Cookie 属主自己**的战绩，无 Presence 字段。
- WeGame 助手页生产 JS 确认存在 `[2,{qquin,area_id}]` tcall 调用可查**任意 QQ 的角色 basic_info**（QQ→LOL 映射），但无在线状态。
- 掌盟 App 有官方"好友在线"功能，但接口无公开逆向复现 → 无法验证。
- SGP 的 GSM 接口可点查**任意玩家**"是否在游戏中"，且战绩/段位/改名查询齐备——但其两类 JWT（entitlements / league-session）**必须由运行中的客户端登录链派生**，纯云端获取无公开复现（`prod-rso.lol.qq.com` RSO 链路是唯一未突破环节）。

## 2. 使用的数据源

| 层 | 数据源 | 用途 |
| --- | --- | --- |
| 实时 Presence | **LCU 好友 Presence**（REST `/lol-chat/v1/friends` + WSS `OnJsonApiEvent_lol-chat_v1_friends`） | 上线/开局/结束检测（唯一稳定来源） |
| 战绩/段位 | **SGP**：`match-history-query`、`leagues-ledge/v2/rankedStats`（token 取自 LCU）；**LCU 旧接口兜底** | `/lol 战绩`、结算 KDA |
| 英雄名 | 腾讯官方 CDN `game.gtimg.cn` hero_list.js（DataDragon 兜底） | championId→中文名 |
| 云端映射 | WeGame tcall basic_info（实验性，需 Cookie，默认关闭） | `/lol 自动绑定` |

## 3. 为什么选择该方案

调研证明云端只有"角色/自己的战绩"，没有"他人在线"。任务红线是"不伪造 Presence"，
因此：实时层用观察号客户端的好友 Presence（XMPP presence 的 LCU 投影，秒级、可订阅）；
战绩层用 SGP（LeagueAkari 2026-05~08 快照验证，任意 puuid 可查）。业务层只依赖
Provider 抽象，未来云端链路打通后新增 Provider 即可切换。

## 4-6. 部署要求

- **是否需要 League Client：需要一台**（实时播报 + SGP token 的来源）。
- **是否需要观察号：需要**。观察号长期登录国服客户端，群友加其为好友。
- **是否需要 WeGame 登录：不需要**（可选配置 Cookie 仅为实验性自动绑定）。

部署形态：① AstrBot 与客户端同机（Windows，自动探测 LCU，最简）；
② Linux/Docker AstrBot + 远程连观察机 LCU（配置 host+password，lockfile 令牌）；
③ 纯服务器无客户端 → 播报功能自动停用并如实提示，不伪造。

## 7. QQ → LOL 映射

- 主通道：`/lol 绑定 游戏名#TAG` → LCU `alias/lookup`（Riot ID）→ 召唤师名查询兜底 → 解析出 **PUUUID** 落库。
- 辅通道：`/lol 自动绑定` → WeGame tcall（qquin+area_id）按 QQ 解析角色（实验性，找不到时明确提示改用手动绑定）。
- 数据库主键 `(qq_id, puuid)`；`gameName#TAG` 仅展示缓存，**改名后绑定依然有效**（provider 刷新展示名）。

## 8. Presence 获取

- WebSocket 订阅好友事件（增量、秒级）+ 每 5 分钟全量对账防丢事件。
- `availability=offline` 一律 OFFLINE（覆盖残留字段）；`lol.gameStatus` 映射到
  统一状态机（outOfGame→ONLINE、inGame→IN_GAME、champSelect/inQueue/lobby…）；
  未知值保守落 ONLINE/UNKNOWN，**绝不猜测中间态**。
- 断线指数退避重连（1s→60s）；重连后首批全量快照静默封口，状态未变化=0 通知。

## 9. 战绩获取

SGP 优先（`/match-history-query/v1/products/lol/player/{puuid}/SUMMARY`，Bearer entitlements），
LCU 旧接口兜底，结果按 `(game_id, puuid)` 缓存。结算播报按 10/20/40/60s 退避拉取，
战绩未出只播"打完了"，不编 KDA。

## 10. 插件目录结构 / 11. 数据库结构

见 README.md（main + commands/services/providers/storage/models/utils 六层）。
五张表：`bindings`、`groups`（含 umo 与播报开关）、`presence_state`、
`notification_state`（冷却 + 开局/结算独立去重键）、`matches`。

## 12. 已实现指令

`/lol`（自己）、`在线`、`谁在玩`、`状态 @某人`、`战绩 @某人`、`最近 N`、`段位`、`今日`、
`车队`、`绑定 游戏名#TAG`、`自动绑定`、`解绑`、`播报 on/off`、`上线/开局/结算播报 on/off`（群管/AstrBot 管理员）、
`我的播报 on/off`（隐私）、`帮助`。

## 13. 自动播报逻辑

`Provider → PresenceService(状态机) → PresenceEvent → NotificationService → context.send_message(umo, MessageChain)`

- 仅真实 transition 播报；启动/重连首批快照静默封口（重启恢复 old_state）。
- 上线冷却默认 30 分钟（群级可覆盖），断线抖动不刷屏。
- 群开关（上线/开局/结算独立）+ 用户级 `broadcast_enabled` 双重过滤。
- 群 umo 在首次 `/lol` 指令时自动登记，主动消息走正规 `send_message`。

## 14. 安装 / 15. 配置

见 README.md。已部署至 `AstrBot/data/plugins/astrbot_plugin_lol_presence`，
**重启 AstrBot（或 WebUI 重载插件）后生效**。配置经 `_conf_schema.json` 接入 WebUI：
presence_provider.mode（auto/lcu/mock）、poll_interval、reconcile_interval、
match_provider（auto/off + sgp server_id）、notification（三开关+冷却）、champion_cdn、debug。

## 16. 测试结果

**36 个测试全部通过**（`bash run_tests.sh`）：

- 单元测试 34 个（tests/，AstrBot stub 秒级运行）：状态机全迁移对、首启静默
  （A/B online + C offline → 0 通知）、C 上线仅 1 通知、online→online 无事件、
  开局/结束事件、重连全量对账 0 重播、新绑定首见静默、通知冷却、群/用户开关、
  开局去重、结算退避命中/未命中、LCU 好友字段映射（offline 覆盖残留、未知值保守）、
  格式化（无英雄表不显示猜测英雄）、SGP 解析与 token 缓存。
- 集成测试 2 个（integration/，真实 AstrBot v4.27.4 框架全生命周期）：
  initialize→封口→管理员 `/lol 播报 on`→绑定→上线播报（含大区名）→冷却去重→
  `/lol 在线/状态/车队/帮助`→terminate；开局播报→结算退避→KDA 播报。
  集成中发现并修复了 3 个真实缺陷（MessageChain 构造方式、handler 签名路由、
  开局/结算去重键互扰）。

## 17. 当前限制

1. 上线检测要求群友添加观察号为游戏好友（GSM 可查非好友"是否在游戏中"，但无"在线"概念，暂未接入播报层）。
2. SGP token 依赖客户端会话（约 1 小时级有效期），观察号客户端关闭期间战绩/段位指令不可用（播报本身也随客户端停止）。
3. `/lol 自动绑定` 依赖 WeGame Cookie（实验性，tcall 响应结构无公开文档），默认关闭。
4. LCU 战绩旧接口作为兜底，国服近年多次受限；主通道 SGP 正常时无感。

## 18. 后续可扩展项

- **GSM 轮询开局检测**：对非好友也能播"开局/结束"（404→有局），可减少加好友依赖。
- **脱机登录链复现跟进**：若社区打通 QQ ticket→t.lq/prod-rso，SGP 全线可脱离客户端，
  WegamePresenceProvider 即可升级为真云端 Presence（业务层零改动，实现 Provider 即可）。
- 匹配中/选人阶段群内提示（PRESENCE_CHANGED 事件已预留）。
- 下线播报开关、结算多部位图片渲染、云顶模式英雄名抑制（已按队列 ID 预留）。
