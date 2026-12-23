# Project Registry Schema (`.agents/notion-hub.json`)

Each project repository stores its Notion bindings in `<repo>/.agents/notion-hub.json`.  
**Security Rule**: Store **only** public Notion UUIDs, `collection://` URIs, template version, property names, and allowed enum values. **NEVER** store API keys, OAuth tokens, passwords, or PII.

## JSON Structure

```json
{
  "schema_version": 1,
  "project": "vega",
  "template": "dev",
  "template_version": "1.0.0",
  "root_page_id": "43793081-d0b8-8163-968a-c92a7cb7ec66",
  "legacy_archive_pages": {
    "strategy_index": "43c93081-d0b8-8179-bdd4-de68ab863875",
    "theory_docs": "43c93081-d0b8-81e7-9429-f74a0a4c6c4a"
  },
  "databases": {
    "tasks": {
      "title": "Vega 计划清单",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "key_property": "Key",
      "title_property": "任务",
      "status_property": "状态",
      "status_order": [
        "待启动",
        "原型定稿",
        "架构通过",
        "研发中",
        "待验收发版（本地 dev）",
        "已上线"
      ]
    },
    "decisions": {
      "title": "Vega 产品决策库",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "key_property": "决策编号",
      "title_property": "决策标题",
      "status_property": "状态"
    },
    "releases": {
      "title": "Vega 版本发布跟踪",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "title_property": "发布单名称",
      "status_property": "状态",
      "template_id": "<page-template-uuid>",
      "status_order": ["待发布", "迁移中", "已上线"]
    },
    "publishes": {
      "title": "Vega 运营发布与渠道跟踪",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "title_property": "动作名称",
      "status_property": "状态"
    },
    "feedback": {
      "title": "Vega 种子用户与反馈库",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "title_property": "线索/主题",
      "stage_property": "漏斗阶段"
    }
  },
  "local_sources_of_truth": {
    "reqc_dir": ".pm/reqc",
    "arch_dir": ".arch",
    "delivery_ledger": ".ops/delivery-ledger.md",
    "prod_runbook": ".ops/prod-runbook.md"
  },
  "north_star": {
    "window": "2026-12-20..2027-01-02",
    "target_booked_interviews": 6,
    "target_completed_external_rooms": 3
  }
}
```

## Lookup Rules

1. Default registry path is `<repo>/.agents/notion-hub.json` (pass `--registry=<path>` for personal non-repo directories or to keep a second template alongside an existing registry, using a separate, non-nested `root_page_id` per hub — neither page may be a descendant of the other — so `search` `page_url` scoping does not cross hubs). Always resolve `data_source_id` (`collection://...`) from the active registry before calling `notion-query-data-sources`, `notion-create-pages`, or `notion-update-data-source`.
2. If the target registry file already exists and `existing.template !== requested_template`, **STOP immediately** and ask for a separate `--registry=<path>` — never overwrite an existing template binding.
3. If the target registry file does not exist yet:
   - For `create --<type>`: ask or inspect the target Notion `root_page_id`, run dry-run preview first, and write the registry file only after `--apply` succeeds and readback verification passes.
   - For any other command (`add`, `update`, `show release`, `search`, `status`, `audit`): instruct the user to run `create --<type>` first (or confirm `root_page_id` to bind existing databases, or pass `--registry=<path>` if already bound elsewhere).

## Template Variant: `learning`

```json
{
  "schema_version": 1,
  "project": "personal-learning",
  "template": "learning",
  "template_version": "1.0.0",
  "root_page_id": "<uuid>",
  "databases": {
    "subjects": {
      "title": "Personal 学习主题库",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "key_property": "Key",
      "title_property": "主题",
      "status_property": "状态"
    },
    "plans": {
      "title": "Personal 学习计划与进度",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "key_property": "Key",
      "title_property": "计划/里程碑",
      "status_property": "状态",
      "template_id": "<page-template-uuid>"
    },
    "notes": {
      "title": "Personal 知识与疑难库",
      "database_id": "<uuid>",
      "data_source_id": "collection://<uuid>",
      "title_property": "标题",
      "status_property": "状态",
      "template_ids": {
        "theory_practice": "<page-template-uuid>",
        "blocker": "<page-template-uuid>"
      }
    }
  }
}
```
