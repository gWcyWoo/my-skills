# IOLE MCP 安装

IOLE 只安装它实际调用的外部 MCP。来源适配、设计取数和本机执行工具分开处理。

## 依赖清单

| MCP | 何时需要 | IOLE / ICP 使用的工具 |
|---|---|---|
| `google-sheets` | 入口或递归子节点是 Google Sheets | `get_sheet_data`、`list_sheets`、`update_cells`、`batch_update_cells` |
| `apifox-new-mcp` | 行数据含接口描述，Stage 2 需要取得真实接口契约 | `listAccessibleProjects`、`getStructureInfo`、`readEntityDetails` |

以下能力不加入外部 MCP 安装清单：

- 周期执行使用当前宿主内置的定时/自动化调度能力（如有），无需安装额外外部 MCP。
- 设计稿数据由 `icp/extract/scripts/design_fetch.py` 按引用地址分流到平台适配器获取（蓝湖 `lanhu_fetch.py`、自建平台 `selfhost_fetch.py`），不经任何设计平台 MCP。
- 本地 JSON 来源由 `icpl` 读取，不需要 MCP。
- Git 提交、推送和 MR 交付不是 IOLE 取数 MCP。
- Android 运行和视觉验证不是 IOLE 取数 MCP。
- `icpd`、`icpf` 尚未提供时，不提前安装或虚构钉钉、飞书 MCP；对应来源启用时再补适配器和安装说明。

## Google Sheets

前置条件：

1. 安装 `uv`。
2. 准备 Google Service Account JSON。
3. 把目标表格共享给该 Service Account 的邮箱，并授予编辑权限。

在当前 Agent 宿主的 MCP 配置中按以下参数注册 stdio 服务 `google-sheets`：

- 启动命令：`uv run --script /absolute/path/to/.agents/skills/icps/scripts/icps_google_sheets_mcp.py`
- 环境变量：
  - `SERVICE_ACCOUNT_PATH=/absolute/path/to/service-account.json`
  - `ENABLED_TOOLS=get_sheet_data,update_cells,batch_update_cells,list_sheets`

必须使用仓库内的 `icps_google_sheets_mcp.py`：它固定上游版本，并对失效连接做有限重试。不要直接安装另一个同名 Google Sheets MCP 替代它。

## Apifox

令牌只通过环境变量传入，不把令牌明文写进仓库。在当前 Agent 宿主的 MCP 配置中注册 HTTP 服务 `apifox-new-mcp`：

- URL：`https://api.apifox.com/mcp`
- 鉴权：Bearer Token（读取环境变量 `APIFOX_ACCESS_TOKEN`）
- 必需请求头：`X-Apifox-Api-Version: 2025-09-01`

## 验证

配置完成后重载或重启当前宿主，并在新会话中确认宿主已暴露以下逻辑工具（具体工具前缀随宿主命名规范而异）：

- Google Sheets：`get_sheet_data`、`batch_update_cells`（及按需 `list_sheets`、`update_cells`）
- Apifox：`listAccessibleProjects`、`getStructureInfo`、`readEntityDetails`

仅看到已配置或已列出服务只能证明配置存在；实际读取一张已授权表格、列出一次 Apifox 项目，才能证明连接和凭据可用。
