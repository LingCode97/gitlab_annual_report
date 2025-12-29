#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
GitLab 年度数据可视化报告工具（Streamlit 版）

运行方式：
- 推荐：`streamlit run main.py`（自动打开浏览器）
- 亦可：`python3 main.py`（将自动调用 Streamlit）
"""

import os
import sys
import subprocess

import streamlit as st

from ui import render_app


def _ensure_page_config():
    """
    设置页面基础配置（标题、布局与图标）
    """
    st.set_page_config(
        page_title="GitLab 年度报告",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )


def main():
    """
    Streamlit 应用入口函数：
    - 初始化页面配置
    - 渲染应用（配置表单 + 年度报告仪表盘）
    """
    _ensure_page_config()
    render_app()


if __name__ == "__main__":
    # 允许通过 `python3 main.py` 启动，自动调用 `streamlit run`
    if os.environ.get("STREAMLIT_EXECUTION_FLAG") == "1":
        # 已在 Streamlit 进程中，正常渲染
        main()
    else:
        # 非 Streamlit 进程，转为调用 CLI，自动打开浏览器
        os.environ["STREAMLIT_EXECUTION_FLAG"] = "1"
        subprocess.run([sys.executable, "-m", "streamlit", "run", __file__], check=False)

