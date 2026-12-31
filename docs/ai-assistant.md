# AI 样品助手

桌面（宽度大于 1350 px）使用最右侧独立面板，可收起。拖动面板左侧分隔条可调节宽度，也可聚焦后用左右方向键调节、Home / End 跳至最小 / 最大宽度，双击恢复默认 360 px。宽度范围为 320～720 px，最多占窗口的 40%，本浏览器会记住最后一次调整。手机和平板显示底部浮动入口，点击后展开底部抽屉，不挤压已有表单。支持中英文界面。

回复会随生成逐步显示，支持 Markdown。生成时可点击“停止”，恢复本次输入和待发送附件。完整回复保存到会话。

## 配置与数据范围

聊天使用 `config.py` 中独立的 `AI_CHAT_API_KEY`、`AI_CHAT_BASE_URL`、`AI_CHAT_MODEL`，可单独选择接口和模型。EDX 识别及手动翻译继续使用原有 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL`。

已有部署需在 `config.py` 中补充以下三项，填写聊天服务的实际配置后重启 Python 进程：

```python
AI_CHAT_API_KEY = "sk-your-chat-api-key-here"
AI_CHAT_BASE_URL = "https://api.openai.com/v1/"
AI_CHAT_MODEL = "gpt-4o"
```

网页聊天要求模型接口支持 OpenAI 兼容的 Chat Completions 工具调用和流式输出。解读图片还需支持图像输入。密钥只在服务端使用。接口失败时显示当前聊天服务的错误。

使用聊天会把当前会话的近期对话、当前选中的已保存样品及工具读取到的样品字段发送给所配置的模型服务。请求解读图片时，还会发送被读取的图片内容；普通文字查询不自动发送图片。不会发送未保存的表单草稿、非图片附件内容、本地文件路径或确认 / 撤销凭据。

## 体系研究记录

查看研究记录时，聊天上下文携带 `selected_family`。模型可通过工具读取该体系已保存的正文，未保存草稿不会发送。可以问“根据最近五个样品整理本体系的测量进展”，或要求“把这段进展追加到当前研究记录”。修改前必须在本轮先读取记录。追加自动分段，局部替换要求原文唯一匹配。确认和撤销各自检查会话、签名、有效期与当前版本，正文和卡片状态在同一事务更新。撤销以新版本保留修改前正文。首次创建的撤销会恢复为空正文。

网页使用 `GET /api/family-note?name=NiBiTe` 获取当前正文，`PUT` 带上返回的 `ETag` 作为 `If-Match`，提交 `{"content":"..."}` 或 `{"restore":版本号}`。`GET /api/family-note/history?name=NiBiTe` 返回历史列表，追加 `&id=版本号` 并携带当前 `If-Match` 可查看旧版和逐行差异。删除仅限零样品体系，使用同路径 `DELETE /api/family-note?name=NiBiTe` 并校验版本。上述接口均需要网页登录。重命名及合并用体系列表返回的 `count` 和 `version` 填写 `source_count`、`target_count`、`source_version`、`target_version`。无记录时版本为 `null`，目标已存在时须显式提交 `merge: true`。

## 外部程序只读访问

外部 AI 或脚本可用独立的 `READ_ONLY_API_TOKEN` 直接查询样品。使用以下命令生成随机令牌，将输出作为字符串填入服务器的 `config.py`，再重启 Python 进程。

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

```python
READ_ONLY_API_TOKEN = "粘贴刚生成的令牌"
```

默认空值或旧配置缺少此项时，令牌访问关闭。更换令牌并重启后，旧令牌失效；设为空字符串并重启可关闭。需要新旧令牌同时有效时，可写成字符串列表，例如 `READ_ONLY_API_TOKEN = ["旧令牌", "新令牌"]`，列表中每把令牌权限相同；若同一令牌同时配置在只读与读写两项中，须从两处均移除并重启才能彻底撤销（仅从只读列表移除会使其转为读写权限）。

| 方法与路径 | 返回内容 |
| --- | --- |
| `GET /api/families` | 所有体系，包括零样品的研究记录，每项含 `name`、`count` 和 `version` |
| `GET /api/families/<体系名>` | 当前正文 `content` 与版本信息，未建记录的已知体系返回空正文，未知体系返回 404 |
| `GET /api/family-note/images/<图片 ID>` | 下载当前研究记录正文中引用的独立插图（仅限当前版本已引用插图；未确认暂存图与仅存于历史版本的插图返回 404） |
| `GET /api/samples?q=关键词` | 搜索已保存样品，可搜索编号、产物、结果、生长流程、方法、备注、体系、母体化合物、掺杂和标签，省略 `q` 不限制关键词 |
| `GET /api/samples/<编号>` | 样品详情和附件元数据，每条附件记录提供相对本站的 `download_url` |
| `GET /api/samples/<编号>/attachments/<类别>/<附件 ID>` | 以原文件名下载样品附件。类别与详情里的分组一致，包括 `photos`、`edx_images`、`xrd_images`、`data_files` 和 `other_files` |

样品列表和 AI 的 `search_samples` 可组合使用 `family`、`parent_compound`、`dopant`、`tag` 精确筛选。例如 `GET /api/samples?family=NiBiTe&dopant=Co` 同时匹配 Co 单掺和 Co + Fe 共掺。缺省或空字符串表示不限，`family=unclassified` 匹配尚无体系的记录，体系名保留此关键字。`dopant=unclassified`、`undoped`、`multi` 分别匹配掺杂未知、明确未掺杂、至少两种掺杂元素。

母体支持独立检索，例如 `GET /api/samples?parent_compound=PrB4`。`parent_compound=unclassified` 只匹配未指定母体的记录。研究记录、历史、插图及 `selected_family` 均按完整体系共享。

AI 读取、内置提案和外部 `POST /api/proposals` 支持 `family`、`parent_compound`、`dopants`、`tags`。体系和母体各限 120 个字符。母体去除首尾空白后存储，传 `""` 清空，不可写入 `unclassified`。母体和掺杂相互独立，只按操作者明确指示分组。信息不足时保留原值并询问，不从目标、化学式或固溶关系推断。每个样品最多 50 个标签，每个标签最多 60 个字符。元素须在摩尔质量表中，保存时规范大小写、去重并排序。掺杂未知为 `null`，明确未掺杂为 `[]`。不得依据助熔剂或配料差异自动判定掺杂。旧客户端省略这些字段时保留原值。每批最多 10 个样品，逐个确认后才写入。向提案写入 `parent_compound=null` 或 `parent_compound="unclassified"` 会导致整批返回 `400`。

体系和母体的重命名、合并仅限登录后在网页「材料体系管理」中执行。只读和读写令牌访问 `POST /api/families/rename` 或 `POST /api/families/parents/rename` 均返回 `403`。

AI 搜索每页返回 20 条摘要，`total`、`status_counts`、`undecided` 和 `success_rate` 均按全部命中样品计算。状态键 0 到 4 依次为失败、成功、待定、生长中、生长完成。后三种计为未判定。成功率为成功数除以成功与失败数之和，取值 0 到 1，没有已判定样品时为 `null`。

升级后，已有的只读令牌可读取体系列表、当前研究记录及当前正文引用的独立插图，不能读取历史版本或仅存于历史版本的插图。上述接口也接受 `HEAD`。已启用的只读令牌在升级后即可下载样品附件，包括 `.dat`、CSV、PDF 和图片。下载时用同一令牌请求详情返回的 `download_url`。样品、类别或附件 ID 不匹配，或原文件已缺失时返回 `404`。其他路径及写入方法返回 `403`，包括聊天、待确认暂存插图预览、导出和直接访问 `/uploads/`。Bearer 令牌无效、配置类型错误或功能关闭时返回 `401`。带有 Bearer 请求头的请求始终按令牌校验和限权，包括同时带有网页登录 Cookie 的请求。

`Basic` 等其他认证 scheme 沿用网页的密码登录与 Cookie 验证，兼容前置 HTTP Basic Auth 反向代理透传的 `Authorization` 头。反向代理负责验证 Basic 凭据，样品 API 仍需网页登录。只读响应中的附件元数据包含 ID、文件名、上传时间、EDX 识别数据和排序等字段。

把 `CRYSTAL_READ_TOKEN` 环境变量设为生成的令牌，将示例域名替换为服务器的 HTTPS 地址。每次请求在 `Authorization` 请求头中发送令牌。

```bash
curl 'https://your-domain.example/api/families/NiBiTe' -H "Authorization: Bearer $CRYSTAL_READ_TOKEN"

curl --get 'https://your-domain.example/api/samples' \
  --data-urlencode 'q=NbRhTe4' \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN"

curl 'https://your-domain.example/api/samples/H041' \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN"

# 假设详情中 data_files 下所需文件的 ID 为 7
curl --fail 'https://your-domain.example/api/samples/H041/attachments/data_files/7' \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN" --output measurement.dat
```

如果希望让外部 AI Agent 直接按规范调用上述只读接口及下载附件，可配合仓库内置的[外部 Agent Skill](../skills/crystal-manager/SKILL.md)使用。

## 外部程序提交写入方案

在服务器运行 `python -c "import secrets; print(secrets.token_urlsafe(32))"`，用新生成的值设置 `config.py` 中的 `READ_WRITE_API_TOKEN`，然后重启服务。不要复用登录密码、模型密钥或只读令牌。空值或未配置时关闭。两把令牌相同时仅有读取权限。读写令牌可单独启用。需要新旧读写令牌同时有效时，把 `READ_WRITE_API_TOKEN` 写成字符串列表，例如 `["旧令牌", "新令牌"]`；任一令牌与只读令牌相同即只保留只读权限。

读写令牌具有上节列出的全部读取能力，另外允许 `POST /api/proposals`。外部 AI 或脚本直接提交结构化 JSON（或以 `multipart/form-data` 提交附带 1–8 张独立插图的研究记录提案，或为已有样品追加 1–10 个附件的 `sample_attachments` 提案），服务器无需调用模型。不能直接保存、删除、直传样品附件端点、触发 EDX 识别、合并、查看会话或待确认暂存文件、确认或撤销，即使同一请求附带登录 Cookie。

### 样品

将调用端的环境变量 `CRYSTAL_WRITE_TOKEN` 设为读写令牌，仅通过 HTTPS 请求头发送。下面演示同时新建和修改样品。

```bash
curl 'https://your-domain.example/api/proposals' \
  -H "Authorization: Bearer $CRYSTAL_WRITE_TOKEN" \
  -H 'Content-Type: application/json' \
  --data '{"operations":[
    {"operation":"create","sample_id":"H043","changes":{"target_product":"NbRhTe4","growth_process":"1000 度退火"}},
    {"operation":"update","sample_id":"H042","changes":{"sintering_duration":72}}
  ]}'
```

每批 1 到 10 个不同编号，沿用内置助手 `propose_sample_changes` 的字段、配比校验及质量计算规则。任一项无效时整批不生成卡片。修改前可先读取 `GET /api/samples/<编号>`。省略字段保持原值。

### 体系研究记录

此功能仅在已安装体系研究记录模块的版本中可用。没有该模块时，提交 `family_note` 返回 400，样品方案不受影响。先读取 `GET /api/families/NiBiTe`，将返回的 `version` 填入下方示例。一次请求仅提交一份记录方案。

```json
{"family_note":{"family":"NiBiTe","version":"替换为读到的版本哈希","operation":"append","new_text":"检查 [[H043]] 的 EDX 数据。"}}
```

支持 `create`、`append`、`rewrite` 和 `replace`。局部替换还需要唯一匹配的 `old_text`。版本不匹配时返回 409。

如需同时上传独立插图，可使用 `multipart/form-data` 提交文本字段 `payload`（上述 JSON）及 1–8 个图片文件字段（静态 PNG / JPEG / WebP，单张 ≤ 12 MB、≤ 1200 万像素，总请求 ≤ 100 MB），并在 `family_note.new_text` 中用 `upload://<字段名>` 引用，例如：

```bash
curl 'https://your-domain.example/api/proposals' \
  -H "Authorization: Bearer $CRYSTAL_WRITE_TOKEN" \
  -F 'payload={"family_note":{"family":"NiBiTe","version":"替换为读到的版本哈希","operation":"append","new_text":"![相图](upload://fig1)"}}' \
  -F 'fig1=@phase.png'
```

服务端验证并重编码每张图片、分配全新 32 位随机 ID 并将 `upload://<字段名>` 替换为 `/api/family-note/images/<id>`，先存入暂存表 `proposal_images`。在网页置顶审核卡片中，已登录操作者可通过 `/api/chat/proposal-images/<id>` 预览全部待上传插图；确认保存时插图与正文在同一事务内原子写入 `family_images` 和 `family_versions` 并清理暂存副本；取消或 30 分钟过期后自动清理。确认前外部令牌无法下载暂存插图。

### 样品附件

外部程序也可以通过 `POST /api/proposals` 的 `multipart/form-data` 为**已保存的样品**提交追加附件提案（仅追加，不删除已有附件，也不自动触发 EDX 识别）：

- 文本字段 `payload` 为 UTF-8 JSON：`{"sample_attachments":{"sample_id":"H042","items":[{"key":"f1","collection":"photos"},{"key":"f2","collection":"data_files"}]}}`。
- 每批 1–10 个文件，单个文件 ≤ 25 MB、整笔请求 ≤ 100 MB；`collection` 支持全部 5 个附件区（`photos`、`xrd_images`、`edx_images`、`data_files`、`other_files`），其中 `photos` 与 `edx_images` 校验为有效栅格图片（PNG / JPEG / WebP / GIF / BMP / TIFF，≤ 3200 万像素）。
- 待确认文件先保存在上传目录的 `_proposal_attachments` 暂存区并记录在 `proposal_attachments` 表，仅已登录网页操作者可在审核卡片通过 `/api/chat/proposal-attachments/<id>` 预览或下载（外部令牌访问返回 `403`）。
- 网页点击「确认保存」后才写入目标样品目录并登记数据库（同步更新 `has_xrd` / `has_edx` / `has_pdf` 标记并生成缩略图）；30 分钟内支持一键撤销（删除本批刚写入的附件并回滚由本批首次置位的标记；若对应 EDX 图片已完成识别或部分附件已被删除则拒绝撤销）。取消、确认或过期后暂存文件自动清理；备份与恢复同样包含未过期的暂存附件并自动排除已过期暂存文件。

```bash
curl 'https://your-domain.example/api/proposals' \
  -H "Authorization: Bearer $CRYSTAL_WRITE_TOKEN" \
  -F 'payload={"sample_attachments":{"sample_id":"H042","items":[{"key":"f1","collection":"photos"},{"key":"f2","collection":"data_files"}]}}' \
  -F 'f1=@crystal.jpg' \
  -F 'f2=@ppms.dat'
```

### 人工审核

成功提交返回 HTTP 202、`state: pending`、`saved: false`、卡片数 `count`、共享的 `conversation_id`、本次的 `batch_id` 和站内相对链接 `review_url`。请把完整的 `review_url` 与服务地址组合后交给操作者，保留其中的 `&batch=...`，勿附带令牌。重复提交会产生新批次。

首次提交后，历史列表会置顶「外部 AI · 修改审核」，显示所有批次中尚未过期的待确认卡片数。登录后打开链接可直达对应批次，也可以刷新历史列表查看最新提交。每页最多 5 批，每批的卡片一起显示。新批次不会替代旧卡片，每张卡片仍需逐一确认，30 分钟后过期。不同批次修改同一份数据时，先保存的改动会触发其他旧方案的版本冲突保护。

审核会话不能发送聊天消息或整段删除，内容不会进入普通对话的模型上下文。升级前的独立审核会话和原链接保持有效，不迁移旧记录。

逐卡核对差异，30 分钟内点击确认才写入。确认时数据已变更会阻止保存。保存后可在网页按原规则撤销。更换或关闭令牌会阻止后续请求，已提交的待确认卡仍可由操作者取消或等待过期。

### 外部 Agent Skill

仓库在 `skills/crystal-manager/` 提供了面向外部 AI Agent（如 Codex、Claude Code、Antigravity 等）的独立 Skill，与网页内置助手自动加载的 [`ai_skills/sample-management.md`](../ai_skills/sample-management.md) 相互独立：

- [`skills/crystal-manager/SKILL.md`](../skills/crystal-manager/SKILL.md)：外部双令牌权限边界、批量整理节奏与安全规范
- [`skills/crystal-manager/references/api-and-limits.md`](../skills/crystal-manager/references/api-and-limits.md)：全部只读/提案接口、字段 Schema、硬性上限与错误码速查
- [`skills/crystal-manager/references/examples.md`](../skills/crystal-manager/references/examples.md)：脱敏教学示例（检索筛选、批量分类、新建样品与研究记录编辑）
- [`skills/crystal-manager/scripts/crystal_api.py`](../skills/crystal-manager/scripts/crystal_api.py)：基于 Python 3 标准库的零依赖跨平台 CLI（默认强制 HTTPS、禁止自动重定向转发令牌、下载默认防覆写）

## 上传与解读图片

点击聊天框的“添加图片”可多选图片，也可将剪贴板图片粘贴到输入框。发送前显示缩略图 / 文件名，可单独移除；只发图片时默认请求解读。手机和平板同样可从系统图片选择器添加。失败后保留输入和待发送图片，便于重试。

直接上传的图片在请求成功后保存为聊天用 JPEG 副本（纠正方向、透明背景转白、最长边不超过 2048 px、首帧 / 首页），随共享会话展示，支持刷新或换设备后追问；不作为样品附件添加。Base64 编码不存入数据库。聊天图片保存在上传目录的 `_chat_images` 下，图片索引在 SQLite 的 `chat_images` 表；完整备份及后续增量均包含它们。未发送的图片草稿不保存。

也可要求“解读当前样品的 EDX 图片”“查看 CG-001 的实物照片”“比较 CG-001 和 CG-002 的 XRD 图片”。助手先列出已有图片，再按样品编号、附件区和图片 ID 读取。支持实物照片、EDX、XRD，以及数据 / 其他附件区中的图片。

支持 PNG、JPEG、WEBP、GIF、BMP 和 TIFF，每轮上传及工具读取合计最多 10 张，单图最多 20 MB、2500 万像素；上传请求总大小最多 100 MB。发送前在内存中处理方向和透明背景，最长边缩至不超过 2048 px，使用首帧 / 首页；样品原图不修改。PDF、原始 XRD 数据、文本等非图片附件不通过此工具读取。

回复末尾注明本轮成功读取的图片来源、ID 和原文件名。历史保留解读文字及这些引用，后续追问时可重新读取本会话的聊天图片或样品原图。模型仅看到近期上下文，过早的引用不在上下文时需重新发送或明确指定样品图片。

图片解读本身不修改样品，也不覆盖 EDX 区已有识别数据。要求把观察写入备注 / 结果时，先展示具体变更，逐样品确认后才保存。看不清的标注会说明不确定性；图像解读不能代替原始数据分析或实验结论。

## 新建会话与历史会话

- 对话、确认卡及取消 / 保存 / 撤销状态保存在现有 SQLite 数据库中。当前系统使用共享登录密码，**所有已登录设备共享历史**，可换设备继续会话。
- 刷新页面后恢复该浏览器上次打开的会话；新设备默认打开最近更新的会话。浏览器仅记住会话编号，对话内容从服务端读取。
- 点击“新建会话”建立空白会话，旧会话继续保留。通过“历史会话”选择旧记录，标题采用首条用户消息，并显示更新时间。
- 点击历史列表旁的刷新按钮，读取其他设备的最新内容。多个设备同时更改同一会话时会检查版本，冲突时刷新后再继续。
- 点击历史列表旁的“删除”，确认后删除当前选中的会话。删除对所有已登录设备生效，包含聊天记录、操作卡片及上传到聊天的图片；已保存的样品和样品附件保留。删除也会移除该会话中的确认 / 撤销入口，此操作不能在聊天界面撤销。
- 删除后打开最近的其他会话；没有其他历史时自动新建空白会话。其他设备刷新或重新打开页面时，会切换到可用会话。删除时校验会话版本，拒绝删除其他设备刚更新的内容；正在保存或撤销样品的会话须处理结束后再删除。
- 未删除会话的完整历史持续保留；模型只读取当前会话最近最多 30 条、合计不超过 60000 字符的对话上下文。较长消息会截断供模型读取，页面中的原文保留。
- 请求成功后，用户消息和回复一起保存。生成期间刷新页面，可等服务端完成后点击“刷新会话”读取结果；未发送的输入草稿不保存。

启动时自动为现有数据库创建会话表，无需新增配置。完整及每日增量中的数据库快照都包含聊天会话、消息和确认 / 取消 / 保存 / 撤销状态；恢复按“完整备份 + 后续增量”执行，期限仍以原生成时间计算，恢复不会续期。详见[备份与恢复](backup-and-restore.md)。此功能从升级后开始记录，之前只在页面内存中的聊天不会自动补录。

会话删除及聊天图片的删除会随之后的增量备份保存。已有备份保留各自时间点的数据；恢复到删除前的备份时间点会恢复当时的会话和图片。

## 操作示例

- 查询：“查找所有 FeSe 样品”“查看当前样品的生长流程”。
- 多编号查询：“比较 CG-001、CG-002 的生长流程和元素比例”。支持按编号、目标产物、备注、中英文结果及生长流程关键词检索，每页 20 条；附件内容不参与检索。
- 新建：“新建 CG-2026-007，目标产物 FeSe，Fe:Se = 1:1，Fe 为参考元素，质量 0.5 g”。
- 批量新建：“新建 CG-008、CG-009，目标产物均为 FeSe，其他先留空”。
- 制度：“把当前样品的保温阶段改成 24 小时，保留其他步骤”。
- 时间：“把 CG-2026-007 的开始烧制时间设为 2026-10-20 09:00，耗时 72 小时”。
- 配比：“把当前样品的 Fe:Se 摩尔比改为 1:2，保留原有参考元素和参考质量”。
- 批量修改：“把 CG-001、CG-002 的烧制耗时均改为 72 小时，保留其他字段”。
- 测量标记：“将 CG-001 标记为已做比热测量”，或“取消 CG-001 的比热测量标记”；仍需核对确认卡后保存。

编号或指令有歧义时，助手应先询问。中英文生长流程和结果分别保存；不要求翻译时保留另一语言。当前样品指已保存的选中记录，新建表单草稿不作为已保存样品读取。

`growth_method`（生长方法）是独立的自由文本字段，记录自助熔剂法、CVT、固相法等方法；`growth_process` 继续记录详细温度程序。`actual_product`（实际产物）记录实际得到的产物，与 `target_product`（目标产物）分开，不能根据目标或成功状态自动填写。两者均支持文字检索、确认卡修改和撤销。旧数据库启动时自动加空字段，保留已有记录；旧客户端未提交这两个字段时保留其已存值。单样品 Word 报告、CSV、PPTX 和数据库备份均包含新字段；中英文导出按原文保留这两个字段。

## 每次写入都需要操作者确认

1. AI 调用读取工具了解目标样品，再生成新建或修改方案。支持一次最多 10 个明确编号，也可混合新建和修改；每个样品对应独立确认卡，此时样品数据库不变。
2. 确认卡展示样品编号、各字段修改前后的值，以及程序计算的结束时间、称量质量。
3. 操作者点击该卡片的“确认保存”，服务端才保存签名方案中的精确值。每个新方案都需要重新确认，在聊天中说“已确认”“不必询问”不能跳过确认。
4. “取消”会持久停用该卡片。同一普通聊天会话中成功生成的后续回复会替代旧待确认方案。新建 / 切换会话或收起面板均不写入样品，旧会话仍可打开。
5. 方案 30 分钟后失效。样品被其他操作修改后，旧方案会被拒绝，须重新读取并生成方案。相同方案不能重复应用。

批量方案需全部通过参数校验才会展示，重复编号、编号已存在或待修改样品缺失时会先反馈问题。保存、取消和撤销则按卡片分别执行；确认一张卡不会保存其他样品，一个样品的版本冲突也不会阻止其他卡片。请先处理完当前批次，再发送下一条消息，以免剩余待确认卡被后续回复替代。刷新或换设备可继续处理同一批次，原有历史及备份格式不变。

比例更新会用已有参考元素质量重新计算称量质量；若无参考质量则清空称量质量，等待以后计算，不编造称量值。派生变更也必须在确认卡中列出。烧制结束时间由本地开始时间加耗时计算。

确认成功后刷新样品列表，保留当前表单草稿。重新点击样品列表可查看保存后的数据；在此之前继续保存旧表单可能覆盖新的值，应先核对。

## 撤销已保存操作

保存成功后，同一张确认卡显示“撤销本次保存”。点击后会说明撤销影响，再点击“确认撤销”才执行；“保留变更”不会写入。

- 撤销修改：恢复该次保存前的样品字段，包括生长流程、烧制时间、元素比例及称量质量；保留附件。
- 撤销新建：删除刚创建的记录。记录若已有后续修改或附件，则拒绝撤销，避免删除后续工作。
- 撤销凭据与原聊天会话绑定，其他已登录设备也可打开原卡片并确认撤销。保存后 30 分钟内有效；记录已变化或已撤销时拒绝执行。
- 原有 To Do 提醒时间随样品恢复；撤销新建或新增烧制时间时取消相应提醒。外部服务失败会明确提示样品已撤销、提醒需手动处理。
- 撤销后刷新列表并保留当前表单内容；若当前选中的是已撤销的新建记录，其表单转为未保存草稿。

刷新、关闭页面或新建会话后，可从历史恢复操作卡片；原来的 30 分钟期限不会重置。过期按钮停用。服务端会记录处理中的状态，防止多台设备重复执行；若显示结果未确认，应重新读取样品核对。

## 给模型的操作技能

[`ai_skills/sample-management.md`](../ai_skills/sample-management.md) 会在每次聊天时作为系统操作说明加载，包含读取、新建、制度、时间、比例、质量及确认规则。工具定义和边界校验在 `ai_chat.py`：

| 工具 / 接口 | 行为 |
| --- | --- |
| `search_samples` | 分页搜索已保存样品，每页 20 项 |
| `read_family_note` | 按体系名读取已保存的 Markdown 原文 |
| `propose_family_note` | 单独生成研究记录确认卡，支持 create、append、replace、rewrite |
| `read_sample` | 读取指定样品的字段，不含附件内容或路径 |
| `read_samples` | 一次精确读取最多 10 个编号，明确列出缺失编号 |
| `list_sample_images` | 列出样品各附件区中的图片 ID 和文件名，不发送像素 |
| `read_sample_image` | 读取指定样品的指定图片，每轮最多 10 张，只读 |
| `read_chat_image` | 为追问重新读取当前会话已上传的图片，只读 |
| `propose_sample_change` | 生成一个样品的待确认方案，不执行写入 |
| `propose_sample_changes` | 为最多 10 个编号生成独立确认卡，不执行写入 |
| `GET /api/chat/conversations` | 读取共享历史列表，需登录 |
| `POST /api/chat/conversations` | 新建空白会话 |
| `GET /api/chat/conversations/<id>` | 恢复对话和操作卡片状态。外部审核会话可用 `?batch=<batch_id>` 定位批次，用返回的 `older`、`newer` 值翻页 |
| `DELETE /api/chat/conversations/<id>` | 按 JSON 中的 `revision` 校验版本，删除共享会话、卡片和聊天上传图片，需登录。外部审核会话不可删除 |
| `GET /api/chat/images/<id>` | 读取已保存的聊天图片 JPEG 副本，需登录 |
| `GET /api/chat/proposal-images/<id>` | 预览待确认外部研究记录提案中的暂存插图（仅限登录网页且未过期） |
| `GET /api/chat/proposal-attachments/<id>` | 预览或下载待确认外部样品附件提案中的暂存文件（仅限登录网页且未过期） |
| `POST /api/chat` | 提交会话编号、版本及本次用户消息。图片使用 multipart 的 `images` 字段。设置 `Accept: application/x-ndjson` 可接收流式回复 |
| `POST /api/chat/cancel` | 持久取消待确认方案，不写样品 |
| `POST /api/chat/confirm` | 需登录；校验签名、会话、有效期和样品版本后保存 |
| `POST /api/chat/undo` | 需操作者确认；校验撤销凭据及保存后的版本，恢复修改前字段或撤回新建 |

没有向模型提供删除、任意代码执行、任意文件系统访问或直接写库工具。确认保存复用普通表单的样品保存逻辑，保留现有 Microsoft To Do 同步行为。

一次聊天最多进行 12 轮模型调用，每轮可请求多个工具；达到上限仍未生成回复或有效方案时会明确报错。操作说明和读取工具描述要求优先批量读取已知编号，将参考样品和候选新编号合并查询，并复用本轮已有结果；候选新编号出现在 `missing_ids` 中是预期的查重结果，无需反复单查。批量读取不改变逐样品确认或“一个个来”的方案顺序。更多轮次为前置查询留出余量，也可能延长等待时间；提示规则能引导模型，但不保证每次都采用相同调用路径。

工具调用协议参考 [OpenAI 官方 Function calling 文档](https://developers.openai.com/api/docs/guides/function-calling)，图片输入格式参考 [OpenAI Docs：Images and vision](https://developers.openai.com/api/docs/guides/images-vision)。

## 验证

`tests/test_read_write_token.py` 覆盖独立读写令牌、与只读令牌同值时的权限、审核会话隔离、无效批次、研究记录版本冲突及网页确认与撤销。

```bash
pip install -r requirements-dev.txt
pytest
```

`tests/test_chat_uploads.py` 覆盖直接上传、首轮图像输入、格式转换与边界、跨设备图片历史、后续追问及会话范围、失败 / 并发回滚、逐次确认，以及完整备份加增量恢复聊天图片。

`tests/test_chat_delete.py` 覆盖共享删除、消息与图片清理、样品及其他会话保留、操作凭据失效、版本和处理中状态校验、迟到请求不恢复已删除会话，以及完整备份加增量对删除状态的恢复。

`tests/test_read_only_token.py` 覆盖样品检索与详情、五类附件路径剔除与元数据保留、全路由只读限权、有效或无效 Bearer 与 Cookie 混用时的写入限制、Basic 反代登录、默认关闭、配置类型错误，以及令牌更换与关闭。附件下载测试核对五类原件的二进制内容、中文文件名、`HEAD` 长度和 `nosniff` 响应头，并检查样品或类别不匹配、文件缺失、路径越界和聊天图片隔离。

`tests/test_ai_chat.py`、`tests/test_ai_batch.py`、`tests/test_ai_images.py` 和 `tests/test_chat_history.py` 覆盖单个及批量方案、文字检索与分页、多编号读取、保存图片读取及来源记录、图像格式与边界限制、读图后逐次确认、局部更新、时间和质量计算、过期 / 篡改 / 重复操作、并发修改、撤销、附件保护、To Do 提醒、持久历史、跨设备续聊、卡片恢复、版本冲突和上下文边界。运行测试时使用独立临时数据库，不依赖真实模型或个人配置。
