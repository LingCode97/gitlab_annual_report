# -*- coding: utf-8 -*-
"""
GitLab API 客户端封装（REST v4）

功能：
- 统一处理认证与请求
- 提供分页工具与常用端点方法
- 基本的错误与限流重试处理
"""

import time
from typing import Any, Dict, Iterable, List, Optional

import requests


class GitLabClient:
    """
    GitLab REST v4 客户端
    - 使用 PRIVATE-TOKEN 进行认证
    - 提供常用 API 封装方法
    """

    def __init__(self, base_url: str, token: str):
        """
        初始化客户端
        参数：
        - base_url: GitLab 域名（例如：https://gitlab.example.com）
        - token: 个人访问令牌（需具备 read_api 权限）
        """
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"PRIVATE-TOKEN": token})
        # 统一超时时间，避免网络阻塞
        self.timeout = 30

    def _handle_response(self, resp: requests.Response) -> Any:
        """
        统一处理响应：
        - 2xx：返回 JSON
        - 401：令牌无效
        - 429：限流，抛出专用异常以便上层重试
        - 其他：抛出异常，包含状态码与错误信息
        """
        if resp.status_code == 401:
            raise PermissionError("认证失败：令牌无效或权限不足")
        if resp.status_code == 429:
            raise RuntimeError("API 限流：请稍后重试")
        if 200 <= resp.status_code < 300:
            try:
                return resp.json()
            except Exception:
                return resp.text
        raise RuntimeError(f"请求失败：HTTP {resp.status_code}，内容：{resp.text}")

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """
        发送 GET 请求，带基础错误处理与限流退避
        """
        url = f"{self.base_url}/api/v4{path}"
        backoff = 1.0
        for attempt in range(5):
            try:
                resp = self.session.get(url, params=params or {}, timeout=self.timeout)
                return self._handle_response(resp)
            except RuntimeError as e:
                msg = str(e)
                if "限流" in msg and attempt < 4:
                    time.sleep(backoff)
                    backoff *= 2
                    continue
                raise

    def _get_paginated(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        per_page: int = 100,
        max_pages: int = 100,
    ) -> Iterable[Dict[str, Any]]:
        """
        分页拉取工具：
        - 通过 `page` + `per_page` 迭代所有结果
        - 默认最多 100 页，避免无限抓取
        """
        page = 1
        while page <= max_pages:
            q = dict(params or {})
            q.update({"page": page, "per_page": per_page})
            batch = self._get(path, q)
            if not isinstance(batch, list) or not batch:
                break
            for item in batch:
                yield item
            page += 1

    # ============== 基础信息与校验 ==============
    def get_current_user(self) -> Dict[str, Any]:
        """
        获取当前令牌对应用户，用于令牌校验与辅助信息（如 public_email）
        端点：GET /user
        """
        return self._get("/user")

    def get_user(self, user_id: int) -> Dict[str, Any]:
        """
        获取用户信息
        端点：GET /users/{id}
        """
        return self._get(f"/users/{user_id}")

    # ============== 项目与事件 ==============
    def get_contributed_projects(self, user_id: int) -> List[Dict[str, Any]]:
        """
        获取用户参与过的项目列表
        端点：GET /users/{id}/contributed_projects
        说明：该列表不区分年份，上层需结合年份过滤实际活动项目
        """
        items = list(self._get_paginated(f"/users/{user_id}/contributed_projects"))
        return items

    def list_user_events(
        self, user_id: int, since_iso: str, until_iso: str
    ) -> List[Dict[str, Any]]:
        """
        获取用户在指定时间范围的事件流（含 push、comment、merge 等）
        端点：GET /users/{id}/events?from=&to=
        """
        params = {"from": since_iso, "to": until_iso}
        items = list(self._get_paginated(f"/users/{user_id}/events", params=params))
        return items

    # ============== 提交与 Diff ==============
    def list_commits(
        self,
        project_id: int,
        since_iso: str,
        until_iso: str,
        author: Optional[str] = None,
        author_email: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        获取项目在时间范围内的提交列表，并按作者过滤
        端点：GET /projects/{id}/repository/commits
        重要：支持参数 `author`（作者名称）与 `author_email`（作者邮箱）
        """
        params: Dict[str, Any] = {"since": since_iso, "until": until_iso, "with_stats": False}
        if author:
            params["author"] = author
        if author_email:
            params["author_email"] = author_email
        items = list(self._get_paginated(f"/projects/{project_id}/repository/commits", params=params))
        return items

    def get_commit_diff(self, project_id: int, sha: str) -> List[Dict[str, Any]]:
        """
        获取指定提交的 Diff 列表
        端点：GET /projects/{id}/repository/commits/{sha}/diff
        返回：每个文件的差异，包含 new_path、old_path 与原始 diff 文本
        """
        items = self._get(f"/projects/{project_id}/repository/commits/{sha}/diff")
        return items if isinstance(items, list) else []

    # ============== MR 与评论 ==============
    def list_merge_requests(
        self,
        author_id: Optional[int] = None,
        created_after: Optional[str] = None,
        created_before: Optional[str] = None,
        scope: str = "all",
        state: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        获取全局 MR 列表（支持按作者与时间过滤）
        端点：GET /merge_requests
        常用参数：
        - author_id：作者用户 ID
        - created_after / created_before：时间范围
        - scope：默认 all
        - state：可选过滤状态（opened/merged/closed）
        """
        params: Dict[str, Any] = {"scope": scope}
        if author_id is not None:
            params["author_id"] = author_id
        if created_after is not None:
            params["created_after"] = created_after
        if created_before is not None:
            params["created_before"] = created_before
        if state is not None:
            params["state"] = state
        items = list(self._get_paginated("/merge_requests", params=params))
        return items

    def list_mr_notes(self, project_id: int, mr_iid: int) -> List[Dict[str, Any]]:
        """
        获取指定 MR 的评论（Notes）
        端点：GET /projects/{id}/merge_requests/{iid}/notes
        """
        items = list(self._get_paginated(f"/projects/{project_id}/merge_requests/{mr_iid}/notes"))
        return items

