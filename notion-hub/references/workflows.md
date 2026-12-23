# Command Runbooks (`notion-hub`)

Follow these exact procedures for every command. Read `notion://docs/notion-flavored-markdown-spec` before writing any Notion page body content, and `notion://docs/view-dsl-spec` before passing complex `configure` DSL to `notion-create-view`.

**Registry Resolution (all commands except `--help`)**: Resolve `--registry=<path>` or `<repo>/.agents/notion-hub.json` following `Lookup Rules` in [registry-schema.md](./registry-schema.md) (stop on missing file where required, or on `existing.template !== requested_template`).

---

## 1. `create --type=<name> [--registry=<path>] [--apply]` (aliases: `create --dev`, `create --learning`)

### Phase A: Discovery & Diff Preview (ALWAYS runs first)
1. Load `templates/<name>.md` and the active registry (if present; enforce `Lookup Rules` in [registry-schema.md](./registry-schema.md)). If no registry exists yet, ask or confirm the target Notion `root_page_id` before fetching.
2. Fetch `root_page_id` via `notion-fetch` (and child databases via `notion-fetch` on any existing `collection://` IDs).
3. If `notion-fetch` fails due to permissions or returns ambiguous duplicate database names, **STOP immediately** and report the conflict. Never create duplicate databases.
4. Build a structured Dry-Run Plan showing:
   - Databases to **upgrade in-place** (exact `ADD COLUMN` / `ALTER COLUMN` statements + any existing row status migrations needed);
   - Databases to **create fresh** (title, parent page, columns);
   - Two-way `DUAL` relations (and self-relations, if any) to wire in Phase B step 3;
   - Views and database page templates to create;
   - Existing legacy pages to preserve as read-only archive/index (never delete);
   - Exact registry path to be written.
5. **If `--apply` was NOT passed**: output the Dry-Run Plan and STOP. Wait for explicit user confirmation.

### Phase B: Idempotent Apply (ONLY when `--apply` is explicitly passed)
Execute strictly in this order:
1. **Create missing databases** (`notion-create-database`, `is_inline: false` under appropriate section/parent page, without cross-DB relations yet). Capture every returned `database_id` and `collection://` `data_source_id`.
2. **Upgrade existing databases in-place** (`notion-update-data-source`):
   - If renaming/remapping `STATUS` options (e.g., `进行中` → `研发中`, `已完成` → `已上线`), FIRST add the new options while keeping old ones, migrate existing rows via `notion-update-page` (`update_properties`), and ONLY remove obsolete options after verifying zero rows still use them.
3. **Wire relations & self-relations** (`notion-update-data-source` with `RELATION('collection://...', DUAL '...')`), so every target `data_source_id` already exists.
4. **Create views** (`notion-create-view`) and **database page templates** (`notion-create-pages` with `as_template: true` and `allow_async: false`; place the template name in the database's exact Title property — never hardcoded `"Name"`). Record single template IDs under `databases.<db>.template_id` (e.g., `--dev` `releases` → `"发布单名称"` → `databases.releases.template_id`) and multi-template IDs under `databases.<db>.template_ids.<key>` per `templates/<name>.md`.
5. **Readback verification**: call `notion-fetch` on each `collection://` data source to confirm columns, types, options, relations, and new template IDs in `<templates>`, and on each `database_id` (falling back to the error's `collection://` URL if rejected) to inspect created views. Whenever a summary omits a view's filter/sort/grouping/display settings, follow each returned `view://...` URL with `notion-fetch` to confirm full configuration against `templates/<name>.md`.
6. **Persist registry**: write the resolved registry file (`--registry=<path>` or `<repo>/.agents/notion-hub.json`) with verified IDs (zero secrets).

---

## 2. `add <entity> [fields...] [--registry=<path>]`

Supported entities in `--dev`: `task`, `decision`, `release`, `publish`, `feedback`.  
Supported entities in `--learning`: `subject`, `plan`, `note`.

### Pre-Write Validation
1. Load the active registry and verify `<entity>` belongs to `registry.template`; otherwise **STOP** and report the mismatch. For `learning` `note`, resolve `关联计划` → derive/validate `所属主题` page ID per [templates/learning.md](../templates/learning.md) *before* step 2.
2. **Exact duplicate check** before creating:
   - `task` / `subject` / `plan`: query the target DB in `mode: "rows"` where `Key` `string_is` `<key>`. If found, refuse to duplicate and suggest `update <entity> <key>`.
   - `note`: run the `标题` (+ resolved `所属主题` page ID) duplicate check defined in [templates/learning.md](../templates/learning.md).
   - `decision`: query `decisions` where `决策编号` `string_is` `<id>`.
   - `release`: query `releases` where `发布单名称` or `Git Commit` matches.
3. **Entity-specific mandatory checks**:
   - `decision`: MUST have all 4 elements (`提议方`, `事实依据`, `被否决方案代价与风险`, `复评触发条件`). If any is missing, **stop and ask/collect** before writing. If `--supersedes <old_id>` is passed, locate the old decision, link `替代旧决策`, and update the old row's `状态` to `已替代`.
   - `release`: If `环境 = prod` and `变更类型 = 代码发布`, check `完整镜像摘要` (full `sha256:...`, not truncated) and `回滚点`. If missing during an emergency, **emit a clear warning** (do not block emergency rollback logging). Auto-query `tasks` with `状态 = 待验收发版（本地 dev）` and propose linking them to `关联计划`. Use `template_id` from registry when creating.
   - `publish` & `feedback`: Enforce privacy redlines — reject raw secrets, candidate resumes/transcripts, or known opted-out/bounced emails.
   - `learning` entities (`subject`, `plan`, `note`): apply the defaults, `类型 ↔ 状态` matrix, template selection (`template_id` / `template_ids`), date initialization, and active-date touch rules defined in [templates/learning.md](../templates/learning.md).
4. Create via `notion-create-pages` (`allow_async: false`, `parent: { type: "data_source_id", data_source_id }`), and return the clickable Notion URL + summary. When `template_id` is passed, **omit `content`** (MCP forbids passing both); if initial body text was supplied or a follow-up step edits the body, `notion-fetch` until template headings materialize first, then add body text via `insert_content` (never `replace_content`).

---

## 3. `update <entity> <key-or-id> [fields...] [--registry=<path>]`

1. Load the active registry and verify `<entity>` belongs to `registry.template`; otherwise **STOP** and report the mismatch. Resolve target row via `notion-query-data-sources` (`mode: "rows"` exact match on key/title, or direct Notion page ID). If multiple matches occur, stop and list candidates.
2. **Stage / state validation**:
   - For `--dev` (`tasks` and `releases`): compare current status index vs target status index in `registry.databases.<db>.status_order`. Terminal override statuses (`已取消`, `已回滚`, `作废`) are allowed from any active state. Backward regression (e.g. `已上线` → `研发中`) is **blocked** unless `--force-regress` + explicit reason is provided.
   - For `--learning`: follow [templates/learning.md](../templates/learning.md) (no monotonic block; validate `notes`' `类型 ↔ 状态` matrix there).
3. **Targeted update only**:
   - Update fields via `notion-update-page` (`command: "update_properties"`).
   - If `--note` is given, `notion-fetch` first (confirming any async template blocks have materialized), then append a dated bullet via `command: "insert_content"` (`position: { type: "end" }`). For `--learning` `plans`, if a human added a trailing section below `## 进度日志（只增不改）`, use `after_content` anchored on the **last top-level log item** under that section (so insertion stays top-level after any nested children, extending upward only if text repeats per MCP rules), or on the `## 进度日志（只增不改）` heading line only when the section is currently empty. NEVER use `replace_content`.
4. **Release-to-Task & GTM Cascade** (when `update release <id> --status=已上线`):
   - Fetch the release's `关联计划` relation IDs and batch-update linked `tasks` currently in `待验收发版（本地 dev）` to `已上线` (appending release date + commit note).
   - Fetch linked `关联宣发` (`publishes`) items in `待准备` and print a reminder list for Operations (e.g., GSC re-indexing, Show HN, social posts).
   - If `含临时规则待关闭` is still checked, warn SRE immediately to close `*-allow-iap-ssh` or temporary deny rules.

5. **Post-update hook (`learning`)**: apply the date-touch and closure-hygiene rules defined in [templates/learning.md](../templates/learning.md).

---

## 4. `show release <id-or-commit> [--registry=<path>]` (Read-Only, `dev`)

0. Load the active registry (`--registry=<path>` or `<repo>/.agents/notion-hub.json`) and verify `registry.template === "dev"`; otherwise **STOP** and report the mismatch.

1. Query `releases` by page ID, title, or `Git Commit`.
2. Fetch full page content (`notion-fetch`) plus linked `关联计划` titles/SHAs.
3. Output a concise pre-deploy verification card:
   - Environment, Change Type, Services, Git Commit, Parameter Versions, Deploy Mode, Rollback Mode & Point, Linked Tasks, and remaining unchecked items in the Checklist.

---

## 5. `search <query> [--scope=all|<db>|docs] [--registry=<path>]` (Read-Only)

For `dev`, `<db>` is `tasks|decisions|releases|publishes|feedback`. For `learning`, `<db>` is `subjects|plans|notes`.

Never search the entire Notion workspace unbounded when an active registry exists. Always scope retrieval to that registry's `root_page_id` or target `data_source_id`.

### Routing Strategy (Structured First + Scoped Hybrid Search)
1. **Load the active registry** (`--registry=<path>` or `<repo>/.agents/notion-hub.json`) to resolve `root_page_id` and the active template's `data_source_id` URIs. Verify `registry.template` is supported (`dev` or `learning`); otherwise **STOP** and report the mismatch. If `--scope=<db>` is passed and `<db>` does not belong to `registry.template`, **STOP** and report the mismatch.
2. **Exact / Identifier queries** (key like `vega/...` or `tech/go/...`, decision ID like `#10` / `ADR-01`, 8-char Git Commit SHA, exact status/channel/stage/direction/type filter):
   - Query the relevant database directly via `notion-query-data-sources` (`mode: "rows"`) for zero-latency, 100% deterministic results. When `--scope=all`, route by column/enum ownership: in `learning`, `Key` queries check `subjects` and `plans` (`notes` has no `Key`), overlapping `状态` filters check every owning DB (e.g., `待开始`/`学习中` → `subjects`/`plans`), and single-DB enums route directly (e.g., `探究中`/`已作废` → `notes`); in `dev`, `已上线` checks `tasks`/`releases`.
3. **Semantic / Free-text queries** (e.g. "为什么不做首页轮播", "冷启动方法论", "GMP 死锁"):
   - When `--scope` targets a single database: run `notion-search` with `data_source_url` set to that DB's `collection://...` URI.
   - When `--scope=docs`: run `notion-search` with `page_url` set to `root_page_id` (or `legacy_archive_pages.theory_docs`, when present on `--dev`), prioritizing knowledge/reference pages.
   - When `--scope=all` (default): run **two scoped calls in parallel** — for `dev`: (a) `data_source_url: decisions` and (b) `page_url: root_page_id`; for `learning`: (a) `data_source_url: notes` and (b) `page_url: root_page_id` — then deduplicate by page ID.
   - If a record created in the **current session** is missing from `notion-search`, query its target DB directly via `notion-query-data-sources` (`mode: "rows"`, `string_contains` on its `Key` or title property — note this matches properties only, not page body).
4. **Superseded-Decision Resolution (Mandatory Anti-Stale Guard)**:
   - Whenever any search hit belongs to `decisions`, inspect its `状态`.
   - If `状态 = 已替代`, follow its `被替代于` relation (`notion-fetch`) and **display the active superseding decision right alongside the hit** so neither users nor agents accidentally act on an overturned decision.
5. **Output Format**:
   - For `dev`: **生效中决策** → **任务 / 发版 / 运营记录** → **知识与归档文档** (with clickable Notion URLs, status/date metadata, and a concise 1–2 line snippet).
   - For `learning`: **学习主题 (`subjects`)** → **学习计划 (`plans`)** → **知识与疑难点 (`notes`)** → **其他文档** (with clickable Notion URLs, type/status/date metadata, and a concise 1–2 line snippet).

---

## 6. `status [--registry=<path>]` (Read-Only Snapshot)

Load the active registry (`--registry=<path>` or `<repo>/.agents/notion-hub.json`) and dispatch by `registry.template` (stop on unknown template). Use `mode: "rows"` with server-side filters where possible (`≤1` nested group), and paginate via `next_cursor` → `start_cursor` until all matching rows are read.

For `learning`, run parallel queries across `subjects`, `plans`, and `notes` and render the 4 sections defined in [templates/learning.md](../templates/learning.md).

For `dev`, run parallel queries across the 5 databases and render a single concise dashboard:
1. **Active & Ready-to-Ship (`tasks`)**: counts & list of `架构通过` / `研发中` / `待验收发版（本地 dev）`.
2. **Pending / Active Releases (`releases`)**: any `待发布` / `迁移中` items or unclosed temporary rules.
3. **North Star Outreach Funnel (`feedback`)**: counts by `漏斗阶段` for `类型 = 外联线索` vs target (e.g. `6 booked → 3 completed Room→Report`).
4. **Upcoming / Overdue Decision Reviews (`decisions`)**: active decisions whose `复评日期` is within 7 days or past due.
5. **Active GTM / SEO Actions (`publishes`)**: `待准备` / `观察中` items sorted by date.

---

## 7. `audit [--registry=<path>]` (Read-Only Integrity Check)

Never mutates Notion. Load the active registry (`--registry=<path>` or `<repo>/.agents/notion-hub.json`) and dispatch by `registry.template` (stop on unknown template). Paginate `mode: "rows"` queries via `next_cursor` → `start_cursor` until all rows are fetched (compute exact ISO cutoff dates for day thresholds lacking a relative enum, such as `> 3` or `> 14 days`).

For `learning`, run the 4-point learning check defined in [templates/learning.md](../templates/learning.md) (single source of truth for its checks and thresholds).

For `dev`, compare live Notion rows against local repository facts (`git log`, `.pm/reqc/`, `.ops/delivery-ledger.md`, `.ops/prod-runbook.md`) and report findings grouped by severity:

1. **Repo ↔ Notion Task Drift**: `.pm/reqc/*.md` specs or merged local `dev` commits whose `tasks` row is missing or still stuck in `研发中` / `架构通过` instead of `待验收发版（本地 dev）`.
2. **Decision Hygiene Violations**: `decisions` rows missing any of the 4 mandatory fields (`提议方` / `事实依据` / `被否决方案代价与风险` / `复评触发条件`), or `生效中` decisions past `复评日期`.
3. **Incomplete or Stalled Releases**: `releases` stuck in `待发布` / `迁移中` > 3 days, or `prod` `代码发布` `已上线` rows missing full `sha256` digest or `回滚点`.
4. **Unclosed Temporary Ops Rules**: `releases` rows with `含临时规则待关闭 = true` or mentioning temporary firewall/SSH rules still open.
5. **Post-Release GTM / SEO Gaps**: `prod` releases marked `已上线` whose linked `publishes` (e.g. GSC/Sitemap submission) remain `待准备` or lack review notes > 7 days post-launch.
6. **Stale Outreach / Actions**: `feedback` (`外联线索`) stuck in `已触达` > 7 days, or `publishes` stuck in `观察中` > 7 days without update.
