# Crystal Manager External API Reference & Hard Limits

完整记录 Crystal Manager 外部 Bearer API 的全部端点、参数、字段 Schema、硬性上限、权限边界与错误码。

---

## 1. 端点总览与令牌权限矩阵

所有请求须携带请求头：`Authorization: Bearer <TOKEN>`

| 方法 | 路径 | 只读令牌 | 读写令牌 | 说明 |
| :--- | :--- | :---: | :---: | :--- |
| `GET` / `HEAD` | `/api/samples` | 允许 | 允许 | 检索与筛选已保存样品，返回数组 |
| `GET` / `HEAD` | `/api/samples/<sample_id>` | 允许 | 允许 | 单样品详情（含附件元数据与相对 `download_url`，已隐藏服务端 `filepath`） |
| `GET` / `HEAD` | `/api/samples/<sample_id>/attachments/<collection>/<attachment_id>` | 允许 | 允许 | 按原文件名下载附件原件（`Cache-Control: no-store`, `X-Content-Type-Options: nosniff`） |
| `GET` / `HEAD` | `/api/families` | 允许 | 允许 | 返回全部体系（含 0 样品但有研究记录的体系）：`[{"name", "count", "version"}]` |
| `GET` / `HEAD` | `/api/families/<family_name>` | 允许 | 允许 | 返回体系当前研究记录 `content` 及版本元数据（支持含 `/` 的体系名，需 URL 编码）；无记录的已知体系返回 `content: ""`, `id: null`；未知体系返回 `404` |
| `GET` / `HEAD` | `/api/family-note/images/<image_id>` | 允许 | 允许 | 下载当前体系研究记录正文中引用的独立插图（`Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`）；未确认暂存图或仅存于历史版本的插图返回 `404` |
| `POST` | `/api/proposals` | `403` | **允许** | 提交待网页人工确认的样品、研究记录或样品附件方案（支持 JSON，研究记录附带 1–8 张独立插图或已有样品附带 1–10 个附件的 `multipart/form-data`）；返回 **`HTTP 202`** + 相对 `review_url` |
| 任意 | `/api/samples` (`POST`/`PUT`/`DELETE`), `/api/samples/<id>/(photos\|xrd\|edx\|datafiles\|otherfiles)`, `/api/edx/<id>/recognize`, `/api/families/rename`, `/api/families/parents/rename`, `/api/family-note` (`GET`/`PUT`/`DELETE`), `/api/family-note/history`, `/api/chat/*`（含 `/api/chat/proposal-images/*` 与 `/api/chat/proposal-attachments/*`）, `/api/samples/export*`, `/uploads/*` | `403` | `403` | **仅限网页登录操作**；携带 Bearer 请求头时即便同时带有网页登录 Cookie，依然按令牌限权返回 `403` |

### 令牌安全边界
- 未配置、留空、纯空白，或既非字符串也非字符串列表（如数字、对象）均视为关闭（`401`）；列表中的非字符串或空白项被忽略。
- 若 `READ_ONLY_API_TOKEN` 与 `READ_WRITE_API_TOKEN` 配置为**相同的值**（含列表中的某一项与只读令牌相同），服务端强制维持只读权限（`POST /api/proposals` 返回 `403`）。
- 修改或清空服务端 `config.py` 中的令牌并**重启服务**后，旧令牌失效并返回 `401`（若同一令牌同时配置在只读与读写列表中，须从两处均移除并重启才能彻底撤销，仅从只读列表移除会使其保留读写权限）；此前已排队成功的待确认卡片仍在 30 分钟内可由网页操作者取消或等待自然过期。
- 客户端发送 Bearer 请求时应强制使用 HTTPS 且**禁止自动跟随 HTTP 重定向**，防止 `Authorization` 请求头被转发至跨域地址。

---

## 2. 查询与筛选参数

### `GET /api/samples`
| 参数 | 类型 | 语义 |
| :--- | :--- | :--- |
| `q` | string | 模糊匹配（`LIKE`），覆盖 `id`、`target_product`、`actual_product`、`growth_method`、`growth_process`、`growth_process_en`、`results`、`results_en`、`notes`、`family`、`parent_compound`、`dopants`、`tags` |
| `family` | string | 精确匹配体系名；`unclassified` 匹配 `family == ""`；空值/省略表示不限 |
| `parent_compound` | string | 精确匹配母体，可单独检索。省略或空值表示不限，`unclassified` 只匹配未指定 |
| `dopant` | string | 精确元素符号（不区分大小写，**同时命中单掺与共掺样品**）；特殊值：`unclassified`（`dopants IS NULL`）、`undoped`（`dopants == []`）、`multi`（至少 2 种掺杂元素） |
| `tag` | string | 精确匹配单个自定义标签 |
| `sort` | string | `date`（默认，按 `sintering_start` 优先、否则 `created_at` 降序）或 `manual`（按手动排序 `sort_order` 升序） |

### 附件类别（`<collection>`）
仅允许以下 5 种枚举值：
- `photos`（实物照片）
- `edx_images`（EDX 谱图）
- `xrd_images`（XRD 谱图/文件）
- `data_files`（实验数据文件，如 `.dat` / `.csv` / `.txt`）
- `other_files`（其他附件，如 `.pdf`）

---

## 3. `POST /api/proposals` 完整载荷契约

支持两种内容类型：
- **`application/json`**：请求体必须是 JSON 对象，顶层键**严格二选一**：
  1. `{"operations": [ ... ]}`（1–10 项样品新建/修改）
  2. `{"family_note": { ... }}`（单份体系研究记录纯文本或仅引用该体系已有插图的修改）
- **`multipart/form-data`**：
  - 必须且仅包含一个文本表单字段 `payload`（UTF-8 JSON 字符串，≤ 500 KB），顶层键只能是 `family_note` **或** `sample_attachments`：
    1. **附带独立插图的研究记录提案（`{"family_note": {...}}`）**：1–8 个图片文件字段，字段名 `<key>` 匹配 `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`（不能为 `payload`，不可重复），与 `family_note.new_text` 中的 `upload://<key>` 一一对应；仅支持静态 **PNG / JPEG / WebP**，单张 ≤ **12 MB**、≤ **1200 万像素**。
    2. **已有样品追加附件提案（`{"sample_attachments": {"sample_id": "...", "items": [...]}}`）**：1–10 个文件字段，字段名 `<key>` 与 `items[].key` 严格一一对应；单个文件非空且 ≤ **25 MB**；`photos`/`edx_images` 校验为有效栅格图片（PNG / JPEG / WebP / GIF / BMP / TIFF，≤ **3200 万像素**）。
  - 整笔请求 ≤ **100 MB**。

禁止混发 `operations`、`family_note`、`sample_attachments`、附带多余顶层键、以 JSON 提交 `sample_attachments` 或以 multipart 提交 `operations`（均返回 `400`）。

### 成功响应（`HTTP 202 Accepted`）
```json
{
  "state": "pending",
  "saved": false,
  "count": 1,
  "conversation_id": "00000000000000000000000000000000",
  "batch_id": "0123456789abcdef0123456789abcdef",
  "review_url": "/#review=00000000000000000000000000000000&batch=0123456789abcdef0123456789abcdef",
  "images": [
    {
      "key": "phase_diagram",
      "id": "fedcba9876543210fedcba9876543210",
      "url": "/api/family-note/images/fedcba9876543210fedcba9876543210",
      "filename": "phase_diagram.png",
      "mime": "image/png",
      "size": 45120
    }
  ]
}
```
- `images` 字段仅在本次提交附带了新研究记录插图时返回；`attachments` 字段仅在提交 `sample_attachments` 时返回（包含每项的 `key`、`id`、`collection`、`filename`、`mime`、`size`、`is_image`）；文件在网页人工确认前**不会**正式写入样品目录或 `family_images`。
- `Cache-Control: no-store`，绝不返回 `proposal.token` 或 `undo_token`。
- 所有新提交共享一个置顶审核会话。每次提交的 `batch_id` 独立，不会覆盖其他待确认卡片。请使用返回的完整 `review_url`，仅凭 `conversation_id` 无法定位到该批次。
- 卡片签名有效期 **30 分钟（1800 秒）**；确认后撤销有效期同样为 **30 分钟**。取消或过期后，暂存插图会自动清理。

---

## 4. 样品 `operations` 字段 Schema 与硬性限制

### 外层数组与对象约束
- `operations`：数组，长度 **1–10**；同批不允许出现重复 `sample_id`（`strip()` 后去重校验）。
- 每项必须严格包含且仅包含 3 个键：`operation`、`sample_id`、`changes`：
  - `operation`：`"create"` 或 `"update"`（不支持 `"delete"`）。
  - `sample_id`：非空字符串，`strip()` 后长度 **≤ 120**，不能为 `"."` 或 `".."`，不能包含 `/`、`\`、`\x00`。
    - `create`：已存在返回 `409`；未提供 `status` 时默认 `2`（待定）。
    - `update`：不存在返回 `404`；局部补丁（省略字段保留原值）；若提交后与原记录无任何字段变化返回 `400`。
- 整批校验原子性：任意一项触发 `400`/`404`/`409`，整批拒绝且不创建会话或卡片。

### `changes` 允许字段清单（严格白名单，未知键返回 `400`）

| 字段 | 类型 | 限制与规则 |
| :--- | :--- | :--- |
| `family` | `string` | `strip()` 后 ≤ **120** 字符；`""` 清空；**`"unclassified"` 为保留值（`400`）** |
| `parent_compound` | `string` | 去除首尾空白后最多 120 个字符，`""` 清空，更新时省略保留原值。禁止写入 `null` 或 `"unclassified"` |
| `dopants` | `string[] \| null` | `null` = 未分类/未知；`[]` = 明确未掺杂；元素数组须为有效元素周期表符号（服务端规范大小写、去重并按字典序排序）；传字符串或无效符号返回 `400` |
| `tags` | `string[]` | **全量替换**；最多 **50** 项，每项非空且 `strip()` 后 ≤ **60** 字符；自动保序去重；传 `null` 返回 `400` |
| `target_product` | `string` | ≤ **20,000** 字符 |
| `growth_method` | `string` | ≤ **20,000** 字符（简短方法名，如 `Flux`、`CVT`、`Solid-state`） |
| `actual_product` | `string` | ≤ **20,000** 字符（仅据实际观察/表征填写，不可从目标产物或成功状态推断） |
| `growth_process` | `string` | ≤ **20,000** 字符（中文生长流程/温控制度） |
| `growth_process_en` | `string` | ≤ **20,000** 字符（英文生长流程；修改中文时勿随意覆盖英文，反之亦然） |
| `results` | `string` | ≤ **20,000** 字符（中文结果） |
| `results_en` | `string` | ≤ **20,000** 字符（英文结果） |
| `notes` | `string` | ≤ **20,000** 字符 |
| `status` | `int` | 严格整数 `0`–`4`：`0` 失败、`1` 成功、`2` 待定、`3` 生长中、`4` 生长完成（不可传布尔值或字符串） |
| `has_electric` | `int` | `0` 或 `1`（电学测量） |
| `has_magnetic` | `int` | `0` 或 `1`（磁性测量） |
| `has_specific_heat` | `int` | `0` 或 `1`（比热测量） |
| `has_xrd` | `int` | `0` 或 `1`（XRD） |
| `has_edx` | `int` | `0` 或 `1`（EDX） |
| `has_pdf` | `int` | `0` 或 `1`（PDF 文件） |
| `sintering_start` | `string` | 系统本地时间 `YYYY-MM-DDTHH:MM`（**严禁带时区偏移或 `Z`**）；`""` 清空 |
| `sintering_duration` | `number \| null` | 有限数值 `0 <= x <= 9999`（小时），或 `null` 清空 |
| `element_ratios` | `object[]` | **全量替换**；长度 **1–118**；每项严格含 `{"element": "<符号>", "ratio": <0 < r <= 150>, "is_reference": <bool>}`；元素不可重复；**恰有 1 项 `is_reference: true`** |
| `reference_mass` | `number` | 有限数值 `0 < m <= 50`（参考元素克数）；服务端自动重算 `actual_masses` |

**禁止直接提交的派生字段**（提交会返回 `400`）：
- `status_auto`（只读，返回 `true` 表示按有效起止时间自动显示 2 / 3 / 4。只改时间时省略 `status`，手动指定 0 / 1 / 4 会停止跟踪）
- `sintering_end`（由服务端根据 `sintering_start` + `sintering_duration` 自动计算）
- `actual_masses`（由服务端根据 `element_ratios` + `reference_mass` + 摩尔质量表自动计算）
- `id`、`created_at`、`updated_at`、`is_successful`（改状态用 `status`）

> **称量质量计算联动说明**：若仅更新 `element_ratios` 而未传 `reference_mass`，服务端会尝试复用该参考元素原有的称量质量；若无法复用则自动清空 `actual_masses`，绝不编造质量。

---

## 5. 体系研究记录 `family_note` Schema 与硬性限制

### 允许键清单
必须包含：`family`、`version`、`operation`、`new_text`；仅当 `operation == "replace"` 时提供 `old_text`（其他操作不可传非空 `old_text`）。

| 字段 | 规则 |
| :--- | :--- |
| `family` | 已存在的体系名（须至少有 1 个样品或已有研究记录，否则 `404`）；≤ 120 字符，不能为 `unclassified` |
| `version` | 必须与 `GET /api/families/<family>` 返回的 `version` 完全一致，否则 `409`（即便该体系尚无历史版本、`id: null`，服务端也会返回空基线对应的 `version`） |
| `operation` | `create` / `append` / `replace` / `rewrite` |
| `old_text` | 仅 `replace` 必填：非空字符串，必须在当前 `content` 中**字面出现且仅出现 1 次**（0 次或 ≥2 次均报 `400`） |
| `new_text` | 字符串 ≤ **100,000** 字符；`create`/`append`/`rewrite` 时不可为空白；最终生成的完整正文也必须 ≤ **100,000** 字符且与原正文不同 |

### 四种操作语义
- `create`：仅当当前 `content == ""` 时允许（已有正文报 `409`）。
- `append`：将 `new_text` 追加至文末；若当前正文非空，服务端自动在中间插入 `\n\n`（无需在 `new_text` 开头多加空行）。
- `replace`：将正文里唯一匹配的 `old_text` 替换为 `new_text`（允许 `new_text` 为 `""` 以删除指定片段）。
- `rewrite`：整篇替换为 `new_text`（仅在用户明确要求重写全文时使用）。

### 独立插图上传与读取规则
- **读取已有插图**：从 `GET /api/families/<family>` 的 `content` 中提取 `/api/family-note/images/<32位十六进制ID>`，使用只读或读写令牌 `GET`/`HEAD` 下载；仅当前正文引用的插图可下载（仅存于历史版本的插图返回 `404`）。
- **随提案上传新插图**：
  1. 在 `family_note.new_text` 中以字面 ASCII 的 Markdown 图片语法引用占位符，例如 `![相图](upload://phase_diagram)`（同一占位符可在正文中重复引用，亦支持引用式链接 `[ref]: upload://phase_diagram`，不支持反斜杠转义或 HTML 实体编码）；
  2. 以 `multipart/form-data` 提交表单字段 `payload`（JSON）及与占位符同名的文件字段 `phase_diagram`（1–8 张静态 PNG / JPEG / WebP，单张 ≤ 12 MB、≤ 1200 万像素；辅助脚本只做基础文件、字段名与大小检查，最终 Markdown 占位符匹配由服务端统一校验）；
  3. 服务端按 EXIF 纠正方向、剥离元数据并重编码，分配全新 32 位随机 ID 并将 `upload://<key>` 替换为 `/api/family-note/images/<id>`（展开后正文仍须 ≤ 100,000 字符）；
  4. 图片先存入暂存表 `proposal_images`，仅已登录网页操作者在审核卡片中可预览（`/api/chat/proposal-images/<id>`）；点击「确认保存」后，插图与新版本正文在同一事务内原子写入 `family_images` 和 `family_versions` 并清理暂存副本；取消或 30 分钟过期后自动清理，不污染 `family_images`。
  5. 修改正文时可同时保留该体系已有的 `/api/family-note/images/<已有ID>` 引用，仍严禁编造或跨体系引用其他体系的图片 ID（提交即报 `400`）。

### 网页 Markdown 渲染规范
- 样品双向链接：`[[精确样品编号]]`（支持 1–120 字符，含空格、小数点、中文；不要写在反引号/代码块内）。
- 数学公式：`$...$`（行内，定界符紧邻内容不留空格）与 `$$...$$`（行间），KaTeX MathML 渲染。
- 任务清单：`- [ ]` / `- [x]`（只读复选框）。
- 安全限制：禁用原始 HTML（`html: false`），站内插图统一使用 `/api/family-note/images/<32位十六进制ID>`，不加载外站图片，外链仅放行 `http://`、`https://`、`mailto:`。

---

## 5.5 已有样品追加附件 `sample_attachments` Schema 与硬性限制

必须以 `multipart/form-data` 提交，`payload` JSON 仅允许 `{"sample_attachments": {"sample_id": "...", "items": [...]}}`：

| 字段 | 规则 |
| :--- | :--- |
| `sample_id` | 必须为已保存样品的精确编号（不存在返回 `404`；新建样品须先在网页确认保存后再传附件） |
| `items` | 数组，长度 **1–10**；每项严格含 `{"key": "<字段名>", "collection": "<分区>"}` |
| `items[].key` | 匹配 `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`（不可为 `payload`，不可重复），必须与 multipart 文件字段名严格一一对应 |
| `items[].collection` | 仅允许 `photos`、`xrd_images`、`edx_images`、`data_files`、`other_files` |

- **文件限制**：每个文件非空且 ≤ **25 MB**，整笔 multipart ≤ **100 MB**；`photos` 和 `edx_images` 校验为有效栅格图片（PNG / JPEG / WebP / GIF / BMP / TIFF，≤ 3200 万像素）；`xrd_images`、`data_files`、`other_files` 允许非图片原始数据/PDF 等附件并保留原文件内容。
- **暂存与审核**：待确认文件存于暂存目录 `_proposal_attachments` 并由 `proposal_attachments` 索引；仅登录网页操作者在审核卡片可通过 `/api/chat/proposal-attachments/<id>` 预览图片或下载文件（外部令牌访问返回 `403`）。
- **确认与撤销**：点击「确认保存」后才写入样品对应子目录、生成缩略图、登记附件表并同步 `has_xrd` / `has_edx` / `has_pdf` 标记；30 分钟内支持撤销（移除本批新增附件并仅在无同类残留时回滚由本批首次置位的标记；若对应 EDX 图像已被识别或部分附件已被删除则撤销返回 `409`）。取消、确认或过期后暂存文件自动清理。

---

## 6. 常见 HTTP 错误码与处理方式

| 状态码 | 常见原因 | 处理方式 |
| :---: | :--- | :--- |
| `400` | 未知字段、空变更、超过批次/字符/标签/图片或附件数量与大小像素上限、空文件、动态图/损坏图、`photos`/`edx_images` 上传非图片、`upload://<key>` 或 `items[].key` 与上传文件字段名不匹配、写入 `family="unclassified"`、`parent_compound="unclassified"` 或 `parent_compound=null`、引用无效或跨体系插图 ID、元素符号无效、`replace` 的 `old_text` 匹配 0 次或多次、混合提交多种顶层键、以 JSON 提交 `sample_attachments` 或以 multipart 提交 `operations` | 修正载荷或上传文件后重试；`replace` 不唯一时补充前后文行 |
| `401` | 令牌缺失、错误、已轮换或未在服务端 `config.py` 启用；或调用 `POST /api/proposals` 未带 Bearer 头 | 检查令牌配置与环境变量，切勿在回复中输出密钥 |
| `403` | 用只读令牌（或与只读相同的读写令牌）调 `POST /api/proposals`；或尝试直接写库、删除、直传样品附件接口、触发 EDX 识别、重命名或合并体系及母体、查看历史版本、读取暂存预览文件（`/api/chat/proposal-images/*`、`/api/chat/proposal-attachments/*`）、代为确认 | 确认读写令牌与只读令牌不同；样品附件须通过 `POST /api/proposals` 提交审核，其他超出权限的操作引导用户到网页端执行 |
| `404` | 样品不存在、附件类别/ID 不匹配、附件文件缺失、研究记录插图不存在/未确认/仅存于历史版本、或体系不存在（无样品且无记录） | 先检索核对编号/体系名或当前研究记录正文；写研究记录前须先让该体系至少有一个已确认保存的样品 |
| `409` | `create` 样品编号已存在；或 `family_note` 的 `version` 已过期 / `create` 时体系已有正文 | 重新读取最新样品或 `GET /api/families/<name>` 刷新 `version` 后重新构造提案 |
| `413` | 整笔 multipart 请求超过服务端 100 MB 上限 | 压缩图片或拆分为多次提交 |
