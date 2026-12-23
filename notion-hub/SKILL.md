---
name: notion-hub
description: >-
  Structured Notion workspace management skill powered by Notion MCP. Use when
  initializing a project Notion hub from reusable templates (`create --dev`,
  `create --learning`, extensible to other `--type` templates), adding or
  updating structured records (dev: tasks/decisions/releases/publishes/feedback;
  learning: subjects/plans/notes), or running `status` and read-only `audit`
  checks.
---

# Notion Hub (`notion-hub`)

Standardized, template-driven Notion operations for multi-agent product, engineering, SRE, and growth teams as well as personal learning trackers. Uses the connected `notion_notion` MCP server directly (zero extra API tokens) and binds each workspace/repository to its Notion IDs via `<repo>/.agents/notion-hub.json` (or `--registry=<path>`).

## Commands

All commands except `--help` accept an optional `[--registry=<path>]` (defaults to `<repo>/.agents/notion-hub.json`).

| Command | Purpose | Mutates Notion? |
| --- | --- | --- |
| `create --type=<name> [--registry=<path>] [--apply]` (aliases: `create --dev`, `create --learning`) | Bootstrap or idempotently upgrade databases, relations, views, and templates under a target Notion root page, then write the resolved registry file. **Default is dry-run preview; pass `--apply` to write.** | Only with `--apply` |
| `add <entity> [fields...]` | Create a validated record in the active template's entities (`dev`: `task` \| `decision` \| `release` \| `publish` \| `feedback`; `learning`: `subject` \| `plan` \| `note`) using schema checks and page templates. | Yes |
| `update <entity> <key-or-id> [fields...]` | Update managed properties or append dated progress notes without overwriting human-edited body content. Supports monotonic stage guard (`--dev`) and template-specific cascades/touches. | Yes |
| `show release <id-or-commit>` | (`--dev`) Read-only pre-deploy summary of release scope, linked tasks, migrations, rollback point, and checklist. | No |
| `search <query> [--scope=all\|<db>\|docs]` | Scoped hybrid search across the active Notion hub: exact structured queries on databases + `root_page_id`-bounded semantic/BM25 `notion-search` on docs, with template-specific resolution (e.g. `--dev` superseded decisions). | No |
| `status` | One-screen operational snapshot tailored to the active template (`dev`: active work, ready-to-ship, outreach funnel, reviews, GTM; `learning`: active subjects, mainline/in-progress plans, open blockers, upcoming reviews). | No |
| `audit` | Read-only cross-check tailored to the active template (`dev`: 6-point repo ↔ Notion & ops drift check; `learning`: 4-point stale subject/plan, overdue blocker, missing output, and missing blocker-resolution summary check). | No |
| `--help` | Print command list, installed templates, and default `.agents/notion-hub.json` status (if present). | No |

## Registered Templates

| Flag | Template File | Scope |
| --- | --- | --- |
| `--dev` / `--type=dev` | [templates/dev.md](./templates/dev.md) | 5 interconnected databases for software product startups: Roadmap (`tasks`), Product & Arch Decisions (`decisions`), Release & Ops Changes (`releases`), GTM/SEO Publishing (`publishes`), Seed Users & Feedback (`feedback`). |
| `--learning` / `--type=learning` | [templates/learning.md](./templates/learning.md) | 3 interconnected databases for structured personal/technical learning: Subjects (`subjects`, grouped by `方向`), Plans & inline Progress Logs (`plans`), and Theory / Blockers / Practice Notes (`notes`). |

To extend with future workspace types (e.g. `--ops`, `--content`, `--personal`), add `templates/<name>.md` following the structure in `templates/dev.md`, register it in the table above, and add its entity/routing branches in `references/workflows.md` and `references/registry-schema.md`.

## Hard Guardrails (Never Violate)

1. **Read-before-write & Registry First**:
   - Before any Notion operation, read `--registry=<path>` or `<repo>/.agents/notion-hub.json` (format in [references/registry-schema.md](./references/registry-schema.md)) and read `notion://docs/notion-flavored-markdown-spec` before writing page content.
   - Never hardcode or guess database/data-source IDs when a registry exists. Never store API keys, tokens, or secrets in `.agents/notion-hub.json` (or any `--registry=<path>` file).
2. **Dry-run Default & Zero Silent Recreation**:
   - `create` MUST run in preview mode unless `--apply` is explicitly given.
   - If a lookup fails due to permission error, network failure, name collision, or column-type conflict, **stop and report**. Never recreate a database because a query returned empty or errored.
3. **Non-Destructive Updates Only**:
   - Use `notion-update-page` with `command: "update_properties"` for fields and `command: "insert_content"` to append dated updates. Never wipe or overwrite human-edited body sections with `replace_content`.
   - Never delete Notion pages/rows to retire work; transition status to `已替代` / `已取消` / `作废` / `已停损` (`--dev`) or `已放弃` / `已取消` / `已作废` (`--learning`).
4. **Monotonic Stage Guard (`--dev`)**:
   - Never allow a late/out-of-order event to regress a `--dev` `task` or `release` stage backward (e.g., `已上线` → `研发中` or `待验收发版（本地 dev）` → `架构通过`) unless explicitly instructed with `--force-regress` and a reason. (`--learning` allows free status transitions including reopening completed items.)
5. **Mandatory 4-Element Decision Rule**:
   - `add decision` MUST reject writes missing any of: `提议方`, `事实依据`, `被否决方案代价与风险`, `复评触发条件` (anti-echo-chamber rule).
   - When superseding a prior decision (`--supersedes`), update the old decision's status to `已替代` and link both via `替代旧决策`.
6. **Notion = Mirror / Hub; Repo = Execution Truth (`--dev`)**:
   - For `--dev`, local specs (`.pm/reqc/`, `.arch/`, `.ops/prod-runbook.md`, `.ops/delivery-ledger.md`) remain execution sources of truth. A Notion outage or validation warning MUST NEVER block code merges, production deploys, or emergency rollbacks. (For `--learning`, Notion `notes` pages are the default theory store.)
   - For `prod` releases missing full `sha256` image digest or rollback point, emit a prominent warning during `add`/`update` and flag in `audit`, without blocking emergency rollback logging.
7. **Privacy & Security Redlines**:
   - Never write secrets, passwords, private keys, connection strings, raw candidate resumes, full interview transcripts, or unverified spam signups into Notion.
   - Never re-import bounced or opted-out email contacts during migrations.
8. **Single-Writer Discipline (Multi-Agent Teams, `--dev`)**:
   - **R&D Coordinator (`消息枢纽`)**: owns dev pipeline status sync (`codex-arch-arv 0/0/0` → `架构通过`, sub-ticket merge → child SHA, final merge → `待验收发版（本地 dev）`). Skip intermediate review rounds and worktree churn.
   - **SRE / Ops (`运维团队`)**: owns `releases` deploys, infra/secret/firewall changes, and rollback records.
   - **Operations (`运营团队`)**: owns `publishes` and `feedback` (outreach funnel, GSC, real interviewer feedback).
   - **Product Center (`产品中心`)**: owns task creation/finalization and cross-team `decisions`.

## Detailed Execution Playbooks

Load these references on demand when executing the corresponding command:
- **Template DDL, views & page templates**: [templates/dev.md](./templates/dev.md) | [templates/learning.md](./templates/learning.md)
- **Registry file format (`.agents/notion-hub.json`)**: [references/registry-schema.md](./references/registry-schema.md)
- **Step-by-step runbooks (`create` / `add` / `update` / `show` / `search` / `status` / `audit`)**: [references/workflows.md](./references/workflows.md)
