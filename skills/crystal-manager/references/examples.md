# Crystal Manager API Examples & Playbooks

所有示例均使用虚构教学编号（`DEMO-001` 等）和教科书示例体系（`FeSe`），并通过环境变量配置，不含任何真实实验数据、域名或令牌：

```bash
export CRYSTAL_MANAGER_URL="https://your-domain.example"
export CRYSTAL_READ_TOKEN="<read-only-token>"
export CRYSTAL_WRITE_TOKEN="<separate-read-write-token>"
```

---

## 1. 只读查询、分类筛选与附件下载

### 1.1 使用内置 Python CLI（跨平台）
```bash
# 检查配置状态与令牌来源类型（不打印服务器地址、文件路径或密钥）
python3 scripts/crystal_api.py check-token

# 列出所有尚未归类材料体系的样品
python3 scripts/crystal_api.py samples --family unclassified

# 跨体系查母体，或限定到一个体系并筛出未指定母体的样品
python3 scripts/crystal_api.py samples --parent-compound FeSe
python3 scripts/crystal_api.py samples --family FeSe --parent-compound unclassified

# 查 FeSe 体系下所有 Te 掺杂样品（自动包含单掺与 Te+S 共掺）
python3 scripts/crystal_api.py samples --family FeSe --dopant Te

# 查明确未掺杂 / 多元素共掺 / 掺杂未分类样品
python3 scripts/crystal_api.py samples --family FeSe --dopant undoped
python3 scripts/crystal_api.py samples --family FeSe --dopant multi
python3 scripts/crystal_api.py samples --family FeSe --dopant unclassified

# 按标签 + 关键词组合检索
python3 scripts/crystal_api.py samples --tag "single-crystal" --query "CVT"

# 查看单样品详情（获取字段与附件 download_url）
python3 scripts/crystal_api.py sample DEMO-001

# 列出所有体系（含 0 样品孤立体系）与研究记录 version
python3 scripts/crystal_api.py families

# 读取某个体系的当前研究记录（自动 URL 编码中文与斜杠）
python3 scripts/crystal_api.py journal "FeSe"

# 下载附件原件（方式 A：直接使用详情返回的 download_url；默认拒绝覆盖已有文件，需覆盖加 --force）
python3 scripts/crystal_api.py download \
  --url "/api/samples/DEMO-001/attachments/data_files/12" \
  --out ./DEMO-001.dat

# 下载附件原件（方式 B：按样品编号 + 类别 + 附件 ID）
python3 scripts/crystal_api.py download \
  --sample DEMO-001 --collection xrd_images --attachment 5 \
  --out ./DEMO-001_xrd.png

# 下载当前研究记录正文引用的独立插图（支持 --journal-image 或 --url）
python3 scripts/crystal_api.py download \
  --journal-image 0123456789abcdef0123456789abcdef \
  --out ./fese_phase_diagram.png
```

### 1.2 使用 `curl`
> 注：`curl` 默认不跟随 HTTP 重定向（切勿加 `-L`），可避免 `Authorization` 请求头在重定向时泄露。

```bash
# 分类检索
curl --fail --get "$CRYSTAL_MANAGER_URL/api/samples" \
  --data-urlencode "family=FeSe" \
  --data-urlencode "dopant=Te" \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN"

# 单样品详情
curl --fail "$CRYSTAL_MANAGER_URL/api/samples/DEMO-001" \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN"

# 下载附件原件
curl --fail "$CRYSTAL_MANAGER_URL/api/samples/DEMO-001/attachments/data_files/12" \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN" \
  --output DEMO-001.dat

# 体系列表与单体系研究记录
curl --fail "$CRYSTAL_MANAGER_URL/api/families" \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN"
curl --fail "$CRYSTAL_MANAGER_URL/api/families/FeSe" \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN"

# 下载当前研究记录正文中引用的独立插图
curl --fail "$CRYSTAL_MANAGER_URL/api/family-note/images/0123456789abcdef0123456789abcdef" \
  -H "Authorization: Bearer $CRYSTAL_READ_TOKEN" \
  --output fese_phase_diagram.png
```

---

## 2. 样品写入提案示例（`POST /api/proposals`）

> 写入提案必须使用独立读写令牌（`CRYSTAL_WRITE_TOKEN`）。服务端返回 `HTTP 202` 与相对 `review_url`，**数据尚未写入**，须交给用户在网页逐卡确认。

### 2.1 批量为历史样品归类（最多 10 个/批）
`classify_batch_1.json`：
```json
{
  "operations": [
    {
      "operation": "update",
      "sample_id": "DEMO-001",
      "changes": {
        "family": "FeSe",
        "parent_compound": "FeSe",
        "dopants": []
      }
    },
    {
      "operation": "update",
      "sample_id": "DEMO-002",
      "changes": {
        "family": "FeSe",
        "dopants": ["Te"]
      }
    },
    {
      "operation": "update",
      "sample_id": "DEMO-003",
      "changes": {
        "family": "FeSe",
        "dopants": ["S", "Te"],
        "tags": ["single-crystal", "to-reproduce"]
      }
    }
  ]
}
```
> 注意：
> - 不确定是否掺杂的样品，**不要填 `[]`**，省略 `dopants` 或保留 `null`；
> - 修改 `tags` 前必先读取原样品，合并保留未改动的旧标签。

提交方式（CLI 或 `curl`）：
```bash
python3 scripts/crystal_api.py propose --file ./classify_batch_1.json

# 或使用 curl
curl --fail -X POST "$CRYSTAL_MANAGER_URL/api/proposals" \
  -H "Authorization: Bearer $CRYSTAL_WRITE_TOKEN" \
  -H "Content-Type: application/json" \
  --data @classify_batch_1.json
```
响应示例（`HTTP 202`）：
```json
{
  "state": "pending",
  "saved": false,
  "count": 3,
  "conversation_id": "00000000000000000000000000000000",
  "batch_id": "0123456789abcdef0123456789abcdef",
  "review_url": "/#review=00000000000000000000000000000000&batch=0123456789abcdef0123456789abcdef"
}
```
向用户交付完整链接：`${CRYSTAL_MANAGER_URL}${review_url}`（**严禁附带令牌**），提醒 30 分钟内登录网页确认。

### 2.2 新建样品（含元素比例、参考质量与烧制时间）
`create_sample.json`：
```json
{
  "operations": [
    {
      "operation": "create",
      "sample_id": "DEMO-006",
      "changes": {
        "target_product": "FeSe0.8Te0.2",
        "family": "FeSe",
        "dopants": ["Te"],
        "tags": ["composition-series"],
        "growth_method": "Flux",
        "status": 3,
        "sintering_start": "2025-01-15T09:00",
        "sintering_duration": 84,
        "growth_process": "升温 4 h 至 800°C，保温 10 h，以 5°C/h 降至 450°C（70 h）后自然冷却，控温总耗时 84 h。",
        "element_ratios": [
          {"element": "Fe", "ratio": 1.0, "is_reference": false},
          {"element": "Se", "ratio": 0.8, "is_reference": true},
          {"element": "Te", "ratio": 0.2, "is_reference": false}
        ],
        "reference_mass": 1.0
      }
    }
  ]
}
```
> 注意：
> - 绝不传入 `sintering_end` 或 `actual_masses`（由服务端计算并展示在确认卡）；
> - `reference_mass` 必须来自用户明确指定，切勿编造；未指定质量时省略 `reference_mass`。

### 2.3 混合批处理（同时新建 + 修改）
```json
{
  "operations": [
    {
      "operation": "create",
      "sample_id": "DEMO-007",
      "changes": {
        "target_product": "FeSe0.9S0.1",
        "family": "FeSe",
        "dopants": ["S"],
        "growth_method": "CVT"
      }
    },
    {
      "operation": "update",
      "sample_id": "DEMO-005",
      "changes": {
        "status": 4,
        "notes": "已出炉，待测 XRD 和 EDX。"
      }
    }
  ]
}
```

---

## 3. 体系研究记录提案示例（`family_note`）

> 每次提交前**必先**调用 `GET /api/families/<name>` 获取最新 `version` 与 `content`。

### 3.1 新建研究记录（`create`，仅限当前正文为空）
```json
{
  "family_note": {
    "family": "FeSe",
    "version": "<从 GET /api/families/FeSe 获取的 version>",
    "operation": "create",
    "new_text": "## 研究目标\n\n探索 $\\mathrm{FeSe}_{1-x}\\mathrm{Te}_x$ 与 $\\mathrm{FeSe}_{1-y}\\mathrm{S}_y$ 单晶生长条件与物性变化。\n\n## 生长方案演进\n\n| 阶段 | 代表样品 | 生长方法 | 观察记录 |\n| --- | --- | --- | --- |\n| 母体基线 | [[DEMO-001]] | CVT | 待整理表征数据 |\n| 替代系列 | [[DEMO-002]] [[DEMO-003]] | Flux | 对比名义配比与实测组分 |\n\n## 下一步计划\n\n- [ ] 整理 [[DEMO-002]] 与 [[DEMO-003]] 的 EDX 多点组分\n- [ ] 补充低替代浓度样品 XRD"
  }
}
```

### 3.2 文末追加进展（`append`，服务端自动分段）
```json
{
  "family_note": {
    "family": "FeSe",
    "version": "<最新 version>",
    "operation": "append",
    "new_text": "## 新批次进展\n\n- [[DEMO-006]] 启动 20% Te 替代生长，待出炉后与 [[DEMO-002]] 对照晶体尺寸与实测组分。"
  }
}
```

### 3.3 精确局部替换（`replace`，`old_text` 必须字面唯一匹配）
```json
{
  "family_note": {
    "family": "FeSe",
    "version": "<最新 version>",
    "operation": "replace",
    "old_text": "- [ ] 整理 [[DEMO-002]] 与 [[DEMO-003]] 的 EDX 多点组分",
    "new_text": "- [x] 整理 [[DEMO-002]] 与 [[DEMO-003]] 的 EDX 多点组分（确认实测比例）"
  }
}
```

### 3.4 整篇重写（`rewrite`，仅在明确要求时使用）
```json
{
  "family_note": {
    "family": "FeSe",
    "version": "<最新 version>",
    "operation": "rewrite",
    "new_text": "## 研究目标\n\n（按用户要求重排后的完整 Markdown 正文）"
  }
}
```

### 3.5 追加附带独立插图的研究记录（1–8 张静态 PNG / JPEG / WebP）
`journal_with_figures.json`（正文使用 `upload://<key>` 占位符，由服务端在提交时替换为随机 32 位图片 ID）：
```json
{
  "family_note": {
    "family": "FeSe",
    "version": "<从 GET /api/families/FeSe 获取的 version>",
    "operation": "append",
    "new_text": "## 组分与晶格对比\n\n![FeSe1-xTex 生长相图](upload://phase_diagram)\n\n![代表样品 XRD 对比](upload://xrd_compare)"
  }
}
```

使用内置 Python CLI 提交（可重复传 `--image KEY=PATH`，最多 8 张，单张 ≤ 12 MB、≤ 1200 万像素）：
```bash
python3 scripts/crystal_api.py propose \
  --file ./journal_with_figures.json \
  --image phase_diagram=./phase_diagram.png \
  --image xrd_compare=./xrd_compare.webp
```

或使用 `curl` 以 `multipart/form-data` 提交：
```bash
curl --fail -X POST "$CRYSTAL_MANAGER_URL/api/proposals" \
  -H "Authorization: Bearer $CRYSTAL_WRITE_TOKEN" \
  -F 'payload=<journal_with_figures.json' \
  -F 'phase_diagram=@phase_diagram.png' \
  -F 'xrd_compare=@xrd_compare.webp'
```

成功响应（`HTTP 202`）会在常规字段外附带 `images` 映射列表；**图片与正文此时均尚未正式落库**，操作者在网页审核卡片中可直接预览全部待上传插图，点击「确认保存」后原子写入研究记录与独立插图表，取消或 30 分钟过期后自动清理。

---

### 3.6 为已有样品提交附件上传提案（`sample_attachments`，1–10 个文件）

使用内置 Python CLI（推荐，自动构造 `payload` JSON 与 multipart 请求）：
```bash
python3 scripts/crystal_api.py propose-attachments DEMO-001 \
  --attach photos=./crystal.jpg \
  --attach xrd_images=./xrd_pattern.png \
  --attach edx_images=./edx_map.png \
  --attach data_files=./ppms_rt.dat \
  --attach other_files=./characterization.pdf
```

或使用 `curl` 直接提交 `multipart/form-data`：
```bash
curl --fail -X POST "$CRYSTAL_MANAGER_URL/api/proposals" \
  -H "Authorization: Bearer $CRYSTAL_WRITE_TOKEN" \
  -F 'payload={"sample_attachments":{"sample_id":"DEMO-001","items":[{"key":"f1","collection":"photos"},{"key":"f2","collection":"data_files"}]}}' \
  -F 'f1=@crystal.jpg' \
  -F 'f2=@ppms_rt.dat'
```

成功响应（`HTTP 202`）会返回 `attachments` 列表与 `review_url`。文件先暂存供已登录网页操作者在审核卡片中预览图片或下载原件，点击「确认保存」后才写入样品目录并生成缩略图/更新测量标记，30 分钟内支持撤销；取消或过期后暂存文件自动清理。

---

## 4. 标准端到端工作流：大批量历史样品归类 + 生成体系研究记录

1. **只读全量扫描与命名对齐**：
   - 拉取 `GET /api/samples?family=unclassified`（或全量 `/api/samples`）。
   - 向用户呈现「建议体系名 + 掺杂状态 + 对应样品编号」分组表，先统一化学式写法（例如统一用 `SrTiO3` 或 `SrTiO₃`，不要混用），明确区分 `[]`（确认未掺杂）、元素数组与 `null`（不确定的保持未知，绝不把助熔剂或输运剂当掺杂）。
   - **等待用户批准后再提交提案。**
2. **分批提交样品归类（防 30 分钟过期与待审核卡片积压）**：
   - 按每批最多 **10 个**拆包，每次只推送 **1–2 批**；
   - 回复每批包含的编号与完整审核链接 `${CRYSTAL_MANAGER_URL}${review_url}`，明确说明尚未写入且 30 分钟内有效；
   - 待用户确认后再发下一批。
3. **复核分类结果**：
   - 调用 `GET /api/families` 与 `GET /api/samples?family=unclassified` 核对各体系归类情况。
4. **逐体系撰写初始研究记录**：
   - 对每个目标体系，拉取该体系全部样品（`GET /api/samples?family=<name>`）与当前记录（`GET /api/families/<name>`）；
   - 按“研究目标 / 生长方案演进 / 掺杂与表征观察 / 下一步计划”生成严谨 Markdown，用 `[[精确编号]]` 引用样品，严格区分实测事实与待验证计划；
   - 提交单份 `family_note` 提案并交付审核链接。

---

## 5. 常见错误排查

- **`HTTP 301/302/307/308 Refused to follow HTTP redirect`**：检查 `CRYSTAL_MANAGER_URL` 是否应改为最终 HTTPS 域名，客户端刻意拒绝重定向以防止令牌泄露。
- **`HTTP 400` 母体值无效**：`parent_compound="unclassified"` 只用于筛选。提案写入该值或 `null` 会被拒绝。清空时写 `""`，保留原值时省略该字段。
- **`HTTP 400 方案没有改变任何字段`**：某条 `update` 提交值与数据库原值相同；先剔除无变化项。
- **`HTTP 400 待替换原文必须唯一匹配`**：`replace` 的 `old_text` 在当前正文出现 0 次或 ≥2 次；扩大上下文再提交。
- **`HTTP 400` 图片占位符或上传文件校验失败**：确认 `multipart/form-data` 仅含一个 `payload` 字段和 1–8 张静态 PNG/JPEG/WebP（每张 ≤ 12 MB、≤ 1200 万像素），且每个文件字段名与 `family_note.new_text` 中的 `upload://<key>` 一一对应。
- **`HTTP 403 读写令牌仅允许...`**：调用了外部令牌禁止的端点（如删除、直传样品附件端点、触发 EDX 识别、体系或母体合并/重命名、历史版本、读取未确认暂存文件 `/api/chat/proposal-images/*` 或 `/api/chat/proposal-attachments/*`、直接写库）。上传样品附件请改用 `POST /api/proposals`（`sample_attachments`）；母体改名与合并（`POST /api/families/parents/rename`）仅限网页「材料体系管理」中的「管理母体」。
- **`HTTP 403 只读令牌仅允许...`**：使用了只读令牌，或服务端 `READ_WRITE_API_TOKEN` 与 `READ_ONLY_API_TOKEN` 相同。
- **`HTTP 404` 研究记录插图不可用**：外部令牌仅允许下载当前研究记录正文中已引用的正式插图；未确认提案中的暂存图或已从最新正文移除的历史版本插图均返回 `404`。
- **`HTTP 409 请先读取该体系最新研究记录并提供 version`**：缺少或过期的 `family_note.version`；重新调用 `GET /api/families/<name>` 后重试。
- **`HTTP 413` 上传内容过大**：整笔 multipart 请求超过服务端 100 MB 上限，请压缩图片或分批提交。
