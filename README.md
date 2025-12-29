# GitLab 年度数据可视化报告 (GitLab Annual Report)

这是一个基于 Python 和 Streamlit 的本地可视化工具，用于生成 GitLab 用户的年度开发活动报告。通过调用 GitLab REST API，它能够统计并展示你的代码提交、Merge Request、代码行数增删以及活跃时间分布等关键指标。

## ✨ 核心功能

- **📊 关键指标概览**：代码新增/删除行数、总提交次数、活跃天数。
- **⏰ 活跃时间分布**：按小时统计提交频率，展示你的每日活跃时段（已校准为北京时间）。
- **🔀 MR 与协作数据**：创建的 MR 数、参与评审数、收到的评论数及 MR 平均合并耗时。
- **📝 代码行数统计**：智能过滤非代码文件（如 .json, .yaml, .md），仅统计主流编程语言（Python, Go, Java, JS 等）的真实代码变更。
- **🚀 本地缓存**：自动缓存年度数据至本地 JSON 文件，避免重复拉取，提升再次打开时的加载速度。

## 🛠️ 技术栈

- **Python 3.8+**
- **Streamlit**：构建交互式 Web 界面
- **Plotly**：生成交互式图表
- **GitLab REST API v4**：数据源

## 🚀 快速开始

### 1. 环境准备

确保你已安装 Python 3.8 或更高版本。

```bash
# 克隆或下载本项目
git clone https://github.com/your-username/gitlab-annual-report.git
cd gitlab-annual-report

# 创建虚拟环境（推荐）
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt
```

> **注意**：若尚未生成 `requirements.txt`，可直接安装：
> `pip install streamlit requests plotly`

### 2. 运行应用

```bash
streamlit run main.py
```

启动后，浏览器会自动打开 `http://localhost:8501`。

### 3. 生成报告

首次运行时，请在左侧侧边栏填写配置信息：

- **GitLab 域名**：例如 `https://gitlab.example.com`（若是 GitLab.com 则填 `https://gitlab.com`）
- **用户 ID**：你的 GitLab 数字 User ID（可通过 API `/user` 或个人设置页面获取）
- **私人访问令牌 (Token)**：
  - 在 GitLab 点击头像 -> Preferences -> Access Tokens
  - 创建一个新 Token，勾选 `read_api` 权限
  - 复制并填入
- **年份**：选择要分析的年份（如 2024）

点击 **“生成报告”** 即可开始分析。

## 📂 项目结构

```
.
├── main.py             # 程序入口
├── ui.py               # Streamlit 界面渲染与图表逻辑
├── api_client.py       # GitLab API 客户端封装
├── data_processor.py   # 数据处理、Diff 解析与指标计算
├── cache_utils.py      # 本地 JSON 缓存管理
└── .cache/             # 存放生成的年度数据缓存文件
```

## ⚠️ 注意事项

- **统计准确性**：代码行数统计依赖于 commit 的 author 匹配。如果你的 git 配置（user.name / user.email）与 GitLab 账号信息不一致，可能会导致部分提交未被统计。
- **网络与限流**：工具内置了自动重试机制以应对 API 限流（429 Too Many Requests），但在数据量极大时仍可能需要较长等待时间。
- **隐私安全**：所有数据仅在本地运行和存储，不会上传至任何第三方服务器。Token 仅用于当前会话的 API 请求。

## 📄 License

MIT License
