# Template: `learning` (`--type=learning` / `--learning`)

A lean 3-database relational learning tracker unifying **Direction → Subject → Plan & Progress Logs → Theory / Blockers / Practice** — with zero redundant per-subject sub-databases, self-relations, or standalone daily log tables.

## Architecture Overview

```text
[1. 学习主题库 (subjects)]  (方向 SELECT: 技术 / 基础学科 / 工程实践 / 语言 / 其他)
       ├── 1:N ──→ [2. 学习计划与进度 (plans)]  (进度流水按日期追加到页面正文)
       └── 1:N ──→ [3. 知识与疑难库 (notes)]    (类型 SELECT: 理论 / 疑难点 / 实践与例题 / 易错点)
                            ▲
                            └── 可选关联到 plans（见 notes Relations 主题一致性不变量）
```

**Strict 3-DB boundary**:
- `方向` is a `SELECT` column on `subjects` — do **not** create a separate Directions database or nested per-direction folders.
- Daily/session progress lives as dated bullets appended to the corresponding `plans` page body (`## 进度日志（只增不改）`), plus a one-line summary in `一句话当前进度` — do **not** add a 4th standalone `logs` table.
- `理论`, `疑难点`, `实践与例题`, and `易错点` share `notes` via `类型` — do **not** split them into 4 separate databases per Subject.
- Theory body content lives directly in Notion `notes` pages by default, while `来源/参考` (`notes`) and `本地路径` (`subjects`) keep compatibility with local Markdown/code repositories.

---

## Database 1: 学习主题库 (`subjects`)

**Default Title**: `<Scope> 学习主题库` (e.g. `Personal 学习主题库`)  
**Primary Key**: `Key` (e.g. `tech/go`, `tech/rust`, `math/linear-algebra`).  
**Default `状态` on creation**: `待开始`. Long-form goals and reading lists live in the Subject page body.

### Schema DDL
```sql
CREATE TABLE (
  "主题" TITLE,
  "Key" RICH_TEXT COMMENT 'Stable unique key e.g. tech/go or math/linear-algebra',
  "方向" SELECT(
    '技术':blue,
    '基础学科':purple,
    '工程实践':green,
    '语言':orange,
    '其他':gray
  ),
  "状态" STATUS(
    '待开始':gray:to_do,
    '学习中':blue:in_progress,
    '暂停搁置':yellow:in_progress,
    '已结项':green:complete,
    '已放弃':gray:complete
  ),
  "最后活跃日期" DATE COMMENT 'Last substantive learning activity date (see Date initialization & active-date touch)',
  "本地路径" RICH_TEXT COMMENT 'Optional passive reference to local code repo or markdown directory'
)
```

### Views
1. **当前在学** (`table`): `FILTER "状态" = "学习中"; SORT BY "最后活跃日期" DESC`.
2. **按方向看板** (`board`): `GROUP BY "方向" SHOW EMPTY`.
3. **全部主题** (`table`): all rows sorted by `方向`, `状态`.

---

## Database 2: 学习计划与进度 (`plans`)

**Default Title**: `<Scope> 学习计划与进度`  
**Primary Key**: `Key` (e.g. `tech/go/gmp`). Break sub-steps down inside the page body's `## 拆解清单`.  
**Defaults on creation**: `状态 = 待开始`; `优先级 = Next · 下一阶段` (unless specified).  
**Progress logging rule**: Append dated bullets under `## 进度日志（只增不改）` — never overwrite prior entries with `replace_content`. `## 进度日志（只增不改）` is the final section of the template so standard appends land at the end; follow `workflows.md` §3 step 3 for `notion-fetch` and insertion positioning.

### Schema DDL
```sql
CREATE TABLE (
  "计划/里程碑" TITLE,
  "Key" RICH_TEXT COMMENT 'Stable unique key e.g. tech/go/gmp',
  "状态" STATUS(
    '待开始':gray:to_do,
    '学习中':blue:in_progress,
    '已完成':green:complete,
    '已取消':gray:complete
  ),
  "优先级" SELECT(
    'Now · 当前主线':red,
    'Next · 下一阶段':yellow,
    'Later · 备选':gray
  ),
  "验收产出" RICH_TEXT COMMENT 'Concrete proof of mastery: code path, solved problem set, or self-explanation link',
  "一句话当前进度" RICH_TEXT COMMENT 'Latest checkpoint for quick table scanning',
  "最后更新" DATE COMMENT 'Last substantive plan update date (see Date initialization & active-date touch)'
)
```

### Relations (Added in Phase B step 3 via `update-data-source`)
- `ADD COLUMN "所属主题" RELATION('<subjects_ds_id>', DUAL '关联计划')`

### Database Page Template (`as_template: true`)
- **Registry key**: `databases.plans.template_id`
- **Title property (`"计划/里程碑"`)**: `标准学习计划与进度模板`
```markdown
## 阶段目标与验收
- **学完要能做到**：
- [ ] 已在「验收产出」属性填写具体产出（代码 / 例题 / 复述）

## 拆解清单
- [ ]

## 阶段复盘
- **卡点与沉淀（关联 notes mention）**：
- **结论与下一步**：

## 进度日志（只增不改）
```

### Views
1. **未完成计划** (`table`): `FILTER "状态" != "已完成" AND "状态" != "已取消"; SORT BY "优先级" ASC, "最后更新" DESC`.
2. **按状态看板** (`board`): `GROUP BY "状态" BY OPTION SHOW EMPTY`.
3. **已完成归档** (`table`): `FILTER "状态" = "已完成"; SORT BY "最后更新" DESC`.

---

## Database 3: 知识与疑难库 (`notes`)

**Default Title**: `<Scope> 知识与疑难库`  
**Deduplication**: No `Key` column. After resolving `关联计划 → 所属主题` (see Relations invariant below), check `标题` `string_is` AND: if `所属主题` page ID is resolved, `所属主题` `relation_contains` that subject page ID (never pass a Key or name to `relation_contains`); if `所属主题` is empty, `所属主题` `is_empty` (`propertyType: "relation"`) so standalone notes dedup only against standalone notes regardless of creation order.  
**Allowed `类型 ↔ 状态` matrix** (validate against the **merged post-update `(类型, 状态)` pair** on both `add note` and `update note`; changing `类型` across groups without supplying a compatible `状态` MUST stop and ask rather than silently coercing):

| `类型` | Allowed `状态` | Default on creation | Page template (`template_ids`) |
| --- | --- | --- | --- |
| `疑难点` | `待解决`, `探究中`, `已攻克`, `已作废` | `待解决` | `blocker` (`疑难点攻克模板`) |
| `理论` / `实践与例题` / `易错点` | `探究中`, `常青`, `已作废` | `常青` (or `探究中` while drafting) | `theory_practice` (`理论与实践笔记模板`) |

### Schema DDL
```sql
CREATE TABLE (
  "标题" TITLE,
  "类型" SELECT(
    '理论':blue,
    '疑难点':red,
    '实践与例题':green,
    '易错点':orange
  ),
  "状态" STATUS(
    '待解决':gray:to_do,
    '探究中':yellow:in_progress,
    '已攻克':green:complete,
    '常青':blue:complete,
    '已作废':gray:complete
  ),
  "一句话核心/解法" RICH_TEXT COMMENT 'One-line takeaway for 理论/实践与例题/易错点, or root cause/solution for 疑难点',
  "来源/参考" RICH_TEXT COMMENT 'Book chapter, doc URL, or local Markdown/code path',
  "发现日期" CREATED_TIME COMMENT 'Immutable creation timestamp used for blocker age checks',
  "下次复习日期" DATE COMMENT 'Optional spaced-repetition review date'
)
```

### Relations (Added in Phase B step 3 via `update-data-source`)
- `ADD COLUMN "所属主题" RELATION('<subjects_ds_id>', DUAL '关联笔记与疑难')`
- `ADD COLUMN "关联计划" RELATION('<plans_ds_id>', DUAL '关联笔记与疑难')`

**Subject-consistency invariant**: Whenever a `note` has `关联计划`, its `所属主题` MUST match that plan's `所属主题`. On `add note` (or when linking a standalone note via `update note`), if `所属主题` is omitted/empty, derive it from `关联计划`. On `add note` or `update note`, if the merged `所属主题` and `关联计划.所属主题` disagree, **STOP** and report the conflict. If `update plan` changes a plan's `所属主题`, remind the user to sync its linked `notes`.

### Database Page Templates (`as_template: true`)

**Template 1 — Registry key: `databases.notes.template_ids.theory_practice`**
- **Title property (`"标题"`)**: `理论与实践笔记模板` (used for `理论`, `实践与例题`, `易错点`)
```markdown
> 一句话结论填写在「一句话核心/解法」属性；外部出处或本地路径填写在「来源/参考」属性。

## 原理推导 / 核心结构


## 最小示例 / 反例


## 易混淆点与边界


## 关联条目（mention）
```

**Template 2 — Registry key: `databases.notes.template_ids.blocker`**
- **Title property (`"标题"`)**: `疑难点攻克模板` (used for `疑难点`)
```markdown
## 现象与具体卡点


## 已尝试思路与排查事实


## 根因与最终解法


## 沉淀检查
- [ ] 已更新「一句话核心/解法」
- [ ] 若具有通用价值，已沉淀为独立「理论」或「易错点」，并在新笔记「关联条目（mention）」粘贴本页 mention
```

### Views
1. **待解决疑难点** (`table`): `FILTER "类型" = "疑难点" AND ("状态" = "待解决" OR "状态" = "探究中"); SORT BY "发现日期" ASC`.
2. **待复习** (`table`): `FILTER "下次复习日期" IS NOT EMPTY AND "状态" != "已作废"; SORT BY "下次复习日期" ASC`.
3. **理论与知识沉淀** (`table`): `FILTER ("类型" = "理论" OR "类型" = "易错点" OR "类型" = "实践与例题") AND "状态" != "已作废"`.
4. **按类型看板** (`board`): `GROUP BY "类型" SHOW EMPTY`.

---

## Template-Specific Rules (Single Source of Truth)

### Status Transitions, Dates & Hygiene
- **Flexible personal workflow**: Unlike `--dev`, `learning` does **not** enforce monotonic status blocking or `--force-regress`. Users may freely reopen `已结项` / `已完成` items or resume `暂停搁置` → `学习中`. Non-destructive discipline still applies (retire via `已放弃` / `已取消` / `已作废`; never delete rows).
- **Date initialization & active-date touch** (use current date `YYYY-MM-DD`; evaluate links from the **merged post-update row**, not only CLI flags passed in this call):
  - **On `add`**: initialize `self` active date (`最后活跃日期`/`最后更新`) and refresh linked `parent` unless created directly as `暂停搁置` / `已放弃` / `已取消` / `已作废`.
  - **On `update` — do NOT refresh any active date (`self` or `parent`) (takes precedence over the rule below)**: when setting `暂停搁置` / `已放弃` / `已取消` / `已作废` / `待开始` / `待解决`, even if accompanied by `--note`, a reason, or other edits in the same call; or when editing only classification/metadata/links (`方向`, `主题`/`计划/里程碑`/`标题`, `Key`, `类型`, `优先级`, `本地路径`, `来源/参考`, `下次复习日期`, or pure relinking without content changes).
  - **On `update` — refresh active dates (`self` and linked `parent`)**: when transitioning to `学习中` / `已结项` / `已完成` / `探究中` / `已攻克` / `常青`, or updating progress logs, `一句话当前进度`, `验收产出`, `一句话核心/解法`, or body content.
  - **Targets**:
    - `subject`: refresh `最后活跃日期`.
    - `plan`: refresh `plan.最后更新` and linked `subject.最后活跃日期` (if linked).
    - `note`: refresh linked `plan.最后更新` and linked `subject.最后活跃日期` (skip parent refresh if an independent note has neither relation).
  - **Known limit**: Notion UI edits do not trigger MCP touch hooks, so `audit` #1 reflects MCP-recorded activity dates.
- **Closure hygiene (warning, non-blocking)**:
  - Moving a `plan` to `已完成` without `验收产出` emits a warning.
  - Moving a `疑难点` note to `已攻克` without `一句话核心/解法` emits a warning.
- **Security redline**: Follow `SKILL.md` Guardrail #7.

### `status` Snapshot Sections (Read-Only)
1. **在学主题 (`subjects`)**: `状态 = 学习中` grouped by `方向`, showing `最后活跃日期`.
2. **当前主线与在学计划 (`plans`)**: rows not in `已完成` / `已取消` where `状态 = 学习中` OR `优先级 = Now · 当前主线`, sorted by `优先级` ASC, `最后更新` DESC, showing `一句话当前进度`.
3. **待解决疑难点 (`notes`)**: `类型 = "疑难点"` AND (`状态 = "待解决"` OR `状态 = "探究中"`), sorted by `发现日期` ASC (oldest first).
4. **近期复习 (`notes`)**: `状态 != "已作废"` with `下次复习日期` overdue or within the next 7 days.

### `audit` 4-Point Learning Check (Read-Only)
1. **断更主题 / 计划**: `学习中` `subjects` (`最后活跃日期`) or `plans` (`最后更新`) untouched for **> 14 days**, or missing that date value (flag empty dates explicitly rather than skipping).
2. **超期未闭环疑难点**: `疑难点` notes in `待解决` or `探究中` whose `发现日期` (`CREATED_TIME`) is **> 7 days** ago.
3. **缺少验收产出的计划**: `plans` in `已完成` whose `验收产出` is empty.
4. **缺少解法总结的已攻克疑难点**: `疑难点` in `已攻克` whose `一句话核心/解法` is empty.
