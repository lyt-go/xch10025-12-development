"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

样本检测转交路由（/api/sample-transfer/...）必须先于通用资源路由注册：
通用路由的 GET /api/{module}/{entry_id} 是两段式动态路径，会抢先匹配
/api/sample-transfer/state 等专用子路径。
"""
from __future__ import annotations

from app.routers import sample_transfer, resource, cross_module

ROUTERS = [sample_transfer, resource, cross_module]
