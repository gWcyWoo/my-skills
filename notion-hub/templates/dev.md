# Template: `dev` (`--type=dev` / `--dev`)

A lean 5-database relational operating system for software startups uniting Product, Architecture, Engineering, SRE/Ops, and Growth/Operations — with zero redundant 6th tables.

## Architecture Overview

```text
[5. 种子用户与反馈库 (feedback)] ──→ [1. 计划清单 (tasks)] ←── [2. 产品决策库 (decisions, incl. ADR)]
                                           │
                                           ▼
                               [3. 版本发布跟踪 (releases, code + ops changes)]
                                           │
                                           ▼
                               [4. 运营发布与渠道跟踪 (publishes, GTM + SEO/GSC)]
```

**Strict 5-DB boundary**:
- Non-code ops changes (secret rotations, firewall/DNS, data maintenance, incidents) live in `releases` via `变更类型` — do **not** add a separate ops table.
- Architecture ADRs live in `decisions` via `领域 = 架构` — do **not** add a separate ADR table.
- Outreach funnel + real user feedback + role-vote insights live in `feedback` via `类型` — do **not** split into separate CRM & Feedback tables until >100 paying customers.

---

## Database 1: 计划清单 (`tasks`)

**Default Title**: `<Project> 计划清单`  
**Primary Key**: `Key` (e.g. `vega/home-pillars-roles-poll`; split sub-tickets use `vega/home-pillars-roles-poll/p1` linked via `父任务` self-relation).

### Schema DDL (New Workspace)
```sql
CREATE TABLE (
  "任务" TITLE,
  "Key" RICH_TEXT COMMENT 'Stable unique key e.g. project/slug or project/slug/p1',
  "状态" STATUS(
    '待启动':gray:to_do,
    '原型定稿':yellow:in_progress,
    '架构通过':purple:in_progress,
    '研发中':blue:in_progress,
    '待验收发版（本地 dev）':orange:in_progress,
    '已上线':green:complete,
    '已取消':gray:complete
  ),
  "阶段" SELECT(
    'Now · 上线前':red,
    'Next · 上线 1–2 周':yellow,
    'Later · 上线 2–8 周':gray
  ),
  "分类" SELECT(
    '产品 / 基础设施':purple,
    'SEO / AEO':blue,
    '运营 / 增长':green,
    '上线收尾':orange
  ),
  "负责人" RICH_TEXT,
  "基线与合入 SHA" RICH_TEXT COMMENT 'Base SHA, spec-hash, and merged dev SHA',
  "规格路径" RICH_TEXT COMMENT 'Relative paths to .pm/reqc, .arch, .accept.md',
  "关键说明" RICH_TEXT
)
```

### In-Place Upgrade Notes (When an existing `计划清单` DB already exists)
1. Inspect existing columns via `notion-fetch`.
2. Add missing columns (`Key`, `负责人`, `基线与合入 SHA`, `规格路径`) using `ADD COLUMN`.
3. For `状态`: inspect existing options first; update via `ALTER COLUMN "状态" SET STATUS(...)` preserving existing rows (if existing rows use `进行中` / `已完成`, migrate their values before or alongside option normalization — never drop options blindly while rows still reference them).
4. Add two-step self-relation `父任务` / `子任务`:
   `ADD COLUMN "父任务" RELATION('<tasks_ds_id>', DUAL '子任务' 'subtasks')`

### Views
1. **当前进行与待发版** (`table`): `FILTER "状态" != "已上线"` (and exclude `已取消`), show `任务`, `Key`, `状态`, `阶段`, `分类`, `基线与合入 SHA`, `关键说明`.
2. **按阶段看板** (`board`): `GROUP BY "状态" BY OPTION SHOW EMPTY`.
3. **全部清单** (`table`): all rows sorted by `阶段`.

---

## Database 2: 产品决策库 (`decisions`)

**Default Title**: `<Project> 产品决策库`  
**Purpose**: Single source of truth for product, architecture (ADR), operations, and SRE decisions.

### Schema DDL
```sql
CREATE TABLE (
  "决策标题" TITLE,
  "决策编号" RICH_TEXT COMMENT 'e.g. #01, #13, ADR-01',
  "领域" SELECT(
    '产品':purple,
    '架构':blue,
    '运营':green,
    '运维':orange
  ),
  "状态" STATUS(
    '待复评':yellow:in_progress,
    '生效中':green:complete,
    '已替代':gray:complete
  ),
  "决定类型" SELECT(
    '采纳':green,
    '折中':yellow,
    '暂缓':gray,
    '否决':red
  ),
  "提议方" RICH_TEXT COMMENT 'Required 1/4: who proposed or led the debate',
  "事实依据" RICH_TEXT COMMENT 'Required 2/4: code facts, metrics, docs, real feedback',
  "被否决方案代价与风险" RICH_TEXT COMMENT 'Required 3/4: merits of rejected option & tradeoffs/guardrails',
  "复评触发条件" RICH_TEXT COMMENT 'Required 4/4: measurable condition to reopen decision',
  "决策日期" DATE,
  "复评日期" DATE,
  "参考路径" RICH_TEXT COMMENT 'Optional repo path e.g. .arch/ or .pm/ops/'
)
```

### Relations (Added in Step 2 via `update-data-source`)
- `ADD COLUMN "关联计划" RELATION('<tasks_ds_id>', DUAL '关联决策')`
- `ADD COLUMN "替代旧决策" RELATION('<decisions_ds_id>', DUAL '被替代于' 'superseded_by')`

### Views
1. **当前生效决策** (`table`): `FILTER "状态" = "生效中"; SORT BY "决策日期" DESC`.
2. **到期与待复评** (`table`): `FILTER "状态" = "待复评"; SORT BY "复评日期" ASC`.
3. **按领域分组** (`board`): `GROUP BY "领域" SHOW EMPTY`.

---

## Database 3: 版本发布跟踪 (`releases`)

**Default Title**: `<Project> 版本发布跟踪`  
**Purpose**: Authoritative ledger of production/staging deployments AND non-code SRE/ops changes. **Merging to local `dev` is NOT `已上线`.**

### Schema DDL
```sql
CREATE TABLE (
  "发布单名称" TITLE,
  "变更类型" SELECT(
    '代码发布':blue,
    '密钥/参数':orange,
    '网关/防火墙/DNS':purple,
    '数据维护/导出':yellow,
    '故障排查':red
  ),
  "环境" SELECT(
    'prod':red,
    'staging':yellow
  ),
  "状态" STATUS(
    '待发布':gray:to_do,
    '迁移中':blue:in_progress,
    '已上线':green:complete,
    '已回滚':red:complete,
    '作废':gray:complete
  ),
  "Git Commit" RICH_TEXT COMMENT '8-char short SHA',
  "变更服务" MULTI_SELECT(
    'web':blue,
    'admin':purple,
    'qdrant':green,
    'nginx':orange,
    'host':gray
  ),
  "Cloud Build ID" RICH_TEXT,
  "完整镜像摘要" RICH_TEXT COMMENT 'Full sha256:... image digest; never truncate',
  "参数版本" RICH_TEXT COMMENT 'e.g. vega-web-core v2 / vega-web-vendors v6 or 未变',
  "发布方式" SELECT(
    '热更新':green,
    '停写迁移':orange,
    '纯配置/密钥':blue
  ),
  "可仅切镜像回滚" SELECT(
    '是':green,
    '否-需停写':orange,
    '否-需备份恢复':red
  ),
  "回滚点" RICH_TEXT COMMENT 'Previous commit + full digest + backup dir / .env.bak-*',
  "IAP SSH 窗口(UTC)" RICH_TEXT COMMENT 'Start-End UTC audit window',
  "上线时间(UTC)" DATE,
  "证据日志路径" RICH_TEXT COMMENT 'Local runbook / release manifest / log path',
  "含临时规则待关闭" CHECKBOX COMMENT 'Check if temporary firewall/SSH rule must be closed'
)
```

### Relations (Added in Step 2)
- `ADD COLUMN "关联计划" RELATION('<tasks_ds_id>', DUAL '关联发布')`

### Database Page Template (`as_template: true`, Name: `标准发布与运维变更模板`)
```markdown
## 上线前检查
- [ ] `git diff` 核对（范围 / 环境变量 / DB 迁移与索引 / `nginx`）
- [ ] 干净检出预检 PASS & Cloud Build PASS
- [ ] （停写迁移单）备份完成 + `gzip -t` 校验 + 排空检查
- [ ] 本会话已获用户明确发布批准

## 上线后核验
- [ ] `VEGA_CODE_VERSION` 与启动环境变量数量核对一致
- [ ] 关键路由冒烟（`/`、`/zh`、`/pricing`、`/signin`、`/signup`、`portal`、6 安全头、CSRF 403、webhook 401）
- [ ] 立即关闭临时 `*-allow-iap-ssh` 防火墙规则
- [ ] 后台人工收口提醒（如有：`/legal`、`/human-verification` 等）
- [ ] 已通知运营团队触发关联宣发与 GSC/Sitemap 核验

## 回滚与 1 周后复盘
- **回滚命令/路径**：
- **上线 1 周观察结论**：
```

### Views
1. **待发布与进行中** (`table`): `FILTER "状态" != "已上线"` (and exclude `作废`).
2. **生产变更台账** (`table`): `FILTER "环境" = "prod"; SORT BY "上线时间(UTC)" DESC`.
3. **临时规则待关闭** (`table`): `FILTER "含临时规则待关闭" = true`.

---

## Database 4: 运营发布与渠道跟踪 (`publishes`)

**Default Title**: `<Project> 运营发布与渠道跟踪`  
**Anti-bloat rule**: Strictly 10 core properties. Do **not** split impressions/clicks/CTR/likes/retweets into separate numeric columns, do **not** add budget/ROI/CAC columns before paid ads exist, and put long drafts/post copy in the page body.

### Schema DDL
```sql
CREATE TABLE (
  "动作名称" TITLE,
  "渠道" SELECT(
    'Show HN':orange,
    'Product Hunt':red,
    'X':blue,
    'Reddit':yellow,
    '冷邮件':purple,
    'Warm Intro':green,
    'SEO/GEO页':blue,
    'GSC/Sitemap':gray
  ),
  "状态" STATUS(
    '待准备':gray:to_do,
    '已发布':blue:in_progress,
    '观察中':yellow:in_progress,
    '已复盘':green:complete,
    '已停损':gray:complete
  ),
  "计划/发布日期" DATE,
  "落地页路径" RICH_TEXT COMMENT 'e.g. /, /zh, /try, /vs/chatgpt, /pricing',
  "UTM 标识" RICH_TEXT COMMENT 'source/campaign only e.g. hn/show-202701; empty for SEO',
  "批次/编号" RICH_TEXT COMMENT 'Cold email batch only e.g. 2026-12-17-B1',
  "核心结果指标" RICH_TEXT COMMENT 'Single-line summary e.g. 14封/2退信/0回 or GSC 2 impr/0 click',
  "一句话复盘" RICH_TEXT
)
```

### Relations (Added in Step 2)
- `ADD COLUMN "关联计划" RELATION('<tasks_ds_id>', DUAL '关联运营动作')`
- `ADD COLUMN "关联版本" RELATION('<releases_ds_id>', DUAL '关联宣发')`

### Views
1. **本周推进** (`table`): `FILTER "状态" != "已停损"; SORT BY "计划/发布日期" ASC`.
2. **SEO/GEO 与 GSC 追踪** (`table`): filter `渠道` in `SEO/GEO页`, `GSC/Sitemap`.
3. **渠道复盘** (`board`): `GROUP BY "渠道" SHOW EMPTY`.

---

## Database 5: 种子用户与反馈库 (`feedback`)

**Default Title**: `<Project> 种子用户与反馈库`  
**Anti-bloat & privacy rules**: Strictly 10 core properties. Do **not** add funding/headcount/follower count/pseudo-precise lead-score/ARR columns. **Never** store candidate resumes, full transcripts, bounced/opted-out emails, or unverified spam signups.

### Schema DDL
```sql
CREATE TABLE (
  "线索/主题" TITLE,
  "类型" SELECT(
    '外联线索':blue,
    '面试官反馈':green,
    '岗位投票':purple
  ),
  "来源渠道" SELECT(
    'Warm Intro':green,
    '定向Sniper':orange,
    '冷邮件':purple,
    'Show HN':yellow,
    'X':blue,
    'Reddit':red,
    '自然搜索/AI':blue,
    'RoleVotes':gray
  ),
  "漏斗阶段" SELECT(
    '待触达':gray,
    '已触达':blue,
    '有回复':yellow,
    '已约面试':orange,
    '完成Room→Report':green,
    '已流失/无回应':gray,
    '已退信':red
  ),
  "目标岗位/方向" RICH_TEXT COMMENT 'e.g. Backend, Applied AI',
  "触达/反馈日期" DATE,
  "核心原话/痛点" RICH_TEXT,
  "下一步动作" RICH_TEXT
)
```

### Relations (Added in Step 2)
- `ADD COLUMN "关联发布" RELATION('<publishes_ds_id>', DUAL '关联线索与反馈')`
- `ADD COLUMN "关联需求" RELATION('<tasks_ds_id>', DUAL '关联反馈')`

### Views
1. **14 天北极星漏斗** (`board`): `FILTER "类型" = "外联线索"; GROUP BY "漏斗阶段" SHOW EMPTY`.
2. **真实面试官反馈** (`table`): `FILTER "类型" = "面试官反馈"; SORT BY "触达/反馈日期" DESC`.
3. **岗位投票归并** (`table`): `FILTER "类型" = "岗位投票"; SORT BY "触达/反馈日期" DESC`.
