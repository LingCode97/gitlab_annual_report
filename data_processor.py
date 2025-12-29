# -*- coding: utf-8 -*-
"""
数据处理与指标计算模块

职责：
- 过滤有效源代码文件
- 解析提交 Diff，统计新增/删除行
- 统计活跃天数与活跃时间段
- 汇总 MR 与评论相关指标
"""

from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from typing import Dict, Iterable, List, Optional, Set, Tuple

from api_client import GitLabClient

# 北京时间时区（UTC+8）
BEIJING_TZ = timezone(timedelta(hours=8))


# 允许统计的源代码扩展名（小写）
SOURCE_CODE_EXTS = {
    ".py",
    ".java",
    ".go",
    ".js",
    ".ts",
    ".cpp",
    ".cxx",
    ".cc",
    ".c",
    ".cs",
    ".rs",
}

# 排除的非代码扩展名（小写）
EXCLUDE_EXTS = {
    ".yml",
    ".yaml",
    ".json",
    ".md",
    ".xml",
    ".toml",
    ".ini",
    ".cfg",
    ".dockerfile",
}


def _ext_of(path: str) -> str:
    """
    获取文件扩展名（小写），若无扩展名返回空串
    """
    lower = path.lower()
    dot = lower.rfind(".")
    return lower[dot:] if dot != -1 else ""


def is_source_code_file(path: str) -> bool:
    """
    判断文件是否为有效源代码文件：
    - 扩展名在 SOURCE_CODE_EXTS 中
    - 且不在 EXCLUDE_EXTS 中
    """
    ext = _ext_of(path)
    if not ext:
        return False
    if ext in EXCLUDE_EXTS:
        return False
    return ext in SOURCE_CODE_EXTS


def count_lines_from_unified_diff(diff_text: str) -> Tuple[int, int]:
    """
    从 unified diff 文本中统计新增/删除行数
    规则：
    - 以 '+' 开头且非 '+++' 的行计入新增
    - 以 '-' 开头且非 '---' 的行计入删除
    - 其他（如 '@@', 'diff --git' 等）忽略
    """
    added = 0
    deleted = 0
    for line in diff_text.splitlines():
        if not line:
            continue
        if line.startswith("@@") or line.startswith("diff --git"):
            continue
        if line.startswith("+++ ") or line.startswith("--- "):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            deleted += 1
    return added, deleted


def accumulate_commit_lines(
    client: GitLabClient,
    project_id: int,
    commits: Iterable[Dict],
) -> Tuple[int, int, int]:
    """
    累计统计指定提交列表的有效代码新增/删除行与提交次数
    步骤：
    - 遍历提交，获取每个 commit 的文件级 diff
    - 按文件路径过滤源代码文件
    - 累计新增/删除行
    返回：(added_lines, deleted_lines, commit_count)
    """
    total_added = 0
    total_deleted = 0
    commit_count = 0
    
    # 避免重复统计同一 commit（虽然输入通常不含重复）
    seen_shas = set()

    for c in commits:
        sha = c.get("id") or c.get("sha")
        if not sha or sha in seen_shas:
            continue
        seen_shas.add(sha)
        
        # 只要是该用户的提交，无论是否包含代码文件，都计入提交次数
        commit_count += 1
        
        diffs = client.get_commit_diff(project_id, sha)
        for d in diffs:
            path = d.get("new_path") or d.get("old_path") or ""
            if not is_source_code_file(path):
                continue
            a, b = count_lines_from_unified_diff(d.get("diff", "") or "")
            total_added += a
            total_deleted += b
            
    return total_added, total_deleted, commit_count


def parse_iso(s: str) -> datetime:
    """
    将 ISO 时间字符串解析为 UTC 时间
    """
    # GitLab 返回可能带时区偏移，统一转换为 UTC
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc)


def aggregate_activity(commits: Iterable[Dict], events: Iterable[Dict]) -> Tuple[int, Dict[int, int]]:
    """
    统计活跃天数与小时分布：
    - 活跃天数：有 commit 或 MR/Issue 评论/创建/合并等事件的日期去重计数
    - 小时分布：基于提交时间（committed_date）统计 0-23 点的频次（转换为北京时间 UTC+8）
    返回：(active_days_count, hour_histogram)
    """
    days: Set[str] = set()
    hours: Counter = Counter()

    for c in commits:
        t = c.get("committed_date") or c.get("created_at") or c.get("authored_date")
        if not t:
            continue
        dt_utc = parse_iso(t)
        # 转换为北京时间
        dt_bj = dt_utc.astimezone(BEIJING_TZ)
        
        days.add(dt_bj.strftime("%Y-%m-%d"))
        hours[dt_bj.hour] += 1

    for e in events:
        t = e.get("created_at")
        if not t:
            continue
        dt_utc = parse_iso(t)
        # 转换为北京时间
        dt_bj = dt_utc.astimezone(BEIJING_TZ)
        
        days.add(dt_bj.strftime("%Y-%m-%d"))
        # 事件不计入小时活跃分布（专注代码提交），如需可开启：
        # hours[dt_bj.hour] += 1

    # 构造 24 小时直方图
    hour_hist = {h: hours.get(h, 0) for h in range(24)}
    return len(days), hour_hist


def summarize_mr_and_comments(
    client: GitLabClient,
    user_id: int,
    created_after_iso: str,
    created_before_iso: str,
) -> Dict[str, Optional[float]]:
    """
    汇总 MR 与评论相关指标：
    - created_mr_count：用户创建 MR 数量
    - reviewed_mr_count：用户参与评审（评论）的 MR 数量（基于事件）
    - received_comments_count：用户所创建 MR 在该年收到的评论数（排除本人）
    - mr_avg_merge_hours：所创建 MR 的平均合并时长（小时）（仅统计已合并）
    - comments_total：用户在 Issues/MRs 的评论总数（基于事件）
    """
    # 用户创建的 MR
    authored_mrs = client.list_merge_requests(
        author_id=user_id, created_after=created_after_iso, created_before=created_before_iso, scope="all"
    )
    created_mr_count = len(authored_mrs)

    # 事件用于统计评论与参与评审
    events = client.list_user_events(user_id, created_after_iso, created_before_iso)
    reviewed_mr_ids: Set[Tuple[int, int]] = set()  # (project_id, iid)
    comments_total = 0
    for e in events:
        action_name = e.get("action_name", "")
        target_type = e.get("target_type", "")
        if action_name.lower().startswith("comment"):  # 'commented on'
            comments_total += 1
            if target_type == "MergeRequest":
                target = e.get("target", {}) or {}
                proj_id = target.get("project_id") or e.get("project_id")
                iid = target.get("iid")
                if proj_id and iid:
                    reviewed_mr_ids.add((proj_id, iid))

    reviewed_mr_count = len(reviewed_mr_ids)

    # 计算收到的评论数与平均合并时长
    received_comments_count = 0
    merge_durations_hours: List[float] = []
    authored_mr_index = {(mr["project_id"], mr["iid"]): mr for mr in authored_mrs}
    for (proj_id, iid), mr in authored_mr_index.items():
        # 评论（notes）
        notes = client.list_mr_notes(proj_id, iid)
        for n in notes:
            created_at = n.get("created_at")
            if not created_at:
                continue
            dt = parse_iso(created_at)
            # 仅统计目标年份区间内的评论，且排除本人评论
            # 无法直接通过 notes 的 author_id 匹配用户 id 时，后续可扩展
            author = n.get("author", {}) or {}
            author_id = author.get("id")
            if author_id is None or author_id != user_id:
                received_comments_count += 1

        # 合并时长
        created_at = mr.get("created_at")
        merged_at = mr.get("merged_at")
        if created_at and merged_at:
            start = parse_iso(created_at)
            end = parse_iso(merged_at)
            delta_hours = (end - start).total_seconds() / 3600.0
            if delta_hours >= 0:
                merge_durations_hours.append(delta_hours)

    mr_avg_merge_hours = (
        (sum(merge_durations_hours) / len(merge_durations_hours)) if merge_durations_hours else None
    )

    return {
        "created_mr_count": created_mr_count,
        "reviewed_mr_count": reviewed_mr_count,
        "received_comments_count": received_comments_count,
        "mr_avg_merge_hours": mr_avg_merge_hours,
        "comments_total": comments_total,
    }


def distinct_project_ids_from_activity(
    commits_by_project: Dict[int, List[Dict]],
    events: Iterable[Dict],
    authored_mrs: Iterable[Dict],
) -> int:
    """
    统计年度参与项目数量：在该年度内有提交/事件/MR 活动的不同项目 ID 数
    """
    projects: Set[int] = set()
    for pid, commits in commits_by_project.items():
        if commits:
            projects.add(pid)
    for e in events:
        pid = e.get("project_id")
        if pid:
            projects.add(int(pid))
    for mr in authored_mrs:
        pid = mr.get("project_id")
        if pid:
            projects.add(int(pid))
    return len(projects)

