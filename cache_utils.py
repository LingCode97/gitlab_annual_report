# -*- coding: utf-8 -*-
"""
简易本地缓存工具：
- 将年度报告数据缓存至本地 JSON 文件
- 避免重复请求同一年度数据
"""

import json
import os
from typing import Any, Dict, Optional

# 数据结构版本号：当计算逻辑变更（如时区修复）时升级此版本，使旧缓存失效
DATA_VERSION = 2


def _cache_dir() -> str:
    """
    返回缓存目录路径（当前项目下的 .cache）
    """
    d = os.path.join(os.getcwd(), ".cache")
    os.makedirs(d, exist_ok=True)
    return d


def _cache_file(host: str, user_id: int, year: int) -> str:
    """
    构造年度缓存文件路径
    """
    safe_host = host.replace("://", "_").replace("/", "_")
    return os.path.join(_cache_dir(), f"gitlab_report_{safe_host}_{user_id}_{year}.json")


def load_year_cache(host: str, user_id: int, year: int) -> Optional[Dict[str, Any]]:
    """
    读取年度缓存 JSON，如不存在或版本不匹配返回 None
    """
    path = _cache_file(host, user_id, year)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            # 检查版本号，若不匹配（或旧缓存无版本号）则丢弃
            if data.get("_version") != DATA_VERSION:
                return None
            return data
    except Exception:
        return None


def save_year_cache(host: str, user_id: int, year: int, data: Dict[str, Any]) -> None:
    """
    保存年度缓存 JSON，注入版本号
    """
    path = _cache_file(host, user_id, year)
    try:
        # 注入当前版本号
        data["_version"] = DATA_VERSION
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

