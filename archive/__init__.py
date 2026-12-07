"""LOL 战力档案：主插件的可选内置模块。

移植自独立插件 ``astrbot_plugin_lol_archive``，不重复实现客户端发现与
数据库读取：数据全部经由宿主注入的 ``host`` 取得（约定见
``archive.service`` 模块 docstring），这里只保留统计 / 分档 / 渲染逻辑。

典型用法::

    from .archive import ArchiveService

    archive = ArchiveService(host)
    players = await archive.players()
    path = await archive.render_rank(players, group_name="本群")
"""

from __future__ import annotations

from .service import ArchiveService

__all__ = ["ArchiveService"]
