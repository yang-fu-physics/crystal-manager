# 💎 晶体材料样品管理系统 (Crystal Material Sample Management System)

[English](README.md)

面向晶体生长实验的自托管 Web 应用，集中管理样品记录、实验附件、体系研究记录以及 AI 辅助工作流。

## 核心特性

- **样品管理与多级分类** — 记录样品编号、目标/实际产物、生长方法、测量标记、元素摩尔比与称量质量、烧制进度（按配置时区自动跟踪状态），并支持「材料体系 + 可选母体化合物 + 三态掺杂 + 自定义标签」侧栏联动筛选与重命名/合并管理。
- **体系研究记录** — 每个材料体系共享一份 Markdown + KaTeX 文档，支持 `[[样品编号]]` 双向跳转、分栏同步滚动、版本历史对比恢复以及独立 SQLite 插图。
- **AI 助手与外部 Agent 接入** — 内置支持工具调用与读图的聊天助手（逐卡人工确认 + 30 分钟撤销）；支持独立 `READ_ONLY_API_TOKEN` 与 `READ_WRITE_API_TOKEN`（`POST /api/proposals` 集中至置顶审核会话），并附带独立的[外部 Agent Skill](skills/crystal-manager/SKILL.md)。
- **附件、EDX 识别与多语言导出** — 支持照片、XRD、EDX（视觉模型自动识别成分）及原始数据/其他附件的原文件名上传下载；支持中英文结果/生长流程手动翻译，以及按语言导出 Word (`.docx`)、防公式注入 CSV 与 PPTX。
- **Microsoft To Do 与双语响应式界面** — 同步烧制结束时间至微软 To Do 实现跨端提醒，支持独立时区配置、中英文动态切换以及手机/全屏浏览布局。
- **安全加固、生产入口与自动备份** — 启动凭据校验、12 小时会话与 CSRF 防护、仅限安全栅格图内联预览、单进程 Waitress 生产模式，以及带命令行预览与校验的完整 + 增量自动备份。

## 界面展示

以下截图来自本地运行的应用，使用的均为演示数据。

### 样品总览

![样品总览：六个演示样品及其状态标记、测量标签](docs/screenshots/sample-overview-zh.jpg)

### 元素比例与质量计算

![元素质量计算：Fe、Se 的摩尔比、摩尔质量和称量质量](docs/screenshots/mass-calculation-zh.jpg)

### AI 助手与操作确认

![桌面右侧 AI 助手及烧制时间修改前后的确认卡](docs/screenshots/ai-assistant-desktop.jpg)

[查看手机布局](docs/screenshots/ai-assistant-mobile.jpg)。

## 快速开始

### 1. 安装依赖

Crystal Manager 要求 **Python 3.11 及以上**和 **Pillow 13.0.0 及以上**。如果旧版使用 Python 3.10 或更早版本，请先[新建虚拟环境并验证，再切换服务](docs/deployment.md#升级现有服务)。

```bash
python -m pip install -r requirements.txt
```

### 2. 创建配置文件

复制配置模板为私有 `config.py`（切勿提交 `config.py`）：

```bash
cp config.py.example config.py
```

设置高强度专用 `LOGIN_PASSWORD`，并用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 一次性生成并持久保存 `SECRET_KEY`。启动时拒绝空值或示例值密码，以及少于 32 字符或与 `LOGIN_PASSWORD`、API 令牌、外部客户端密钥复用的 `SECRET_KEY`。轮换 `SECRET_KEY` 会使现有登录、待确认方案和撤销凭据失效。完整配置项（AI 接口、外部 Bearer 令牌、`SESSION_COOKIE_SECURE`、`TRUSTED_PROXY`、备份参数等）见 [`config.py.example`](config.py.example)。

```python
LOGIN_PASSWORD = ""       # 专用登录密码
SECRET_KEY = ""           # 独立随机签名密钥（>= 32 字符）
APP_HOST = "127.0.0.1"    # 默认监听回环地址，推荐置于 HTTPS 反代后
APP_PORT = 5000
TIMEZONE_OFFSET_HOURS = 8
```

### 3. 启动服务

```bash
# 本地开发（debug 与自动重载默认关闭）
python app.py

# 生产模式（单进程 Waitress + 备份调度器，配合 HTTPS 反代使用）
python app.py --production
```

访问 `http://127.0.0.1:5000` 并输入密码登录。升级或正式部署前请先阅读[生产部署与备份说明](docs/deployment.md)。

## 详细文档

| 文档 | 内容说明 |
|------|----------|
| [功能细则与 API 参考](docs/reference.md) | 多级分类与母体管理、自动烧制状态、附件与 EDX 识别、多语言导出规则、体系研究记录细则、称量公式与主要 HTTP API 参考 |
| [AI 助手与外部 API](docs/ai-assistant.md) | 网页内置助手（`ai_skills/sample-management.md`）、确认/撤销机制、外部只读/读写令牌与置顶审核收件箱 |
| [外部 Agent Skill](skills/crystal-manager/SKILL.md) | 面向 Codex、Claude Code、Antigravity 的独立 Skill、接口限制、脱敏示例与零依赖 Python CLI |
| [生产部署与升级](docs/deployment.md) | Waitress 生产模式、HTTPS 反代与 `TRUSTED_PROXY`、文件权限、锁文件与依赖升级检查 |
| [备份与恢复手册](docs/backup-and-restore.md) | 完整 + 增量备份机制、保留策略、`restore_backup.py` 命令行工具、SHA-256 校验与迁移说明 |

## 技术栈

| 组件 | 技术 |
|------|------|
| 后端 | Python 3.11+ / Flask / Waitress / Pillow / python-docx / python-pptx |
| 数据库 | SQLite |
| 前端 | HTML / CSS / 原生 JavaScript / 内置离线 markdown-it + KaTeX |
| AI 与视觉 | OpenAI 兼容 API（GPT-4o / Gemini 等） |

## 项目结构

```text
crystal-manager/
├── app.py, models.py          # Flask 主应用、Waitress 入口、SQLite 表结构与查询
├── ai_chat.py, chat_history.py # 内置 AI 助手与置顶外部审核收件箱
├── family_notes.py            # 体系研究记录、版本历史与独立插图
├── todo_integration.py        # Microsoft To Do OAuth 授权与烧制提醒同步
├── backup.py, restore_backup.py # 完整/增量备份调度器与命令行恢复工具
├── config.py.example          # 配置文件模板（复制为 config.py 使用）
├── ai_skills/                 # 网页内置 AI 助手操作技能
├── skills/crystal-manager/    # 外部 AI Agent 独立 Skill 与 Python CLI
├── docs/                      # 功能与 API 参考、AI 指南、部署与备份手册
├── templates/, static/        # 页面模板、样式表、前端脚本与内置依赖库
└── tests/                     # 后端 pytest 与前端 workflow.test.cjs 测试
```

## 运行测试

```bash
# 后端自动化测试（在仓库根目录运行；使用隔离临时库与模拟 AI/OAuth）
python -m pip install -r requirements-dev.txt
python -m pytest

# 前端工作流测试（需 Node.js 与 jsdom）
node --test tests/workflow.test.cjs
```
