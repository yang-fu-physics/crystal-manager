# 功能细则与接口参考 / Feature Reference & HTTP API

[English](#english)

## 1. 样品分类与母体管理

- **三层分类 + 自定义标签**：每个样品支持单选「材料体系 (`family`)」、可选单选「母体化合物 (`parent_compound`)」、多选三态「掺杂元素 (`dopants`)」以及多选「自定义标签 (`tags`)」。例如 `PrB₄` 和 `TmB₄` 可同属 `RB₄` 体系并共享一份研究记录。
- **录入与复制规则**：
  - 表单中点击「填入目标产物」才会将当前目标产物复制到母体输入框；切换材料体系且母体已有值时会提醒核对并保留原输入。
  - 掺杂留空表示未分类（`null`），点亮「未掺杂」表示明确未掺杂（`[]`）。
  - 复制样品继承 `family`、`parent_compound`、`dopants`、`growth_method`、中英文生长流程与元素比例/参考元素，清空 `tags`、`actual_product`、结果、备注与烧制时间。
- **侧栏按需筛选**：体系内存在至少一个非空母体时，侧栏显示母体筛选（「未指定」匹配空母体）；当体系无已记录掺杂元素时，可展开「按掺杂状态筛选」查看未掺杂与未分类样品。筛选期间暂停手动拖拽排序。
- **体系与母体管理**：在「材料体系管理」中可重命名或合并整个体系（校验受影响样品数量和当前研究记录版本，并同步迁移研究记录与版本历史），也可点击具体体系的「管理母体」重命名或合并该体系内的母体化合物（不影响其他体系；事务内核对源和目标的样品编号集合，并发变更时提示重新确认）。

## 2. 自动烧制状态

- 填写烧制开始时间和耗时后，状态为「待定」或「生长中」的样品按 `TIMEZONE_OFFSET_HOURS` 配置的本地时钟自动显示为待定、生长中或生长完成（到达结束时间即显示生长完成，不代表实验成功）。
- 手动标记的「成功」「失败」或「生长完成」（含 Microsoft To Do 提前勾选完成）不会被时钟自动覆盖；点击「待定」可重新恢复自动跟踪。
- 状态在后端读取时计算（不改写只读数据库行），网页端每 15 秒按服务端时钟偏移检查一次。

## 3. 附件、EDX 识别、双语翻译与按语言导出

- **附件与 EDX 识别**：实物照片、XRD、EDX、实验数据及其他附件均保留原始文件名；图片卡片提供原件下载入口，PDF 与其他非图片附件统一安全下载后在本地打开。EDX 视觉识别针对 INCA 风格能谱表格截图，支持 EDX 卡片手动上下排序，重新识别失败时保留数据库与界面上既有的识别结果。
- **双语迁移与手动翻译**：中英文结果（`results` / `results_en`）与中英文生长流程（`growth_process` / `growth_process_en`）分别保存。旧库迁移时保留原有中文生长流程，新增英文字段初始为空且不会批量翻译。界面提供 `en to cn` / `cn to en` 按钮调用 `POST /api/results/translate`（复用 EDX 识别的 OpenAI 兼容配置），仅更新当前表单草稿，需手动点击保存才会入库。
- **按语言导出（Word / CSV / PPTX）**：
  - **Word (`.docx`)**：单样品报告按 `lang` 选取对应语言的已保存字段，不跨语言回退；生长方法与实际产物在中英文导出中均保留保存原文；文件名按样品编号、目标产物和状态生成；实物照片隐藏文件名，XRD 图片上方显示文件名；母体留空时不显示该项。
  - **批量 CSV / PPTX**：总导出打开按默认日期排序的选样窗口，默认全选当前体系、母体和掺杂筛选结果并在切换筛选时累积保留勾选（同一样品仅导出一次）。实际输出严格按该默认日期排序的倒序排列，不继承手动拖拽排序或 `sample_ids` 的传入顺序；未保存草稿不会导出。网页批量下载命名为 `samples_export_<lang>_<日期>.csv`/`.pptx`，服务端直接响应使用带时间戳的 `samples_export_*.csv`/`.pptx`。
  - **字段顺序与安全**：CSV 保留原有前七列顺序，在实际产物之后依次追加 `材料体系`、`掺杂元素`、`自定义标签`、`母体化合物`，并对潜在表格公式注入字符进行安全转义；生长方法与实际产物在中英文导出中均保留原文。PPTX 首页为样品总览表，后续每个选中样品一页，标题按状态着色并展示结果、生长流程（首行为元素比例）、生长方法和实际产物，母体仅在非空时显示。`GET` 路由保持导出全部样品以向后兼容，`POST` 路由接收 JSON `sample_ids`。

## 4. 体系研究记录

- **入口与联动**：侧栏选中具体体系后点击「体系研究记录」，或点击样品表单中材料体系旁的书本图标。顶部汇总按整个体系统计；母体与掺杂筛选与侧栏和两行非失败样品快捷区双向联动，掺杂计数随当前母体变化；正文、版本历史、插图和 AI 的 `selected_family` 始终由整个体系共享。每行默认显示最新 6 个样品（手机端 4 个），优先按烧制开始时间排序，未填写时按创建时间排序。
- **编辑、同步滚动与 AI 辅助**：支持最多 100,000 字符的 Markdown，使用 `[[H035]]` 链接样品、美元符号写 KaTeX 公式、`- [ ]` 写只读待办项（缺失样品编号显示为灰色）。分栏模式默认开启「同步滚动」并按浏览器记住偏好。保存需显式点击；「导出 MD」下载已保存原文。AI 助手可读取已保存正文并提出逐行差异提案，经人工确认后写入，30 分钟内且正文未再变化时可撤销。
- **独立插图与空间管理**：网页源码或分栏编辑区支持点击「插入图片」或直接粘贴截图，外部读写令牌也可通过 `POST /api/proposals`（`multipart/form-data`，正文用 `upload://<key>` 占位符）随研究记录提案上传插图。单次保存或提案最多新增 8 张静态 PNG / JPEG / WebP（每张 ≤ 12 MB、≤ 1200 万像素），服务端解码剥离元数据并重编码后写入 SQLite；外部提案插图先存入暂存表并在网页审核卡片中预览，确认保存后与正文同一事务转入 `family_images`，取消或过期自动清理。删除正文引用保留旧版本可见；永久删除整份研究记录会同步删除图片。外部只读/读写令牌可读取当前研究记录正文中引用的正式插图（历史版本独有插图与未确认暂存图仅限已登录网页访问），不加载外站图片，导出 MD 保留站内相对路径。由于增量备份每次复制整库，请按库体积乘以保留增量份数规划磁盘空间（新库删记录或清理暂存图支持增量回收，旧库在备份副本中压缩较大空闲页）。
- **版本历史与迁移**：支持查看历史全文、逐行对比当前正文及非破坏性恢复（生成新版本）。体系重命名同步迁移历史与插图；合并将来源正文追加至目标正文并保留双方历史与插图（并发修改或拼接超长将取消整笔操作）。移走全部样品后仍可在「材料体系管理」中打开或显式删除整份记录。
- **升级提醒**：已有只读/读写令牌升级后亦可读取体系列表、当前研究记录正文（含零样品体系）及当前正文引用的独立插图，历史版本及历史独有插图仅供已登录网页访问；使用外部聊天服务时，模型会收到当前选中体系名及工具读取的正文。

## 5. 元素质量计算公式

给定参考元素 A 的质量 $m_A$、摩尔比 $r_A$、摩尔质量 $M_A$，计算元素 B 的称量质量：

$$m_B = m_A \times \frac{r_B}{r_A} \times \frac{M_B}{M_A}$$

## 6. 主要 HTTP API 接口参考

下表列出样品、分类、研究记录、外部提案及导出相关的核心接口（登录/登出、Microsoft To Do、单附件删除与元素表等辅助接口请参见 `app.py`，完整聊天会话与置顶审核收件箱路由见 [docs/ai-assistant.md](ai-assistant.md) 与 [skills/crystal-manager/references/api-and-limits.md](../skills/crystal-manager/references/api-and-limits.md)）。网页写接口需携带已登录会话与自定义请求头 `X-Crystal-Request: 1`（提供 `Sec-Fetch-Site` 时要求为 `same-origin`）。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/families` | 体系名称、样品数量和当前记录版本哈希（支持 `READ_ONLY_API_TOKEN` 或 `READ_WRITE_API_TOKEN`） |
| GET | `/api/families/<name>` | 当前研究记录原文 `content` 及版本信息，`<name>` 需 URL 编码（支持 `READ_ONLY_API_TOKEN` 或 `READ_WRITE_API_TOKEN`） |
| POST | `/api/families/rename` | 重命名或合并材料体系（仅限网页登录） |
| POST | `/api/families/parents/rename` | 重命名或合并指定体系内的母体化合物（仅限网页登录） |
| GET, PUT, DELETE | `/api/family-note?name=<family>` | 读取、保存（JSON 或最多 8 张新图的 multipart）或删除零样品体系研究记录（`PUT` 和 `DELETE` 均须在 `If-Match` 携带当前记录 `ETag`；仅限网页登录） |
| GET | `/api/family-note/history?name=<family>[&id=<version_id>]` | 查询研究记录版本历史；追加 `&id=<version_id>` 并在 `If-Match` 携带当前记录 `ETag` 可查看逐行差异（仅限网页登录） |
| GET | `/api/family-note/images/<image_id>` | 读取体系研究记录独立插图（网页登录可读取全部含历史版本；`READ_ONLY_API_TOKEN` 或 `READ_WRITE_API_TOKEN` 仅可读取当前正文引用的插图） |
| GET | `/api/samples` | 样品列表与组合筛选（`q`、`family`、`parent_compound`、`dopant`、`tag`、`sort`；支持 `READ_ONLY_API_TOKEN` 或 `READ_WRITE_API_TOKEN`） |
| POST | `/api/samples` | 新建样品 |
| GET | `/api/samples/<id>` | 样品详情与附件元数据（支持 `READ_ONLY_API_TOKEN` 或 `READ_WRITE_API_TOKEN`） |
| GET | `/api/samples/<id>/attachments/<collection>/<attachment_id>` | 原文件名下载样品附件（`photos`、`edx_images`、`xrd_images`、`data_files`、`other_files`；支持 `READ_ONLY_API_TOKEN` 或 `READ_WRITE_API_TOKEN`） |
| PUT | `/api/samples/<id>` | 更新样品（支持 `If-Match` 乐观锁校验） |
| DELETE | `/api/samples/<id>` | 删除样品 |
| POST | `/api/samples/reorder` | 更新样品排序 |
| POST | `/api/proposals` | 提交待人工逐卡确认的样品、研究记录或样品附件方案（仅限 `READ_WRITE_API_TOKEN`；支持 JSON，研究记录附带 1–8 张插图或已有样品附带 1–10 个附件的 multipart；返回 HTTP 202 `pending` + `batch_id` + `review_url`） |
| GET, POST | `/api/samples/export?lang=zh` | 按语言导出全部样品（`GET`）或勾选样品（`POST` `sample_ids`）为 CSV（`lang=zh` 或 `lang=en`） |
| GET, POST | `/api/samples/export_pptx?lang=zh` | 按语言导出全部样品（`GET`）或勾选样品（`POST` `sample_ids`）为 PPTX（`lang=zh` 或 `lang=en`） |
| GET | `/api/samples/<id>/export_word?lang=zh` | 按语言导出单一样品报告为 Word（`.docx`） |
| POST | `/api/samples/<id>/photos` | 上传照片 |
| POST | `/api/samples/<id>/xrd` | 上传 XRD 图片 / 文件 |
| POST | `/api/samples/<id>/edx` | 上传 EDX 图片 |
| POST | `/api/edx/<id>/recognize` | AI 识别 EDX |
| POST | `/api/results/translate` | 在中英文之间翻译当前结果或生长流程草稿（不会保存） |
| POST | `/api/edx/reorder` | EDX 图片排序 |
| POST | `/api/samples/<id>/datafiles` | 上传数据文件 |
| POST | `/api/samples/<id>/otherfiles` | 上传其他文件 |
| POST | `/api/calculate_mass` | 元素质量计算 |

---

## English

### 1. Classification & Parent Management

- **Hierarchy & tags**: Each sample supports one material family (`family`), one optional parent compound (`parent_compound`), tri-state `dopants` (`null` = unknown, `[]` = explicitly undoped, non-empty list = recorded elements), and free-text `tags`. For example, `PrB₄` and `TmB₄` can share an `RB₄` family and journal.
- **Entry & duplication**: Click **Use target** to explicitly copy the current target product into `parent_compound`. Switching families while a parent is filled warns you to verify it without clearing the draft. Copying a sample inherits `family`, `parent_compound`, `dopants`, `growth_method`, both language growth-process fields, and element ratios/reference element while clearing `tags`, `actual_product`, results, notes, and sintering times.
- **On-demand sidebar filters**: Once a family has at least one recorded parent compound, the sidebar displays a parent filter (including **Unspecified** for empty values). When no dopant elements are recorded in that family, expand the doping status filter to view undoped and unclassified samples. Drag sorting is disabled while filtering.
- **Family & parent management**: Rename or merge entire families (validating affected sample counts and current journal versions, and migrating journals, versions, and images together), or click **Manage parents** inside a family to rename/merge parents within that family only (validating exact source and target sample ID membership sets inside a transaction; concurrent changes require reconfirmation).

### 2. Automatic Sintering Status

- When both `sintering_start` and `sintering_duration` are set, `Pending` and `Growing` samples follow the configured local clock (`TIMEZONE_OFFSET_HOURS`), moving from `Pending` → `Growing` at start and → `Completed` at end (completion does not imply experimental success).
- Manual `Success`, `Fail`, and `Completed` states (including Microsoft To Do early completion) always take precedence. Select `Pending` to resume automatic tracking. Status is calculated on read (zero writes on `GET`) and refreshed every 15 seconds in the browser.

### 3. Attachments, EDX Vision, Bilingual Translation & Language-Specific Exports

- **Attachments & EDX recognition**: Photos, XRD, EDX, data, and other attachments preserve original filenames; image cards include direct original download buttons, while PDFs and other non-image attachments download safely for viewing in a local application. EDX vision recognition targets INCA-style elemental table screenshots, supports manual EDX card reordering, and preserves existing recognized data if a retry fails.
- **Bilingual migration & manual translation**: Chinese and English results (`results` / `results_en`) and growth processes (`growth_process` / `growth_process_en`) are stored separately. Legacy Chinese growth text is preserved during database migration; the new English field starts empty and is not batch-translated. The UI offers `en to cn` / `cn to en` buttons backed by `POST /api/results/translate` (reusing the EDX OpenAI-compatible config). Translation updates only the form draft and never auto-saves.
- **Word / CSV / PPTX exports**:
  - **Word (`.docx`)**: Selects saved fields matching `lang` with no cross-language fallback; `Growth Method` and `Actual Product` keep their saved original text in both languages; filenames are generated from Sample ID, target product, and status. Physical photos omit filenames while XRD images display filenames above each image. `Parent Compound` is shown only when filled.
  - **Batch CSV / PPTX**: Opens a sample-selection dialog using the default date-sorted sample list, pre-selecting samples matching the active family, parent, and dopant filters while retaining selections across filter changes. Generated CSV/PPTX files output in exact reverse of that default date-sorted order (not inheriting manual drag order or `sample_ids` input order); unsaved drafts are excluded. Browser batch downloads use `samples_export_<lang>_<YYYY-MM-DD>.(csv|pptx)`, while direct server responses use timestamped `samples_export_*.(csv|pptx)`.
  - **Columns & formula safety**: CSV keeps the first seven columns in order, appends `Family`, `Dopants`, `Tags`, and `Parent Compound` after Actual Product, preserves saved `Growth Method` and `Actual Product` text in both languages, and neutralizes spreadsheet formula injection. PPTX begins with an overview table followed by one color-coded slide per selected sample showing results, growth process (with element ratios on line 1), growth method, and actual product (`Parent Compound` shown only when filled). `GET` routes export all samples for backward compatibility; `POST` routes take a JSON `sample_ids` array.

### 4. Family Research Journals

- **Navigation & linked filters**: Open **Family journal** from the sidebar or the book icon beside a sample's family. Summary counts cover the entire family; parent and dopant filters stay synchronized with the sidebar and both non-failed shortcut rows (dopant counts follow the selected parent). Journal content, version history, images, and AI `selected_family` remain shared across the family. Each shortcut row shows the latest 6 samples (4 on phones), ordered by sintering start or creation time.
- **Editing, sync scrolling & AI edits**: Supports up to 100,000 characters of Markdown, `[[H035]]` sample links (missing IDs appear disabled), KaTeX formulas (`$` / `$$`), and read-only `- [ ]` tasks. Split view enables **Sync scrolling** by default and saves the preference in the browser. Save explicitly; **Export MD** downloads saved Markdown source. The AI assistant proposes line-diff edits requiring confirmation, with 30-minute undo while unchanged.
- **Independent journal images**: Insert or paste up to 8 new still PNG, JPEG, or WebP images per save (≤ 12 MB and ≤ 12 MP each) in the web editor, or attach 1–8 images to an external `family_note` proposal via `POST /api/proposals` (`multipart/form-data` using `upload://<key>` placeholders). Images are decoded, stripped of metadata, and re-encoded into SQLite. External proposal images stay staged for web-only review preview (`/api/chat/proposal-images/<id>`), move atomically into `family_images` upon operator confirmation, and are automatically cleaned up on cancel or expiry. Removing a reference preserves older versions; permanently deleting a journal deletes its images too. External tokens can read committed images referenced by the current journal version only (historical-only and unconfirmed staged images remain web-login-only; remote images are never loaded; exported MD keeps site-relative links). Because every incremental backup copies the full database, plan storage for database size × retained snapshots (new databases reclaim freed pages incrementally; older databases compact substantial free space in the staged backup copy).
- **Version history & migrations**: Inspect past versions, diff against current content, or restore as a new version. Renaming moves history and images; merging appends source text to destination and keeps both histories and images (concurrent edits or oversized merges abort atomically). Zero-sample journals remain manageable and deletable in family management.
- **Upgrade note**: Existing read-only and read-write tokens also read `/api/families`, current journal text (including zero-sample families), and committed images referenced in the current journal. Version history, historical-only images, and pending proposal previews require a signed-in browser session. External chat providers receive the selected family name and journal text fetched via tools.

### 5. Mass Calculation Formula

Given reference element A's mass $m_A$, molar ratio $r_A$, and molar mass $M_A$, the weighing mass of element B is:

$$m_B = m_A \times \frac{r_B}{r_A} \times \frac{M_B}{M_A}$$

### 6. Key HTTP API Reference

The table below covers core sample, classification, research journal, external proposal, and export endpoints (auxiliary routes such as login/logout, Microsoft To Do, individual attachment deletion, and element molar masses live in `app.py`; see [docs/ai-assistant.md](ai-assistant.md) and [skills/crystal-manager/references/api-and-limits.md](../skills/crystal-manager/references/api-and-limits.md) for full chat, pinned review inbox, and external API schemas). Browser write endpoints require a signed-in session plus `X-Crystal-Request: 1` (and validate `Sec-Fetch-Site: same-origin` when present).

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/families` | Family names, sample counts and current journal version hashes (`READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| GET | `/api/families/<name>` | Current Markdown in `content` and journal metadata; URL-encode `<name>` (`READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| POST | `/api/families/rename` | Rename or merge a material family (web login only) |
| POST | `/api/families/parents/rename` | Rename or merge a parent compound within a family (web login only) |
| GET, PUT, DELETE | `/api/family-note?name=<family>` | Read, save (JSON or multipart with up to 8 new images), or delete a zero-sample journal (`PUT` and `DELETE` require current journal `ETag` in `If-Match`; web login only) |
| GET | `/api/family-note/history?name=<family>[&id=<version_id>]` | List journal version history; append `&id=<version_id>` with current journal `ETag` in `If-Match` to view a version diff (web login only) |
| GET | `/api/family-note/images/<image_id>` | Serve an independent journal image (web login reads all versions; `READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` reads images referenced by the current journal only) |
| GET | `/api/samples` | List & filter samples (`q`, `family`, `parent_compound`, `dopant`, `tag`, `sort`; `READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| POST | `/api/samples` | Create new sample |
| GET | `/api/samples/<id>` | Sample details & attachment metadata (`READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| GET | `/api/samples/<id>/attachments/<collection>/<attachment_id>` | Download original sample attachment (`photos`, `edx_images`, `xrd_images`, `data_files`, `other_files`; `READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| PUT | `/api/samples/<id>` | Update sample (with `If-Match` version check) |
| DELETE | `/api/samples/<id>` | Delete sample |
| POST | `/api/samples/reorder` | Update sample sorting order |
| POST | `/api/proposals` | Submit sample, journal, or sample-attachment proposals for operator confirmation (`READ_WRITE_API_TOKEN` only; JSON, or multipart with 1–8 journal images / 1–10 sample attachments; returns HTTP 202 `pending` + `batch_id` + `review_url`) |
| GET, POST | `/api/samples/export?lang=zh` | Export all samples (`GET`) or selected samples (`POST` `sample_ids`) to language-specific CSV (`lang=zh` or `lang=en`) |
| GET, POST | `/api/samples/export_pptx?lang=zh` | Export all samples (`GET`) or selected samples (`POST` `sample_ids`) to a language-specific PPTX (`lang=zh` or `lang=en`) |
| GET | `/api/samples/<id>/export_word?lang=zh` | Export sample to language-specific Word (`.docx`) |
| POST | `/api/samples/<id>/photos` | Upload photos |
| POST | `/api/samples/<id>/xrd` | Upload XRD images / files |
| POST | `/api/samples/<id>/edx` | Upload EDX images |
| POST | `/api/edx/<id>/recognize` | AI EDX Recognition |
| POST | `/api/results/translate` | Translate the current result or growth-process draft between Chinese and English (does not save it) |
| POST | `/api/edx/reorder` | Update EDX images order |
| POST | `/api/samples/<id>/datafiles` | Upload data files |
| POST | `/api/samples/<id>/otherfiles` | Upload other files |
| POST | `/api/calculate_mass` | Calculate element masses |
