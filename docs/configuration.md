# LOL Presence · 进阶配置

[返回首页](../README.md) · [完整配置字段](../_conf_schema.json) · [战力档案与榜单](#战力档案与榜单) · [海斗查分](#hexdata-海斗查分配置) · [自动维护](#观察号客户端自动维护)

## 观察号与战绩源

观察号是持续登录游戏客户端、与群友互加好友的游戏账号。插件使用 LCU（本地客户端接口）读取好友状态，使用 SGP 和 LCU 获取战绩、段位。只运行 AstrBot、没有可用客户端时，无法可靠确认群友实时在线状态。

| 配置 | 建议 |
| --- | --- |
| `presence_provider.mode` | 默认 `auto` 依次探测 WeGame 和 LCU；已确定使用本地客户端可选 `lcu`。WeGame 角色解析为实验功能，不能替代好友状态。仅在测试环境使用 `mock` |
| `presence_provider.lcu` | 同机首先使用自动发现；手动配置时填写可信观察机的 `host`（地址和端口）及会话 `password`。客户端重启后端口或令牌可能变化，不要公开客户端接口 |
| `presence_provider.reconcile_interval` | 默认 300 秒补一次好友快照；在线变化还可通过事件收到，不是每 5 分钟群发一次 |
| `match_provider.server_id` | 按观察号大区填写，默认 `hn1`。登录失效、隐私设置或服务不可达都会限制可查询的数据 |
| `resource_saver.enabled` | 默认关闭。专用观察机可在空闲时通过 `kill_ux` 收起界面。请用 `/lol状态 文字` 验证登录和聊天连接，后台进程存在不代表好友列表仍可用 |

## 战力档案与榜单

打开 `archive.enabled`，设置好渲染服务后重载插件。在群中先绑定账号，再发 `/lol榜` 和 `/lol档案 @群友`。读取不到群成员列表时先检查 OneBot 权限，机器人不会把全局榜单当成本群榜单发送。

- **服务**：`archive.t2i_endpoint` 默认 `http://127.0.0.1:6191/text2img`。插件会自动补齐末尾的 `/generate`，以 JSON POST 发送 `html`、`json: false` 和截图 `options`，接收图片字节。有鉴权时设置 `t2i_token`（Bearer）。请使用可信服务；仓库不附带服务端。详见 [调用实现](../archive/render.py)。
- **样本**：`max_games` 默认 100，`cache_seconds` 默认 21600（6 小时）。状态与战绩缓存独立；实时采集失败时可能沿用匹配的旧数据。管理员可用 `/lol榜 刷新` 强制收集。
- **评分**：按组内百分位加权，同分共享平均位置。海斗缺分按 0 参与排序；其他缺项按 50 分计。胜率至少需要 10 局，KDA 和场均助攻至少需要 5 局。段位只展示，不重复计分。`adjust` 与 `floor` 可手动修正，详见 [评分实现](../archive/stats.py)。
- **主题**：`theme=random` 或固定为 `ionia`、`demacia`、`darksouls`、`ai_moe`、`arcane`、`horseracing`、`vct`。可选立绘按 [素材目录说明](../assets/ai_mascots/README.md) 自行放置。
- **读卡**：`hexdata_read` 默认为真，使用可用模型识别保存在本地的海斗卡，`hexdata_max_new` 默认每轮最多 12 张新卡。它和 `hexdata.enabled`（主动网页查分）是两个开关。没有视觉模型时无法从新卡提取分数。

## Hexdata 海斗查分配置

1. 安装 `requirements.txt` 的 Playwright 依赖。Windows 推荐在 `hexdata.browser_channel` 中选择已安装的 `msedge`；使用 `chromium` 时先运行 `python -m playwright install chromium`。
2. 在插件配置开启 `hexdata.enabled`，首次保持 `headless=false`，重载插件。
3. 机器人管理员执行 `/lol 查分 登录`，在机器人所在电脑弹出的**专用浏览器**中手动登录。日常 Edge 已登录不代表专用窗口已登录；不要在群里发送密码/验证码。登录状态只由本机专用浏览器配置目录保存，不读取或复制日常浏览器的 Cookie。
4. 登录后使用 `/lol 查分`、`/lol 查分 @群友` 或 `/lol 查分 游戏名#标签`。图片只回复发起查询的会话，不主动向其他群播报，不影响现有绑定与上线播报。若档案模块开启视觉读卡，保存的卡片可能被发送到配置的视觉模型。

每次查询一人，默认单账号冷却 30 秒，同一 ID 缓存 5 分钟。查询成功只发送战绩卡图片，不附加文字；错误及登录提示仍以文字回复。不进行批量/定时查分，不绕过登录、验证码、额度或自动化限制，不伪装客户端，不自动重试失败请求。站点如限制正常浏览器自动化，会停止并提示；网页结构变化也可能需要维护。无头模式仅在站点允许且已完成登录时使用；Linux 有头模式需要图形桌面。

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

## 观察号客户端自动维护

默认关闭。推荐仅在专用 Windows 观察机启用 `client_maintenance.enabled`，使用本机 LCU、`auto` 或 `lcu` 模式。每 60 秒巡检一次；`/lol状态` 只查看，不会触发重启。启动器更新指游戏更新，不会替你升级 AstrBot 插件。

| 情况 | 行为 |
| --- | --- |
| 未启动 | `auto_start` 尝试拉起启动器和客户端，已有启动器时先检查窗口 |
| 客户端在但未登录 | 开启 `auto_start` 和 `auto_login` 后，可利用本机已登录的 QQ 和 WeGame 提供的快捷登录按钮；需要扫码、验证码或账号选择时由用户处理 |
| 版本变化、更新中 | `auto_update` 交给本机启动器处理，正常下载时暂停重启；遇到暂停或长时间无进展时检查是否可以继续，否则提示人工确认 |
| 持续失联 | `auto_restart` 在达到阈值、通过空闲检查后才尝试重启；组队、选人和对局期间暂缓操作 |

默认失联阈值 15 分钟，无进度阈值 60 分钟，重启和更新分别有 30 / 60 分钟冷却。超过恢复次数上限会等待冷却或提示人工处理。快捷登录依赖有效会话与可交互桌面，无法保证永久免登录；不要把账号密码写进群消息。

## 网络与其他可选功能

- 如果在线状态正常而 `/lol 战绩`、`/lol 段位` 失败，先检查客户端登录、游戏大区和 SGP 连通性。按需配置 `match_provider.proxy`；已有按应用分流的 Windows 环境可单独启用 `match_provider.curl` 使用系统 `curl.exe`，此时不要再叠加代理。WireSock 配置和看门狗不属于本插件。
- 掌盟转发属于实验功能。启用 `zhangmeng.enabled` 前配置独立密钥、限制网络范围；通知原文可能写入本机日志。不要把无鉴权的回调暴露到公网。

## 数据库

SQLite（`data/plugin_data/astrbot_plugin_lol_presence/lol_presence.db`）：

- `bindings` — QQ↔PUUID 绑定（主键 `qq_id+puuid`，改名安全）
- `groups` — 群播报配置（含 `unified_msg_origin`，主动消息用）
- `presence_state` — 最近 Presence 快照（重启恢复 old_state）
- `notification_state` — 播报冷却与开局/结算去重
- `matches` — 战绩缓存

备份时同时保护浏览器资料、档案缓存与日志；这些文件可能包含真实账号标识。绑定库与当前会话的数据不应出现在 GitHub 或公开截图。

## 开发与测试

单元测试与真实 AstrBot 集成测试请分进程运行。集成测试需安装真实 AstrBot，未安装时可设置 `ASTRBOT_SOURCE_DIR` 指向本机 AstrBot 源码目录。

```bash
python -m pytest tests/ -q
python -m pytest integration/ -q -o addopts=""
```

## 目录结构

```
astrbot_plugin_lol_presence/
├── main.py                  # Star 插件入口 + /lol 指令路由
├── archive/                 # 数据快照、评分、榜单与档案渲染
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
