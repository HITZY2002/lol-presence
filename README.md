# astrbot_plugin_lol_presence

英雄联盟国服 QQ 群上线提醒插件（AstrBot）。群友上号 / 开局 / 结算时自动向群内播报，并提供一整套 `/lol` 查询指令。

> **国服不存在"纯云端查他人实时在线状态"的可用接口**。
> 实时 Presence 层需要一台长期登录的 LOL 客户端（观察号）；
> 战绩/段位层走 SGP（token 同样来自客户端）+ LCU 兜底。

## 功能

- 🟢 **上线播报**：群友打开 LOL 客户端时自动播报（`🟢 张三 上号了 / 艾欧尼亚 · 张三#1234`）
- 🎮 **开局播报**：进入游戏时播报英雄与模式（英雄信息缺失时不猜测）
- 🏁 **结算播报**：游戏结束后按 10/20/40/60s 指数退避等待战绩，出数据才显示 KDA
- 📋 **查询指令**：在线列表 / 谁在玩 / 车队（可开黑名单）/ 战绩 / 段位 / 今日战绩
- 🔒 **隐私**：仅监控已绑定的群友；不携带任何个人绑定数据或登录凭据。启用监控前应征得成员同意。
- 📊 **近100场统计**：战绩查询同时显示平均 K/D/A、KDA 与胜率；实际不足100场时按可取得的场次统计。
- 🖼️ **海斗战绩卡**：按需操作 Hexdata 官网查询、点击生成战绩卡，以原始尺寸图片回复当前会话；不直接调用查分接口。
- 🧩 **Provider 架构**：数据源可替换（wegame / lcu / sgp / mock），业务层零耦合
- 🏆 **战力档案/榜单（可选）**：`/lol榜` 群体分档排名 + `/lol档案` 单人战力卡（雷达图、英雄池、海斗分、上等马/中等马分档）
- 🛠️ **客户端保活/自动更新（可选）**：观察号掉线自动拉起、卡死自动重启、游戏更新后自动退出→更新→重启

## 指令

```
/lol                  查询自己的状态
/lol 我的              查询自己的状态
/lol 在线              本群群友在线状态
/lol 谁在玩            正在游戏中的群友
/lol 车队              在线可开黑的群友（排除游戏中/离线）
/lol 状态 @某人        查询某人状态
/lol 战绩 @某人        最近战绩（默认 5 局）及近100场统计
/lol 最近 10           最近 N 局
/lol 段位 @某人        排位段位
/lol 今日              今日战绩汇总
/lol 查分              自己的 Hexdata 海斗战绩卡（别名：海斗分 / 战绩卡）
/lol 查分 @某人        查询群友绑定的游戏 ID
/lol 查分 游戏名#标签  直接查询（游戏名可含空格，无需绑定/客户端）
/lol榜               全群 LOL 战力分档排名（archive.enabled）
/lol档案 [@某人/绑定名] [主题]  单人战力档案卡（archive.enabled）
/lol状态             客户端 / 更新 / 数据源健康检查
/lol 查分 登录         打开本机专用登录窗口（仅机器人管理员）
/lol 绑定 游戏名#TAG   绑定 LOL 账号（PUUID 主键，改名不受影响）
/lol 绑定 @群友 游戏名#TAG  管理员为群友代绑定
/lol 自动绑定          QQ 自动解析绑定（需 WeGame Cookie，实验性）
/lol 解绑              解除绑定
/lol 播报 on/off       群播报总开关（管理员/群管）
/lol 上线播报 on/off   （管理员/群管）
/lol 开局播报 on/off   （管理员/群管）
/lol 结算播报 on/off   （管理员/群管）
/lol 帮助
```

## 安装

1. 在 AstrBot 插件管理中通过仓库地址安装：`https://github.com/HITZY2002/lol-presence`，或将本目录放入 `AstrBot/data/plugins/astrbot_plugin_lol_presence/`
2. 重启 AstrBot（或在 WebUI 插件页重载）
3. Python 依赖见 `requirements.txt`；AstrBot 通常已安装这些依赖

## Presence 数据源配置（重要）

WebUI → 插件 → LOL 上线提醒 → 配置：

| 模式 | 说明 | 要求 |
| --- | --- | --- |
| `auto`（默认） | 云端 wegame → 本地 LCU 依次探测 | 见下 |
| `lcu` | 强制 LCU 观察号 | 与客户端同机（Windows）或远程配置端口+密码 |
| `mock` | 测试模拟源（不发真实数据） | 无 |

**观察号部署形态**（当前唯一能实现"上线播报"的方式）：

1. 准备一个小号（观察号）在一台 Windows 机器上登录 LOL 国服客户端
2. 需要实时监控的群友把观察号加为游戏好友。未加好友也可以先绑定，查询会说明未加好友；添加后自动对齐身份。
3. AstrBot 与该客户端同机部署（自动探测 LCU），或在插件配置中手动填
   `host`（如 `192.168.1.10:58528`）与 `password`（`remoting-auth-token`）
4. 客户端保持登录即可，无需进入对局；插件通过好友 Presence 实时感知状态

> **部分国服客户端版本注意**：可能出现 lockfile 为空的情况。
> 插件自动发现链为：进程参数 → 注册表安装目录（`HKCU\SOFTWARE\Tencent\LoL`）
> → Riot Client lockfile（新 5 字段格式）→ **UX 日志解析**（无需提权）。
> 远程部署时 `password` 从观察机的 UX 日志里取
> （`<安装目录>\LeagueClient\*_LeagueClientUx.log` 中 `--remoting-auth-token=`）。

### 观察号后台运行 / 资源压到最低（实测数据）

| 状态 | 内存 | 进程数 | 好友监控 |
| --- | --- | --- | --- |
| 客户端界面正常 | 912 MB | 17 | ✓ |
| 关闭界面仅留后端 | **286 MB** | **2** | ✓ 完全正常 |

- 插件内置 **资源守护**（配置 `resource_saver.enabled=true`）：连接客户端后自动
  调用客户端官方接口 `POST /riotclient/kill-ux` 关闭全部界面进程（无需提权），
  内存直降约 69%，GPU 渲染归零；好友监听（XMPP）与 SGP 战绩 token 全部保留。
- 安全护栏：仅在 gameflow 处于大厅/空闲时执行，绝不在选人/对局中触发；
  界面可随时经 WeGame 重开，重连后插件自动重新发现并再次收起。
- 进程优先级限制（BelowNormal）会被 UAC 拒绝（除非 AstrBot 以管理员运行），
  插件会尝试并静默降级；Windows 没有对单进程硬性内存/GPU 预算的通用机制，
  关闭 UI 是最有效的手段。

战绩/段位（P1 功能）同样需要观察号：SGP 的 Bearer token 取自客户端会话
（`/entitlements/v1/token` + `/lol-league-session/v1/league-session-token`），
客户端关闭时战绩查询自动降级，恢复后自动重连。

纯 Linux 服务器（无任何客户端）可运行本插件，绑定与缓存查询可用，
但**上线播报不可用**——插件会明确提示，不会伪造数据。

## Hexdata 海斗查分配置

1. 安装 `requirements.txt` 的 Playwright 依赖。Windows 推荐在 `hexdata.browser_channel` 中选择已安装的 `msedge`；使用 `chromium` 时先运行 `python -m playwright install chromium`。
2. 在插件配置开启 `hexdata.enabled`，首次保持 `headless=false`，重载插件。
3. 机器人管理员执行 `/lol 查分 登录`，在机器人所在电脑弹出的**专用浏览器**中手动登录。日常 Edge 已登录不代表专用窗口已登录；不要在群里发送密码/验证码。登录状态只由本机专用浏览器配置目录保存，不读取或复制日常浏览器的 Cookie。
4. 登录后使用 `/lol 查分`、`/lol 查分 @群友` 或 `/lol 查分 游戏名#标签`。图片只回复发起查询的会话，不主动向其他群播报，不加入 LLM 上下文，不影响现有绑定、上线播报和战绩数据源。

一次只查询一人，默认全局冷却 30 秒，同一 ID 缓存 5 分钟。查询成功只发送战绩卡图片，不附加文字；错误及登录提示仍以文字回复。不进行批量/定时查分，不绕过登录、验证码、额度或自动化限制，不伪装客户端，不自动重试失败请求。站点如限制正常浏览器自动化，会停止并提示；网页结构变化也可能需要维护。无头模式仅在站点允许且已完成登录时使用；Linux 有头模式需要图形桌面。

图片保留官网原始内容和来源标识；海斗分是 Hexdata 的估算，不是 Riot 官方隐藏分。数据来源：[Hexdata 海斗查分](https://hexdata.com.cn/matchmaking-position)。个人查询与引用请遵循 [Hexdata 使用边界](https://hexdata.com.cn/methodology#data-license)；成批转载或商用需另外获得许可。

私有浏览器资料保存在 AstrBot 插件数据目录的 `hexdata-browser/`，卡片保存在 `hexdata-cards/`，不属于插件源码，禁止提交、打包或公开。查询卡片可能含游戏 ID 和战绩，应仅在当事人同意的会话中使用。

也可在本机运行 `python scripts/hexdata_setup.py --data-dir <AstrBot 的本插件数据目录> --channel msedge` 手动完成首次登录，再按 Enter 关闭专用窗口。可加 `--game-id '游戏名#标签'` 测试一张卡；不要在插件正在使用同一浏览器资料时运行此工具。

### 固定邮箱自动续登（可选）

开启 `hexdata.auto_login` 前，用 `python scripts/hexdata_mail_setup.py --data-dir <本插件数据目录> --api-base https://<邮箱API域名> --domain <邮箱域名> --site-password-file <本机服务密码文件>`
创建一个专用邮箱；无服务密码时省略最后一个参数。API 使用 cloudflare_temp_email 的 Address JWT，以及 `/api/settings`、`/api/parsed_mails`、`/api/parsed_mail/:id`。已有凭据会复用；创建结果不明确时停止，不自动再建邮箱。

仅在登录过期时通过官网控件获取一次验证码，校验专用收件人、Hexdata 发件域名、邮件时间和验证码后恢复原查询；不退出有效会话，不调用 Hexdata 私有登录接口。验证码发送冷却 10 分钟并跨重载保留，取码最多等待 60 秒。遇人机验证、协议确认、邮箱授权失效或限流时停止，仍可用 `/lol 查分 登录` 手动处理。

`hexdata.mail_credentials_file` 留空时使用插件数据目录 `hexdata-mailbox.json`。文件含邮箱 JWT，服务密码文件也需保留在本机；必须限制访问，禁止提交、打包或公开。邮箱服务若会自动清理闲置地址，管理员须保留该专用地址。源码和测试不含真实邮箱凭据。

### 多账号并发（可选）

默认单账号一次只处理一个查分请求。需要同时响应多个查分时，可为每个账号准备独立邮箱：

1. 先用上面的 `hexdata_mail_setup.py` 创建第一个邮箱（含 `site_password_file`，脚本要靠它继续开户）；
2. 用 `python scripts/hexdata_accounts_setup.py --data-dir <本插件数据目录> --count 3` 追加 3 个插件专用邮箱。脚本只会新增 `hexdata-mailbox-2.json` …，从不覆盖或轮换已有凭据，失败即停止且不打印任何密钥；
3. 配置 `hexdata.concurrency`（1～4），插件会为每个账号分配独立浏览器 profile（`hexdata-browser/`、`hexdata-browser-2/` …），按并发度轮流查询；
4. 新账号第一次被使用时，`/lol 查分` 的自动续登会用「验证码登录 / 注册」在 Hexdata 完成注册与登录，无需手动输入密码；也可 `/lol 查分 登录 2` 单独打开某个账号的浏览器检查；
5. 账号池只用于并行查询自己的战绩，不用于绕过站点额度、风控或多账号刷分；请遵守 Hexdata 的使用边界，账号与卡片数据不要外传或批量转载。

> 账号池的并发数不会超过实际配置的账号数；单账号模式（显式配置 `mail_credentials_file`）行为与旧版完全一致。

## 战力档案与榜单（可选）

在插件配置里打开 `archive.enabled` 后，复用本插件已有的绑定、战绩与海斗卡数据，提供：

- `/lol榜`：全群战力分档排名（天马 / 上等马 / 中等马 / 下等马 / 驮马），按组内百分位综合评分（海斗分、胜率、KDA、参团率加权）；
- `/lol档案 [@某人/绑定名] [主题]`：单人战力卡（实际样本、战力拆解、雷达图、英雄池、近期战绩、开黑搭子）；
- `/lol榜 刷新`：管理员强制刷新数据。

数据源与查询完全复用本插件：`host.players.all_bindings()` + `host.matches.get_history()` + `hexdata-cards/`，
不重复读库、不重复发现客户端。配置项（`archive.*`）：`theme`、`max_games`、`cache_seconds`、
`adjust`（人工评分修正）、`floor`（最低档位保证）、`t2i_endpoint`/`t2i_token`（HTML 渲染服务）、
`hexdata_read`（视觉读海斗卡）。

> 抓不到实时战绩时自动回退上一次好数据，并在卡片/榜单页脚标注缓存；`t2i_token` 等本机凭据不要提交到公开仓库。

## 观察号客户端自动维护（可选）

`client_maintenance.enabled=true` 后，后台巡检观察号客户端（默认 60 秒一次）：

| 场景 | 行为 |
| --- | --- |
| 客户端/启动器都没开 | 自动拉起 TCLS / WeGame 启动器（启动器已打开则不重复拉） |
| 进程在但 LCU 持续不可用超过 `restart_after_minutes` | 自动重启客户端（顺带触发启动器更新检查） |
| 检测到版本不一致 / `lol-patch` 正在更新 | 关闭旧客户端进程，交给启动器完成更新，更新完成后重新拉起 |
| 更新暂停/长时间无进度超过 `update_timeout_minutes` | 重启启动器让更新继续 |
| 正常在线 | 不动，记录版本与阶段 |

命令 `/lol状态` 会显示客户端健康、游戏版本、更新进度、自动维护最近动作和战绩数据源状态。
配置项：`auto_start` / `auto_restart` / `auto_update`、`check_interval_seconds`、
`restart_after_minutes`、`update_timeout_minutes`、重启/更新冷却。

> 自动更新只会驱动本机启动器完成「退出→更新→重启」这一流程；国服客户端的登录态是否自动恢复取决于
> 客户端自身的「记住密码 / 免密登录」设置。不要把账号密码写进配置或群消息。

## SGP 网络方案（国服战绩接口被出口拦截时）

国服 SGP 网关是 `https://{server}-sgp.lol.qq.com:21019`。部分家宽/校园网会对该端口的
TLS 握手直接重置（TCP 能连、TLS 立刻 EOF），表现为 `/lol战绩`、`/lol段位` 全部失败，
但客户端在线状态、海斗查分正常。

推荐用 **WireGuard/WireSock 连一台国内中转（如阿里云）**，并做**目的地分流**：只让
SGP/RSO 的目标 IP 走隧道，其余流量（LLM、QQ、浏览器）保持原样：

1. 先在 WireSock 里导入一份到中转服务器的隧道配置（全量或已有配置均可）；
2. 生成只路由 SGP/RSO 的配置：
   `python scripts/wiresock_sgp_profile.py --input full.conf --output lol-sgp-all.conf`
3. 导入并连接：
   ```
   wiresock-connect-cli import D:\path\lol-sgp-all.conf
   wiresock-connect-cli connect lol-sgp-all -exit
   ```
4. 插件配置 **`match_provider.proxy` 必须留空**——填 HTTP 代理会让 SGP 请求绕过隧道；
5. `/lol状态` 或日志里看到「实时战绩」恢复即成功。看门狗脚本可周期检查
   `wiresock-connect-cli status`，未连接时自动 `connect lol-sgp-all -exit`。

> 该方案只把战绩接口流量交给中转服务器，不上传账号密码；隧道配置含私钥，
> 必须留在本机，禁止提交到仓库或群聊。无中转服务器时，插件会在 SGP 不可用时
> 自动回退缓存并明确标注。

## 战力榜视觉主题（7 套）

`/lol榜` 现在是 **1080px 长图 + 防错位公共布局底座 + 7 套视觉主题包**，主题只影响配色与装饰，不影响战力算法与数据字段：

| 主题 | 风格 |
| --- | --- |
| `ionia`（默认） | 艾欧尼亚 · 灵花墨影（东方暗黑奇幻电竞） |
| `demacia` | 德玛西亚 · 禁魔白石（高对比亮色建筑史诗） |
| `darksouls` | 黑暗之魂 · 传火余烬（哥特魂系 HUD） |
| `ai_moe` | AI 娘化天团 · 二游机能战力板 |
| `arcane` | 皮城与祖安 · 海克斯微光双城 |
| `horseracing` | 港式《马经》战力日报 |
| `vct` | VCT 赛事转播 HUD |

- 配置项：`archive.theme`（默认 `ionia`，`random` 每次随机）；
- 临时切换：`/lol榜 ionia`、`/lol档案 ai_moe`、`/lol档案 @某人 vct`。省略目标查看自己，省略主题使用插件配置；
- 布局契约：8 列固定 Grid（排名/头像/玩家信息/战力/胜率/KDA/段位/海斗），昵称和游戏 ID 强制单行省略，称号胶囊不折行，段位主副行不截断；
- `ai_moe` 可从 `assets/ai_mascots/` 读取五档自备立绘和一张总榜客串图。仓库不包括私有立绘；未安装立绘时使用对应的内置 SVG 徽章。
- 另外六套共用 `assets/rank_covers/` 中的生成插画。插画和 AI 娘角色随 HTML 内嵌；榜单和个人档案默认用 1080 px 逻辑宽度与 2×截图倍率。个人档案区分无明细、缓存回退和真实零值。

> 使用 `scripts/preview_rank_themes.py <cache.json> <输出目录> --browser <Chromium路径> --require-covers`，可对至少四人的私有缓存生成七张 `preview_*.png` 和一份 `validation.json`。请勿提交真实群友的缓存或预览图。

## 播报逻辑

- 状态机：`OFFLINE / ONLINE / LOBBY / MATCHMAKING / CHAMP_SELECT / IN_GAME`
- 只有真实 transition 才播报；插件启动与断线重连后的首批全量快照**静默封口**，绝不刷屏
- 同一玩家上线播报默认 30 分钟冷却（群可覆盖，防断线抖动刷屏）
- 同一局 `gameId` 的开局/结算各自只播报一次
- 结算时战绩未出则只播报"打完了"，**不编造 KDA**

## 数据库

SQLite（`data/plugin_data/astrbot_plugin_lol_presence/lol_presence.db`）：

- `bindings` — QQ↔PUUID 绑定（主键 `qq_id+puuid`，改名安全）
- `groups` — 群播报配置（含 `unified_msg_origin`，主动消息用）
- `presence_state` — 最近 Presence 快照（重启恢复 old_state）
- `notification_state` — 播报冷却与开局/结算去重
- `matches` — 战绩缓存

## 开发

```bash
python -m pip install -r requirements.txt pytest pytest-asyncio
python -m pytest tests/ -q
# 集成测试必须另开进程运行，并在真实 AstrBot 环境内执行：
# 如 AstrBot 未安装在当前环境，可设置 ASTRBOT_SOURCE_DIR 为其源码目录。
python -m pytest integration/ -q -o addopts=""
```

- `tests/` — 单元测试（使用 `tests/stubs/` 中的 AstrBot 桩，秒级完成）
- `integration/` — 集成测试（真实 AstrBot 框架全生命周期验证）
- `docs/research.md` — 数据源调研报告（能力矩阵、失效接口清单、架构决策依据）

## 目录结构

```
astrbot_plugin_lol_presence/
├── main.py                  # Star 插件入口 + /lol 指令路由
├── commands/                # 指令实现（bind / status / match）
├── services/
│   ├── presence_service.py  # 状态机（transition 判定、首启封口）
│   ├── player_service.py    # 绑定与玩家解析
│   ├── match_service.py     # 战绩/段位 + 结算退避等待
│   └── notification_service.py  # 事件→群播报（冷却/去重/主动消息）
├── providers/
│   ├── base.py              # PresenceProvider / MatchProvider 抽象 + 能力声明
│   ├── lcu.py               # 本地客户端：好友 Presence (REST+WSS) + 兜底战绩
│   ├── sgp.py               # 腾讯 SGP：战绩/段位/GSM（token 取自 LCU）
│   ├── wegame.py            # WeGame 云端：实验性 QQ→角色解析（无 Presence）
│   └── mock.py              # 测试模拟源
├── storage/database.py      # SQLite + migrations
├── models/                  # Binding / PlayerPresence / MatchSummary
└── utils/                   # 英雄表(腾讯CDN) / 队列映射 / 消息格式化
```

## 已知限制

1. 上线检测依赖"群友添加观察号为好友"；未加好友的玩家可以预绑定，但无法确认其实时在线状态。
2. 国服 Riot ID 体系特殊：绑定主要靠召唤师名/好友列表解析，`#TAG` 兼容但不保证全大区可查
3. SGP 战绩 token 随客户端会话，客户端离线时战绩/段位指令不可用（实时播报不受影响，恢复后自动续期）
4. WeGame 云端（`wegame.py`）当前仅实验性 QQ→角色解析，云端 Presence 经调研确认不存在可用接口

## 隐私与安全

- 不要求 QQ 密码。可选的 WeGame Cookie、LCU 凭据与掌盟 Webhook 密钥在用户自己的配置中管理，禁止提交到公开仓库。
- 日志脱敏：token/skey/ticket 一律不输出，PUUID 截断显示，群号掩码
- 已绑定成员默认参与播报，群播报开关由管理员控制；当前版本不提供 `/lol 我的播报` 命令。
- 掌盟 Webhook 属于实验功能，会在本地记录通知原文；必须配置鉴权密钥，不要直接暴露无鉴权接口。
- 仅供个人学习与合法使用，请遵守平台规则并取得被监控成员的同意。本项目不是 Riot Games、腾讯或 AstrBot 的官方产品。

## 参考项目

- [LeagueAkari](https://github.com/LeagueAkari/LeagueAkari)：LCU 生态最完整的开源工具之一，本项目的客户端工具链与交互设计参考了它的实现思路（不依赖其代码，仅作学习参考）。

## 许可证

MIT License，见 [LICENSE](LICENSE)。依赖组件按各自的许可证分发。
