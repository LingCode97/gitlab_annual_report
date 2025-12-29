# -*- coding: utf-8 -*-
"""
Streamlit UI 渲染模块：
- 配置表单（域名、用户 ID、令牌、年份）
- 年度报告仪表盘展示与图表
- 使用 st.cache_data + 本地 JSON 缓存提速
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import streamlit as st
import plotly.express as px

from api_client import GitLabClient
from data_processor import (
    accumulate_commit_lines,
    aggregate_activity,
    summarize_mr_and_comments,
    distinct_project_ids_from_activity,
)
from cache_utils import load_year_cache, save_year_cache


def _year_range(year: int) -> Tuple[str, str]:
    """
    计算年度的起止 ISO 8601 时间（UTC）
    """
    start = datetime(year, 1, 1, tzinfo=timezone.utc).isoformat()
    end = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc).isoformat()
    return start, end


@st.cache_data(show_spinner=False)
def _cached_fetch(
    host: str, user_id: int, token: str, year: int
) -> Dict[str, Any]:
    """
    通过缓存包装的数据抓取：
    - 先尝试读取本地 JSON 缓存
    - 若无则调用 API 拉取并计算，随后写入本地缓存
    返回：已计算好的年度报告数据字典
    """
    local = load_year_cache(host, user_id, year)
    if local is not None:
        return local

    client = GitLabClient(host, token)
    # 令牌快速验证（可捕获 401）
    client.get_current_user()
    user = client.get_user(user_id)
    author_name = user.get("name") or user.get("username")
    author_email = user.get("public_email")

    since_iso, until_iso = _year_range(year)

    # 用户可能参与的项目（粗集），用于减少遍历范围
    projects = client.get_contributed_projects(user_id)
    project_ids = [p["id"] for p in projects if isinstance(p.get("id"), int)]

    # 拉取各项目中的用户提交（按 author/author_email 过滤）
    commits_by_project: Dict[int, List[Dict[str, Any]]] = {}
    for pid in project_ids:
        commits = client.list_commits(
            project_id=pid,
            since_iso=since_iso,
            until_iso=until_iso,
            author=author_name,
            author_email=author_email,
        )
        if commits:
            commits_by_project[pid] = commits

    # 累计新增/删除行与提交次数
    total_added = 0
    total_deleted = 0
    total_commits = 0
    for pid, commits in commits_by_project.items():
        a, d, c = accumulate_commit_lines(client, pid, commits)
        total_added += a
        total_deleted += d
        total_commits += c

    # 事件（用于活跃天数、评论、评审）
    events = client.list_user_events(user_id, since_iso, until_iso)

    # 活跃天数与小时分布
    all_commits_flat = [c for lst in commits_by_project.values() for c in lst]
    active_days, hour_hist = aggregate_activity(all_commits_flat, events)

    # MR 与评论
    mr_stats = summarize_mr_and_comments(client, user_id, since_iso, until_iso)

    # 参与项目数
    authored_mrs = client.list_merge_requests(
        author_id=user_id, created_after=since_iso, created_before=until_iso, scope="all"
    )
    project_participation = distinct_project_ids_from_activity(commits_by_project, events, authored_mrs)

    result = {
        "user": {"id": user_id, "name": author_name, "email": author_email},
        "year": year,
        "total_added_lines": total_added,
        "total_deleted_lines": total_deleted,
        "total_commits": total_commits,
        "active_days": active_days,
        "hour_histogram": hour_hist,
        "mr": mr_stats,
        "comments_total": mr_stats["comments_total"],
        "project_participation": project_participation,
    }

    save_year_cache(host, user_id, year, result)
    return result


def _form() -> Tuple[str, int, str, int]:
    """
    渲染配置表单，返回（host, user_id, token, year）
    """
    st.sidebar.header("配置")
    with st.sidebar.form("config_form", clear_on_submit=False):
        host = st.text_input(
            "GitLab 域名",
            value="https://gitlab.example.com",
            help="例如：https://gitlab.example.com",
        )
        user_id = st.number_input("用户 ID", min_value=1, step=1)
        token = st.text_input("私人访问令牌（read_api）", type="password")
        year = st.number_input("年份", min_value=2000, max_value=2100, value=datetime.now().year, step=1)
        submitted = st.form_submit_button("生成报告")
    return host.strip(), int(user_id or 0), token.strip(), int(year), submitted


def _metric_card(title: str, value: Any, color: str = "blue"):
    """
    渲染简易指标卡片
    """
    st.markdown(
        f"""
        <div style="padding:14px;border-radius:8px;background-color:#f7f9fc;border-left:6px solid {color};">
            <div style="font-size:14px;color:#555;">{title}</div>
            <div style="font-size:24px;font-weight:700;color:#222;">{value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_app():
    """
    页面主渲染逻辑：
    - 左侧配置表单（首次运行）
    - 提交后拉取数据并展示年度仪表盘
    """
    st.title("📊 GitLab 年度数据可视化报告")
    st.caption("基于 GitLab REST API v4，统计个人年度开发活动并生成可视化仪表盘")

    host, user_id, token, year, submitted = _form()
    if not submitted:
        st.info("请在左侧填写配置并点击“生成报告”。")
        return

    if not host or not user_id or not token or not year:
        st.error("配置不完整：请填写域名、用户 ID、令牌与年份。")
        return

    with st.spinner("正在拉取数据并生成报告..."):
        try:
            data = _cached_fetch(host, user_id, token, year)
        except PermissionError as e:
            st.error(f"认证失败：{e}")
            return
        except Exception as e:
            st.error(f"生成报告失败：{e}")
            return

    # 顶部关键指标
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        _metric_card("代码新增行数", data["total_added_lines"], "#3b82f6")
    with col2:
        _metric_card("代码删除行数", data["total_deleted_lines"], "#ef4444")
    with col3:
        _metric_card("总提交次数", data["total_commits"], "#0ea5e9")
    with col4:
        _metric_card("活跃天数", data["active_days"], "#22c55e")

    # 活跃时间段（小时分布）
    st.subheader("⏰ 活跃时间段（按小时）")
    hour_hist = data["hour_histogram"]
    
    # 兼容 JSON 加载后的字符串键与实时计算的整数键
    def get_hist_val(h):
        return hour_hist.get(h, 0) or hour_hist.get(str(h), 0)

    hours = list(range(24))
    values = [get_hist_val(h) for h in hours]
    fig = px.bar(x=hours, y=values, labels={"x": "小时", "y": "提交次数"}, color=values, color_continuous_scale="Blues")
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)

    # MR 相关数据
    st.subheader("🔀 Merge Request 指标")
    mr = data["mr"]
    colm1, colm2, colm3, colm4 = st.columns(4)
    with colm1:
        _metric_card("创建的 MR 数量", mr["created_mr_count"], "#8b5cf6")
    with colm2:
        _metric_card("参与评审的 MR 数量", mr["reviewed_mr_count"], "#f59e0b")
    with colm3:
        _metric_card("收到的评论数量", mr["received_comments_count"], "#10b981")
    with colm4:
        avg_merge = mr["mr_avg_merge_hours"]
        _metric_card("MR 平均合并时间（小时）", f"{avg_merge:.2f}" if avg_merge is not None else "—", "#6366f1")

    # 评论总数与项目参与数量
    st.subheader("💬 评论与项目参与")
    colp1, colp2 = st.columns(2)
    with colp1:
        _metric_card("评论总数（Issues/MRs）", data["comments_total"], "#334155")
    with colp2:
        _metric_card("项目参与数量", data["project_participation"], "#475569")

    # 底部说明
    st.divider()
    st.caption(
        "说明：行数统计基于提交的文件级 Diff，过滤常见源代码文件类型；评论与评审统计来自用户事件与 MR Notes。"
    )

