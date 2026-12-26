# LOL Presence · 群友上线与战力榜

[![Tests](https://github.com/HITZY2002/lol-presence/actions/workflows/tests.yml/badge.svg)](https://github.com/HITZY2002/lol-presence/actions/workflows/tests.yml)
[AstrBot 插件](metadata.yaml) · [群聊效果](#群聊效果) · [快速开始](#快速开始) · [指令](#指令) · [进阶配置](docs/configuration.md) · [MIT](LICENSE)

在 QQ 群里绑定国服英雄联盟账号，查看谁在线、谁在打、谁能开黑。开启播报后，机器人会在群友上线、开局和结算时提醒。可选功能包括近 100 场统计、海斗查分、七套战力榜与个人档案、观察号自动维护。

## 群聊效果

### 绑定账号

发送 `/lol 绑定 游戏名#标签`。解析到账号后，即使还没和观察号互加好友，也可以先保存绑定。成为好友后自动对齐，无需再次绑定。

[![绑定文字回复对照：已是好友时监控生效；未加好友时保存绑定并提示添加观察号。双方名称和标签均打码。](docs/images/binding.jpg)](docs/images/binding.jpg)

> **公开示例已脱敏。** 群名、群昵称、头像首字及战绩均为虚构；召唤师和观察号的名称、编号统一显示为 `••••#•••••`。实际使用时请填写完整游戏 ID。打码仅用于本页展示，群内正常回复可能显示真实游戏 ID。

### 战力榜与个人档案

左侧用 `/lol榜` 看全群排名，右侧用 `/lol档案 @群友` 看同一位榜首的战力构成、能力雷达、近期对局、常用英雄和开黑搭子。点击图片可查看完整长图。

<table>
<tr><th width="53%">/lol榜 · VCT 赛事转播</th><th width="47%">/lol档案 · 艾欧尼亚</th></tr>
<tr>
<td valign="top"><a href="docs/images/rank-vct.jpg"><img src="docs/images/rank-vct.jpg" alt="VCT 主题：16 位虚构群友的领奖台、分档、胜率、KDA 和海斗分；游戏 ID 已打码"></a></td>
<td valign="top"><a href="docs/images/profile-ionia.jpg"><img src="docs/images/profile-ionia.jpg" alt="艾欧尼亚个人档案：榜首战力拆解、近期对局、英雄池和活跃时段；游戏 ID 已打码"></a></td>
</tr>
</table>

<details>
<summary><b>展开另外六套榜单主题</b> · 艾欧尼亚、德玛西亚、黑暗之魂、AI 娘、双城、港式马经</summary>

<table>
<tr><th width="33%">艾欧尼亚 · 灵花墨影</th><th width="33%">德玛西亚 · 禁魔白石</th><th width="33%">黑暗之魂 · 传火余烬</th></tr>
<tr>
<td valign="top"><a href="docs/images/rank-ionia.jpg"><img src="docs/images/rank-ionia.jpg" alt="艾欧尼亚 · 灵花墨影主题战力榜，召唤师名称和编号已打码"></a></td>
<td valign="top"><a href="docs/images/rank-demacia.jpg"><img src="docs/images/rank-demacia.jpg" alt="德玛西亚 · 禁魔白石主题战力榜，召唤师名称和编号已打码"></a></td>
<td valign="top"><a href="docs/images/rank-darksouls.jpg"><img src="docs/images/rank-darksouls.jpg" alt="黑暗之魂 · 传火余烬主题战力榜，召唤师名称和编号已打码"></a></td>
</tr>
<tr><th width="33%">AI 娘 · 机能战力板</th><th width="33%">皮城与祖安 · 海克斯双城</th><th width="33%">港式马经 · 战力日报</th></tr>
<tr>
<td valign="top"><a href="docs/images/rank-ai_moe.jpg"><img src="docs/images/rank-ai_moe.jpg" alt="AI 娘 · 机能战力板主题战力榜，召唤师名称和编号已打码"></a></td>
<td valign="top"><a href="docs/images/rank-arcane.jpg"><img src="docs/images/rank-arcane.jpg" alt="皮城与祖安 · 海克斯双城主题战力榜，召唤师名称和编号已打码"></a></td>
<td valign="top"><a href="docs/images/rank-horseracing.jpg"><img src="docs/images/rank-horseracing.jpg" alt="港式马经 · 战力日报主题战力榜，召唤师名称和编号已打码"></a></td>
</tr>
</table>

</details>

榜单和档案每次出图默认从七套主题中随机选取，可能连续抽到同一套。无需在指令中指定主题。两者都按本群成员筛选；没有有效样本和海斗分的玩家单列待定。

<details>
<summary><b>查看观察号状态卡与上线、结算播报示例</b></summary>

`/lol状态` 只读检查客户端登录、聊天连接、战绩数据源、更新和最近维护记录。未配置出图服务时会回复文字，亦可直接使用 `/lol状态 文字`。

<p align="center"><a href="docs/images/observer.jpg"><img src="docs/images/observer.jpg" width="480" alt="观察号健康状态卡示例：登录、聊天、战绩源、客户端版本与最近维护记录"></a></p>

**上线通知与结算通知示意**（实际为两条独立的群消息）：

```text
🟢 •••• 上号了

艾欧尼亚 · ••••#•••••
```

```text
🏁 ••••#••••• 打完了

阿狸
16/3/21
🏆 胜利
24:36
```

未及时取得战绩时只提示已结束，不猜测英雄、胜负或 KDA。离线不单独发通知。

</details>

## 快速开始

1. 在 AstrBot 插件管理中通过 `https://github.com/HITZY2002/lol-presence` 安装。手动部署请使用目录 `data/plugins/astrbot_plugin_lol_presence/`，在 AstrBot 的 Python 环境执行 `python -m pip install -r requirements.txt`，然后重载。
2. 推荐在同一台 Windows 电脑登录一个国服 LOL **观察号**。保持游戏客户端后端与聊天连接在线，`presence_provider.mode` 保持 `auto`。发送 `/lol状态` 确认连接。
3. 经成员同意，在目标群用 `/lol 绑定 游戏名#标签` 绑定并和观察号互加游戏好友。用 `/lol 我的` 和 `/lol 在线` 核对。未加好友、状态未知和离线是三种不同情况。
4. 在目标群执行 `/lol 播报 on` 或 `/lol 播报 off` 确认开关。新登记的群默认开启。仅在希望接收播报的群启用，并在 AstrBot 配置会话白名单。
5. 想生成上面的榜单和档案？打开 `archive.enabled`，接入兼容的 HTML 截图服务后重载。**渲染服务需另行部署**，详见 [档案与榜单](docs/configuration.md#战力档案与榜单)。

## 指令

`@群友` 表示在 QQ 里实际选择成员，方括号内为可选参数。若修改了 AstrBot 唤醒前缀，请相应替换示例中的 `/`。

| 群友指令 | 作用 |
| --- | --- |
| `/lol 绑定 游戏名#标签`、`/lol 解绑` | 绑定自己的游戏账号，或解除自己的绑定 |
| `/lol 自动绑定` | 尝试通过已配置的数据源解析 QQ 对应角色，实验性功能；失败时请手动绑定 |
| `/lol`、`/lol 我的`、`/lol 状态 @群友` | 查询本人或指定群友的在线、游戏与好友状态 |
| `/lol 在线`、`/lol 谁在玩`、`/lol 车队` | 分别查看本群在线列表、正在游戏的人、在线且还没开局的人 |
| `/lol 战绩 [@群友]`、`/lol 最近 10` | 默认列出 5 局，可选 1–20 局；另算近 100 场内有效样本的胜率、场均 K/D/A 与综合 KDA |
| `/lol 今日 [@群友]`、`/lol 段位 [@群友]` | 今日战绩汇总、排位段位 |
| `/lol 查分 [@群友]`、`/lol 查分 游戏名#标签` | 海斗查分，成功只回原图；别名 `海斗分`、`战绩卡`。完整 ID 可免绑定查询 |
| `/lol榜`、`/lol档案 [@群友]` | 本群战力榜、个人档案；亦可用 `/战力榜`、`/战力档案`。个人档案也支持绑定名 |
| `/lol状态`、`/lol状态 文字` | **不带空格**查观察号健康；与 `/lol 状态 @群友` 不同 |
| `/lol 帮助`、`/lol help` | 查看群内帮助 |

| 管理指令 | 权限与作用 |
| --- | --- |
| `/lol 绑定 @群友 游戏名#标签` | 群管理员或机器人管理员为成员代绑 |
| `/lol 播报 on`、`/lol 播报 off` | 群管理员或机器人管理员切换本群总开关 |
| `/lol 上线播报 on`、`/lol 开局播报 on`、`/lol 结算播报 on` | 同上，分项切换；将 `on` 换成 `off` 可关闭，亦支持「开 / 关」 |
| `/lol榜 刷新` | 群管理员或机器人管理员强制重新收集战绩 |
| `/lol 查分 登录 [账号序号]` | 仅机器人管理员，打开观察机上的专用 Hexdata 登录窗口 |

## 数据与隐私

- **在线不是定时点名。** 主要依赖观察号的客户端好友状态，默认每 5 分钟对账。初始快照和重连不会逐一播报已在线成员；同一玩家在同一群的上线提醒默认冷却 30 分钟。开局、结算分别按对局去重。
- **绑定不等于好友，也不等于只向一个群分享。** 绑定按 QQ 和游戏账号保存，群内列表与榜单按群成员筛选；主动提醒会发往已登记且开启相应播报的群。多群部署前请逐群确认开关，并征得成员同意。
- **榜单是群内相对分，不是官方段位。** 默认权重：海斗分 32%、胜率 26%、KDA 22%、场均助攻 20%。数据不足时按有效样本展示；沿用旧数据时标注缓存。
- **出图需可信服务。** HTML 可能包含群昵称、头像链接、游戏 ID 和战绩。档案可用视觉模型读取海斗原卡；不希望发送给模型时关闭 `archive.hexdata_read`。不公开数据库、登录凭据、浏览器资料或原始卡片。

## 开发与维护

[进阶配置](docs/configuration.md) · [配置字段](_conf_schema.json) · [数据源调研](docs/research.md) · [AI 娘素材说明](assets/ai_mascots/README.md)

```bash
python -m pip install -r requirements.txt pytest pytest-asyncio ruff
ruff check .
python -m pytest tests/ -q
# 可选：仅使用虚构数据，离线重建本页展示图
python -m playwright install chromium
python scripts/preview_readme.py
```

[公开预览脚本](scripts/preview_readme.py) 复用绑定回复函数和实际模板，不读取本机绑定或缓存。私有验收脚本 `preview_rank_themes.py` 使用真实缓存，**其输出不可提交**。

本项目与 Riot Games、腾讯及 AstrBot 无官方隶属关系。客户端交互思路参考 [LeagueAkari](https://github.com/LeagueAkari/LeagueAkari)。代码采用 [MIT 许可证](LICENSE)，第三方服务与素材遵循各自的使用条件。
