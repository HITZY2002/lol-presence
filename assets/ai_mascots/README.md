# AI 娘化看板娘素材目录

`ai_moe` 主题会优先加载本目录下的角色立绘（PNG/JPG/WebP，建议透明背景、>100x100）：

| 文件 | 角色 |
|---|---|
| `gpt_dragon.png` | 龙娘 GPT（ChatGPT 娘化，翠绿龙角） |
| `gemini_hakimi.png` | 哈基米 Gemini（星空蓝紫猫娘） |
| `deepseek_whale.png` | 大肥鱼 DeepSeek（蓝鲸鱼娘） |
| `claude_poet.png` | 小克 Claude（陶土橙文艺少女） |
| `doubao_worker.png` | 豆包 / 外包苦力 Qwen（打工牛马） |

**当前仓库不包含任何第三方二创图片**（版权归属原作者，未取得授权不随代码分发）。
目录为空时 `ai_moe` 会自动使用 `archive/rank_view.py` 里为该角色定制的
高精度内联 SVG 徽章（龙角+六瓣星轮、星空猫耳+四角星、胖鲸鱼+浪花、羽毛笔+星芒、
警告头带+委屜打工人），不会出现裂图或空框。

如需启用真实立绘：把授权允许的图片按上表命名放入本目录即可，无需改代码；
`/lol榜 ai_moe` 预览或批量脚本会记录每个档位命中 `local` 还是 `svg`。
