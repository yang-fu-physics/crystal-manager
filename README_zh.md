# 💎 晶体材料样品管理系统 (Crystal Material Sample Management System)

[English](README.md)

本地 Web 应用，用于管理晶体生长实验所得样品的全部信息。

## 界面展示

以下截图来自本地运行的应用，使用的均为演示数据。

### 样品总览

全屏样品列表，集中展示样品编号、目标产物、状态标记和测量标签，并支持搜索。

![样品总览：六个演示样品及其状态标记、测量标签](docs/screenshots/sample-overview-zh.jpg)

### 元素比例与质量计算

输入元素摩尔比和参考元素质量，自动计算其余元素的称量质量。

![元素质量计算：Fe、Se 的摩尔比、摩尔质量和称量质量](docs/screenshots/mass-calculation-zh.jpg)

### AI 助手与操作确认

支持检索已保存文字、多编号精确读取与比较，并可通过支持图像输入的聊天模型解读样品已有图片或直接上传 / 粘贴到聊天框的图片。聊天图片随共享会话保存并纳入备份。支持确认后删除会话，对所有已登录设备删除该会话的聊天记录、操作卡片和聊天上传图片，保留已保存的样品及样品附件。一次为最多 10 个编号生成新建或修改方案，每个样品独立确认、取消和撤销。手机和平板通过底部浮动入口展开抽屉。

![桌面右侧 AI 助手及烧制时间修改前后的确认卡](docs/screenshots/ai-assistant-desktop.jpg)

[查看手机布局](docs/screenshots/ai-assistant-mobile.jpg)。

## 功能特性

- **AI 样品助手** — 桌面最右侧独立面板，手机和平板底部浮动抽屉。服务端保存会话，支持新建、历史切换、刷新恢复和已登录设备间续聊（共享历史）。支持查询样品、新建记录及修改生长制度、烧制时间、元素比例和称量质量。每次新建或修改都展示前后对比，必须点击“确认保存”才写入；保存后 30 分钟内可点击撤销并再次确认，恢复修改前内容或撤回新建。后续修改及附件会保护新建记录免被撤回。使用独立的 `AI_CHAT_*` 接口配置，模型需支持工具调用，并加载[样品操作技能](ai_skills/sample-management.md)。数据范围和确认规则见[使用说明](docs/ai-assistant.md)。
- **外部读写令牌** — 独立的 `READ_WRITE_API_TOKEN` 默认关闭。外部 AI 可读取样品，通过 `POST /api/proposals` 提交最多 10 个样品的方案。支持体系研究记录的版本还可单独提交一份记录方案。新提案按批次集中在置顶的「外部 AI · 修改审核」会话中，`review_url` 直接定位到本批，操作者登录网页逐卡确认后写入。详见[配置与请求示例](docs/ai-assistant.md#外部程序提交写入方案)及独立[外部 Agent Skill](skills/crystal-manager/SKILL.md)（供 Codex、Claude Code、Antigravity 等外部 AI 工具接入，内含接口限制、脱敏示例与零依赖 Python CLI，区别于网页内置助手加载的 `ai_skills/sample-management.md`）。
- **外部只读访问** — 独立的 `READ_ONLY_API_TOKEN` 允许外部 AI 或脚本检索样品、读取详情和下载 `.dat` 等样品附件原件。默认关闭，配置与调用示例见[只读接入说明](docs/ai-assistant.md#外部程序只读访问)，也可通过[外部 Agent Skill](skills/crystal-manager/SKILL.md)快速接入。
- **样品管理** — 新建、查看、编辑、删除、按状态及参数搜索样品，并支持全屏模式下的拖拽手动排序
- **样品分类** — 每个样品可选填一个母体化合物。例如 PrB₄ 和 TmB₄ 可同属 RB₄ 体系。点击「填入目标产物」才会复制目标值。复制样品时继承体系、母体和掺杂，清空标签。掺杂留空为未分类，点亮「未掺杂」才表示明确未掺杂。体系内只要有一个母体，侧栏就显示母体筛选。「未指定」可找出母体留空的样品。没有记录掺杂元素时可展开「按掺杂状态筛选」。筛选时暂停拖拽排序。
- **母体管理** — 在「材料体系管理」中点击对应体系的「管理母体」，核对名称和样品数后确认改名或合并。只影响本体系，确认期间样品范围变化时需重新核对。
- **烧制状态** — 填好开始时间和耗时后，待定或生长中的样品按系统时区自动显示为待定、生长中或生长完成。到达结束时间即显示生长完成，不代表实验成功。已手动判定成功、失败或完成的样品保持原判定。点击待定可重新按时间跟踪。列表和详情读取时计算，网页每 15 秒检查一次。
- **基本信息** — 样品编号、目标产物、实际产物、生长方法、状态（成功/失败/待定/生长中/已出炉）、专属测量标记（电学/磁性/比热）、生长流程与烧制时间记录、结果、备注。列表卡片在目标产物右侧显示方法，下方单独显示实际产物；方法输入框位于烧制时间左侧。复制样品保留方法、清空实际产物；新字段支持检索、Word/CSV/PPTX 导出及 AI 确认修改，随数据库备份。
- **快捷导航与体验** — 极速的前后样品切换、文本框高度自适应、智能避免自动滚动，及支持保留参考元素的快速复制功能
- **元素质量计算** — 直观展示当前计算环境（样品ID/产物）；输入元素摩尔比和某参考元素质量，自动计算其余元素称量质量
- **数据导出** — 支持一键导出所有样品数据至 CSV 或 PPTX 文件，也支持将单一样品报告（双语）导出为 Word (`.docx`)。总 CSV/PPTX 导出会先打开样品选择窗口，默认全选当前体系、母体和掺杂筛选结果，切换筛选时保留勾选。PPTX 首页为编号、目标样品、是否成功三列表格，后续每个样品一页，标题根据状态着色，并分别显示结果、生长流程、生长方法和实际产物区域。文件名根据样品编号、目标产物和状态智能生成。
- **实物照片与XRD** — 照片与XRD图片上传（支持拍照）、自动生成缩略图（按需加载）、点击放大预览原图、原生文件名还原下载，并根据上传自动调整测量状态。PDF 和其他非图片附件下载后可在本地打开。导出 Word 时，图片排版精确居中、留空隔开，并在 XRD 图片上方展示文件名，实物照片则自动隐藏文件名以保持报告整洁。
- **EDX 能谱分析** — 上传 EDX 谱图生成缩略图 → 调用 GPT Vision API 自动识别 INCA 表格成分，并支持 EDX 卡片的上下排序调整
- **数据与附件区** — 支持上传/下载 `.dat/.csv/.txt/.pdf` 等实验数据文件以及不限格式的其他附件，完美还原原始文件名
- **Microsoft To Do 深度集成** — 绑定微软账户，自动同步样品的烧制结束时间，实现高效的多端到期提醒
- **系统级时区配置** — 独立于部署服务器所在地的时区设置，确保前端展示与后端数据库时间无缝一致
- **双语与响应式设计** — 支持中英文 (i18n) 动态无缝切换；为手机、平板深度优化的独立排版结构和交互体验；提供全屏的宽屏浏览模式
- **双语结果、生长流程与手动翻译** — 中文和英文结果分别保存到 `results` / `results_en`，中文和英文生长流程分别保存到 `growth_process` / `growth_process_en`。迁移时保留旧中文生长流程，新英文字段初始为空，不会批量翻译。中文界面两个区均显示 `en to cn` 按钮，英文界面均显示 `cn to en`。翻译通过 `POST /api/results/translate` 完成，直接复用 EDX 图片识别使用的同一个 OpenAI-compatible API、client 和配置。翻译只更新当前表单草稿，必须手动点击 Save/保存（manual save）才会写入数据库，不会自动保存（no auto-save）。复制样品时保留中英文两个生长流程字段，但结果字段仍按现有逻辑清空。
- **按语言导出 Word/CSV/PPTX** — Word 导出根据 `lang` 选择对应的已保存字段（`zh` → `growth_process` / `results`，`en` → `growth_process_en` / `results_en`），不会跨语言 fallback。总 CSV/PPTX 导出支持跨体系、母体和掺杂筛选累积勾选，同一样品仅导出一次。选择窗口保持当前样品列表顺序，但实际 CSV/PPTX 导出时严格使用当前顺序的倒序，不根据时间字段另行排序，使当前列表最后的样品最先导出。GET 接口继续导出全部，POST + `sample_ids` 导出指定样品。CSV 保留原七列顺序，在实际产物之后依次追加材料体系、掺杂元素、自定义标签和母体化合物。母体留空时，Word 和 PPTX 不显示该字段。Word 在基本信息中显示分类，PPTX 在样品页标题下方显示已填写的分类。元素比例放在“生长流程”单元格第一行，下面换行显示对应语言的生长流程；“生长方法”和“实际产物”在中英文导出中均使用保存的原文。PPTX 首页为样品总览表格，后续每个选中样品一页，在原有结果和生长流程区域下方分别显示生长方法及实际产物。未保存的草稿不会出现在导出文件中（language-specific Word/CSV/PPTX exports）。
- **自动备份** — 含聊天及操作记录的整库备份；每日增量记录附件新增、修改和删除，恢复使用完整基线及后续增量链。配套命令行预览与确认。

## 体系研究记录

侧栏选中具体体系后点击「体系研究记录」，也可以点击样品表单中材料体系旁的书本图标。顶部汇总按整个体系统计。母体、掺杂筛选同时作用于侧栏和两行样品快捷区。掺杂计数随所选母体变化。正文、历史和图片始终由整个体系共享。失败样品仍保留在侧栏与总数中。每行默认显示最新 6 个，手机显示 4 个，优先按烧制开始时间排序，未填写时使用创建时间。

记录支持最多 100,000 字符的 Markdown，使用 `[[H035]]` 引用样品，美元符号标记公式，`- [ ]` 表示只读待办项。无法找到的样品显示为灰色。编辑后手动保存，导出 MD 下载已保存的原文。AI 助手能读取已保存的正文，提出逐行修改建议，经操作者确认后才保存。30 分钟内且记录未再修改时可以撤销。

分栏模式默认开启「同步滚动」。滚动源码或预览时，另一栏会跟随对应的标题、段落和表格行。需要独立对照时可关闭，浏览器会记住选择。

在源码或分栏编辑区点击「插入图片」，也可直接粘贴截图。图片独立于样品，可以修改方括号里的图片说明，在分栏或预览中查看。每次保存最多新增 8 张静态 PNG、JPEG 或 WebP，每张不超过 12 MB 和 1200 万像素。图片在保存时解码并重新编码，与正文一同写入 SQLite。完整及增量备份都包含这些图片。删除正文中的图片引用后，旧版本仍可查看。永久删除整份研究记录时会同时删除图片。每份增量备份都复制整库，规划磁盘时请按数据库大小乘以保留的增量份数预留空间。新库支持增量回收空闲页，旧库在备份副本中压缩较大的空闲空间。

图片仅供已登录网页访问。外部令牌和 AI 读取正文时只能看到 Markdown 引用。不会加载外站图片。导出 MD 保留站内相对路径，离线文件不内嵌图片。

版本历史支持查看全文和对比当前正文。恢复时新增一个版本。更名会同步迁移历史，合并将来源正文追加至目标正文并保留双方历史。并发修改或拼接后超长会取消整次操作。移走最后一个样品后，仍可从材料体系管理打开记录，在此显式删除记录会删除全部版本。

**升级提醒**　现有只读令牌升级后也能读取体系列表和当前研究记录，包括已没有样品的体系。历史版本仅供网页登录后查看。使用外部聊天服务时，模型会收到当前选中的体系名称和助手通过工具读取的正文。

## 技术栈

| 组件 | 技术 |
|------|------|
| 后端 | Python / Flask / Pillow / python-pptx (PPTX 导出) |
| 数据库 | SQLite |
| 前端 | HTML / CSS / JavaScript |
| AI 识别 | OpenAI 兼容 API (GPT-4o / Gemini-3.1pro) |

## 快速开始

### 1. 安装依赖

Crystal Manager 要求 **Python 3.11 及以上**和 **Pillow 13.0.0 及以上**。如果旧版使用 Python 3.10 或更早版本，请先[新建虚拟环境并验证，再切换服务](docs/deployment.md#升级现有服务)。

```bash
python -m pip install -r requirements.txt
```

### 2. 创建配置文件

复制 `config.py.example` 为 `config.py`，并填入你自己的密码和 API Key：

```bash
cp config.py.example config.py
```

然后编辑 `config.py`，修改以下内容：

启动或升级前请设置专用登录密码，并用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 一次性生成 SECRET_KEY。请将密钥保存在私有 config.py 中，重启时沿用，切勿提交此文件。空值、示例凭据、与密码相同或少于 32 个字符的签名密钥会阻止启动。轮换密钥会使现有登录、待确认方案和撤销凭据失效。

```python
LOGIN_PASSWORD = ""                            # 登录密码
SECRET_KEY = ""                                # 独立随机签名密钥
APP_PORT = 5000                                 # 服务端口
APP_HOST = "127.0.0.1"
APP_THREADS = 16
TRUSTED_PROXY = None                            # 仅信任明确配置的反代
TIMEZONE_OFFSET_HOURS = 8                       # 系统时区偏移量 (如北京时间为 8)
OPENAI_API_KEY = "sk-your-api-key"              # EDX 识别与手动翻译用 API Key
OPENAI_BASE_URL = "https://api.openai.com/v1/"  # 代理地址
OPENAI_MODEL = "gpt-4o"                         # 模型名称

AI_CHAT_API_KEY = "sk-your-chat-api-key"         # 聊天助手独立的 API Key
AI_CHAT_BASE_URL = "https://api.openai.com/v1/" # 聊天接口地址
AI_CHAT_MODEL = "gpt-4o"                        # 支持工具调用的聊天模型
```

已有部署：在 `config.py` 中补充上述三项 `AI_CHAT_*` 配置，填写后重启 Python 进程即可使用聊天助手。

### 3. 启动

```bash
python app.py
```

升级后默认仅监听本机。生产环境在 HTTPS 反代后使用 `python app.py --production`。局域网直连升级前请阅读[部署与备份说明](docs/deployment.md)。

访问 http://127.0.0.1:5000 ，输入密码登录。debug 模式和自动重载默认关闭。

## 项目结构

```
crystal_manager/
├── app.py              # Flask 主应用 & API 路由
├── config.py.example   # 配置文件模板 (复制为 config.py 使用)
├── models.py           # SQLite 数据库操作
├── backup.py           # 增量 & 完整备份 & 定时调度器
├── restore_backup.py   # 命令行备份恢复工具
├── migrate_storage.py  # 文件存储结构迁移工具
├── molmass_data.py     # 元素摩尔质量数据
├── requirements.txt    # Python 依赖
├── ai_skills/
│   └── sample-management.md  # 网页内置 AI 助手操作技能
├── skills/
│   └── crystal-manager/      # 外部 AI Agent 独立 Skill（Bearer API CLI、接口限制与示例）
├── templates/
│   ├── index.html      # 主页面
│   └── login.html      # 登录页面
├── static/
│   ├── css/style.css   # 亮色主题样式
│   └── js/app.js       # 前端逻辑
├── uploads/            # 上传文件目录 (按样品编号组织)
│   └── <样品编号>/
│       ├── photos/
│       ├── edx/
│       ├── data/
│       └── others/
├── backups/            # 增量备份目录 (自动创建)
│   ├── manifest.json   # 增量备份清单
│   └── <时间戳>/
│       ├── db.sqlite       # 数据库快照
│       ├── files/          # 增量文件
│       └── backup_info.json
└── full_backups/       # 完整备份目录 (自动创建)
    └── full_<时间戳>.zip   # 完整压缩包 (数据库 + 全部上传文件)
```

## 元素质量计算公式

给定参考元素 A 的质量 `m_A`、摩尔比 `r_A`、摩尔质量 `M_A`，
计算元素 B 的质量：

```
m_B = m_A × (r_B / r_A) × (M_B / M_A)
```

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/families` | 体系名称、样品数量和当前记录版本哈希 |
| GET | `/api/families/<name>` | 当前研究记录原文 `content` 及版本信息，名称需 URL 编码 |
| GET | `/api/samples?q=xxx` | 样品列表 & 搜索 |
| POST | `/api/samples` | 新建样品 |
| GET | `/api/samples/<id>` | 样品详情 |
| PUT | `/api/samples/<id>` | 更新样品 |
| DELETE | `/api/samples/<id>` | 删除样品 |
| POST | `/api/samples/reorder` | 更新样品排序 |
| GET, POST | `/api/samples/export?lang=zh` | 按语言导出全部样品（GET）或勾选样品（POST `sample_ids`）为 CSV（`lang=zh` 或 `lang=en`） |
| GET, POST | `/api/samples/export_pptx?lang=zh` | 按语言导出全部样品（GET）或勾选样品（POST `sample_ids`）为 PPTX（`lang=zh` 或 `lang=en`） |
| GET | `/api/samples/<id>/export_word?lang=zh`| 按语言导出样品为 Word（`lang=zh` 或 `lang=en`） |
| POST | `/api/samples/<id>/photos` | 上传照片 |
| POST | `/api/samples/<id>/xrd` | 上传 XRD 图片 |
| POST | `/api/samples/<id>/edx` | 上传 EDX 图片 |
| POST | `/api/edx/<id>/recognize` | AI 识别 EDX |
| POST | `/api/results/translate` | 在中英文之间翻译当前结果或生长流程草稿（不会保存） |
| POST | `/api/edx/reorder` | EDX 图片排序 |
| POST | `/api/samples/<id>/datafiles` | 上传数据文件 |
| POST | `/api/samples/<id>/otherfiles`| 上传其他文件 |
| POST | `/api/calculate_mass` | 元素质量计算 |

## 备份与恢复

备份覆盖整个 SQLite 数据库，包含样品、体系研究记录及全部版本、聊天会话、消息和操作卡片状态。上传文件也会备份；Microsoft To Do 云端任务不属于本地备份范围。

启动时先执行完整备份，再执行增量备份；之后默认每 24 小时增量、每 7 天完整备份。完整备份打包数据库及全部上传文件。每次增量保存完整数据库快照、附件新增 / 修改内容及删除记录，并记录所属完整基线和前序增量。首次使用或升级旧格式时，会先建立新的完整基线。

### 恢复规则

恢复到某个备份时间点时，自动选择该时间点之前最近的完整备份，再按顺序应用之后的所有增量。也可指定完整备份，恢复到该基线所属恢复链的最后一个时间点（下一份完整备份之前），或明确指定链内目标。

工具先展示完整基线、增量顺序和覆盖目标，输入 `y` 后才执行。在临时目录重建文件并检查恢复链、文件及数据库，通过后替换目标数据，清除目标时间点之后残留的附件。缺失增量或备份损坏时会报错。

**恢复前必须停止应用，恢复完成后重新启动。** 聊天操作的确认 / 撤销期限仍按原生成时间计算，恢复不会续期。

### 配置

`config.py.example` 已包含以下设置；已有部署请检查自己的 `config.py`：

```python
BACKUP_FOLDER = os.path.join(BASE_DIR, "backups")
FULL_BACKUP_FOLDER = os.path.join(BASE_DIR, "full_backups")
BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP_COUNT = 100000
FULL_BACKUP_INTERVAL_HOURS = 168
FULL_BACKUP_KEEP_COUNT = 10
```

完整备份至少保留 1 份。增量数量是清理目标；仍被保留基线依赖的增量不会删除，因此可能暂时超过 `BACKUP_KEEP_COUNT`。转移备份时，应同时保留所需完整 zip 和之后的整段增量目录。

### 命令行工具

```bash
# 查看备份，复制实际时间戳 / 文件名
python restore_backup.py list

# 立即备份
python restore_backup.py backup
python restore_backup.py full-backup

# 恢复到最新可用时间点：自动完整基线 + 后续增量
python restore_backup.py restore

# 恢复到指定时间点
python restore_backup.py restore 2026-10-18_22-00-00_123456

# 指定完整基线，叠加其恢复链内的后续增量
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip

# 指定完整基线和链内目标
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip 2026-10-18_22-00-00_123456

# 交互式菜单
python restore_backup.py
```

备份发布前和恢复替换前都会核对数据库中的样品附件和聊天图片。若备份期间文件被删除导致清单不完整，本次备份会失败，请重新备份。新增的增量附件会记录 SHA-256，恢复时逐个校验。旧增量没有校验值，仍可按原规则读取。

新备份记录源附件目录，恢复到其他位置时会同步更新恢复数据库里的附件路径。旧版跨机迁移支持从原路径中的 `uploads/` 目录定位文件。无法确定原目录或清单中缺少文件时，恢复会在替换现有数据前停止。

新备份时间戳包含微秒，以 `list` 输出为准。原来的 `python restore_backup.py <时间戳>` 命令和秒级旧时间戳仍可使用。

旧格式备份在有完整基线时仍可读取；旧增量没有前序及删除记录，无法验证中间是否缺失，也无法还原当时未记录的附件删除，恢复前会提示该限制。新生成的恢复链包含这些记录。
