#!/usr/bin/env python3
"""IOLE — 调度器 + 运行台账。

  source   链接 → 存储适配 skill 名(工厂)。树里每个节点各自走一次,
           所以一棵树可以混不同来源的节点。
  record   把节点(含 icpx 取到的行数据)落盘。重录只覆盖数据,不动进度。
  status   计划 + 进度 + 还没录入的子节点。
  next     按叶优先顺序交出下一个待做节点,并标记 doing。
  mark     标记 done / partial / failed / pending(重试)。
  pick     按标题定位节点并标记 doing(用于 --fix 单页修复)。

台账让长流程可中断续跑:处理一个标记一个,进度不丢、节点不漏、不重做。

iole 不读表(适配 skill 读)、不调设计平台 API(icp 调)、不解析设计、不写代码。
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "iole.run"
STATUSES = ("pending", "doing", "done", "partial", "failed", "blocked")
LOG_DIR = Path.home() / ".agents" / "logs" / "iole"

# 工厂表:域名模式 → (kind, skill)。新增来源只加一行。
SOURCES = [
    (re.compile(r"docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]+)"), "google-sheet", "icps"),
    (re.compile(r"(?:alidocs\.)?dingtalk\.com/\S*?([A-Za-z0-9_-]{8,})"), "dingtalk-doc", "icpd"),
    (re.compile(r"(?:feishu\.cn|larksuite\.com)/sheets/([A-Za-z0-9_-]+)"), "feishu-sheet", "icpf"),
    (re.compile(r"^((?:/|\.\.?/)\S+\.json)$"), "local-file", "icpl"),
]


def emit(ok, payload, code=0):
    print(json.dumps({"ok": ok, **payload}, ensure_ascii=False, sort_keys=True))
    return code


def _log(cmd, args_dict, output):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entry = {"t": datetime.now(timezone.utc).isoformat(), "cmd": cmd,
             "args": args_dict, "output": output}
    with open(LOG_DIR / f"{day}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


# ------------------------------------------------------------------ 工厂

def resolve_source(link):
    for pattern, kind, skill in SOURCES:
        m = pattern.search(link)
        if m:
            out = {"kind": kind, "skill": skill, "doc_id": m.group(1)}
            gid = re.search(r"[#&?]gid=(\d+)", link)
            if gid:
                out["gid"] = gid.group(1)
            return out
    return None


def cmd_source(args):
    src = resolve_source(args.link)
    if src is None:
        return emit(False, {"errors": [{"code": "unknown_source", "where": args.link,
                                        "detail": "无对应存储适配 skill,须先在 SOURCES 注册"}]}, 1)
    return emit(True, {"source": src})


# ------------------------------------------------------------------ 台账

def load_run(path):
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save_run(path, run):
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_text(json.dumps(run, ensure_ascii=False, sort_keys=True, indent=1) + "\n",
                   encoding="utf-8")
    tmp.replace(Path(path))


def leaf_first(root, children):
    """DFS 后序。回边(目标已在当前路径上)记下并剔出排序——导航图本就有环,
    回边靠 route 名绑定,与实现顺序无关。节点类型无关,异构树同样适用。"""
    order, done, on_path, cycle_edges = [], set(), set(), []
    stack = [(root, iter(children.get(root, [])))]
    on_path.add(root)
    while stack:
        node, kids = stack[-1]
        descended = False
        for kid in kids:
            if kid in done or kid not in children:
                continue
            if kid in on_path:
                if [node, kid] not in cycle_edges:
                    cycle_edges.append([node, kid])
                continue
            on_path.add(kid)
            stack.append((kid, iter(children.get(kid, []))))
            descended = True
            break
        if not descended:
            stack.pop()
            on_path.discard(node)
            done.add(node)
            order.append(node)
    return order, cycle_edges


def child_map(nodes):
    out = {}
    for nid, node in nodes.items():
        kids = []
        for kid in node.get("children") or []:
            if kid != nid and kid in nodes and kid not in kids:
                kids.append(kid)
        out[nid] = kids
    return out


def undiscovered(nodes):
    """被引为子节点、却还没 record 进来的 —— 递归建树尚未完成。"""
    missing = []
    for nid, node in nodes.items():
        for kid in node.get("children") or []:
            if kid not in nodes and {"where": nid, "detail": kid} not in missing:
                missing.append({"where": nid, "detail": kid})
    return missing


def plan(run):
    nodes = run["nodes"]
    order, cycle_edges = leaf_first(run["root"], child_map(nodes))
    return order, cycle_edges, sorted(set(nodes) - set(order))


def cmd_record(args):
    doc = json.loads(Path(args.nodes).read_text(encoding="utf-8"))
    incoming = doc.get("nodes") or {}
    if not incoming:
        return emit(False, {"errors": [{"code": "empty_nodes", "where": args.nodes}]}, 1)

    run = load_run(args.run)
    if run is None:
        root = args.root or doc.get("root")
        if not root:
            return emit(False, {"errors": [{"code": "missing_root",
                                            "detail": "首次 record 须给 --root"}]}, 1)
        run = {"schema": SCHEMA, "link": args.link, "role": args.role, "mr": args.mr if args.mr is not None else 0,
               "root": root, "nodes": {}, "progress": {}}
    else:
        conflicts = []
        if args.root and args.root != run["root"]:
            conflicts.append(f"root: run={run['root']} vs arg={args.root}")
        if args.link and args.link != run.get("link"):
            conflicts.append(f"link: run={run.get('link')} vs arg={args.link}")
        if args.role and args.role != run.get("role"):
            conflicts.append(f"role: run={run.get('role')} vs arg={args.role}")
        if args.mr is not None and str(args.mr) != str(run.get("mr")):
            conflicts.append(f"mr: run={run.get('mr')} vs arg={args.mr}")
        if conflicts:
            return emit(False, {"errors": [{"code": "param_conflict",
                        "detail": "; ".join(conflicts)}]}, 1)

    added, updated = [], []
    for nid, node in incoming.items():
        if nid in run["nodes"]:
            updated.append(nid)
        else:
            added.append(nid)
            # 进度只在首次录入时初始化,重录不回退已完成的节点
            run["progress"][nid] = {"status": "pending", "pr": None, "error": None}
        run["nodes"][nid] = node

    if run["root"] not in run["nodes"]:
        return emit(False, {"errors": [{"code": "unknown_root", "where": run["root"]}]}, 1)

    save_run(args.run, run)
    return emit(True, {"added": sorted(added), "updated": sorted(updated),
                       "undiscovered": undiscovered(run["nodes"])})


def cmd_status(args):
    run = load_run(args.run)
    if run is None:
        return emit(False, {"errors": [{"code": "no_run", "where": args.run}]}, 1)

    pending_discovery = undiscovered(run["nodes"])
    order, cycle_edges, unreachable = plan(run)
    counts = {s: 0 for s in STATUSES}
    for nid in order:
        counts[run["progress"][nid]["status"]] += 1

    out = {"root": run["root"], "role": run.get("role"), "mr": run.get("mr"),
           "counts": counts, "execution_order": order}
    if cycle_edges:
        out["cycle_edges"] = cycle_edges
    if unreachable:  # 从 root 到不了的节点,报出来不静默丢弃
        out["unreachable"] = unreachable
    if pending_discovery:
        out["undiscovered"] = pending_discovery

    if args.format == "table":
        print(render(run, out))
        return 0
    return emit(True, out)


def cmd_next(args):
    run = load_run(args.run)
    if run is None:
        return emit(False, {"errors": [{"code": "no_run", "where": args.run}]}, 1)

    missing = undiscovered(run["nodes"])
    if missing:  # 建树没完,现在发顺序会漏页
        return emit(False, {"errors": [dict(code="undiscovered_child", **m) for m in missing]}, 1)

    order, cycle_edges, _ = plan(run)

    children = child_map(run["nodes"])
    back = {(a, b) for a, b in cycle_edges}
    blocked_nodes = {nid for nid in order if run["progress"][nid]["status"] == "blocked"}
    target = None
    for nid in order:
        st = run["progress"][nid]["status"]
        if st != "pending":
            continue
        # A back edge does not control topological ordering, but a known blocked
        # dependency still prevents safely executing the dependent page.
        search, seen, blocked_dependency = [nid], set(), False
        while search and not blocked_dependency:
            dependency = search.pop()
            if dependency in blocked_nodes:
                blocked_dependency = True
            elif dependency not in seen:
                seen.add(dependency)
                search.extend(children[dependency])
        if blocked_dependency:
            continue
        if all(run["progress"][k]["status"] in ("done", "partial", "failed")
               for k in children[nid] if (nid, k) not in back):
            target = nid
            break
    if target is None:
        doing = [n for n in order if run["progress"][n]["status"] == "doing"]
        blocked = [n for n in order if run["progress"][n]["status"] == "blocked"]
        pending = sum(1 for n in order if run["progress"][n]["status"] == "pending")
        remaining = len(doing) + len(blocked) + pending
        if doing or blocked or pending:
            result = {"done": False, "remaining": remaining}
            if doing:
                result["waiting"] = doing
            if blocked:
                result["blocked"] = blocked
            return emit(True, result)
        skipped = [n for n in order
                   if run["progress"][n]["status"] in ("partial", "failed")]
        return emit(True, {"done": True, "remaining": 0,
                           **({"skipped": skipped} if skipped else {})})

    if not args.check:
        run["progress"][target]["status"] = "doing"
        save_run(args.run, run)

    node = run["nodes"][target]
    deps = [{"node_id": k, "title": run["nodes"][k].get("title"),
             "route": run["nodes"][k].get("route"),
             "pr": run["progress"][k].get("pr")}
            for k in children[target]]
    remaining = sum(1 for n in order if run["progress"][n]["status"] not in ("done", "partial", "failed"))
    return emit(True, {"node_id": target, "node": node, "depends_on": deps,
                       "remaining": remaining})


def cmd_mark(args):
    if args.check and args.status != "done":
        return emit(False, {"errors": [{"code": "check_requires_done"}]}, 1)
    run = load_run(args.run)
    if run is None:
        return emit(False, {"errors": [{"code": "no_run", "where": args.run}]}, 1)
    if args.node not in run["nodes"]:
        return emit(False, {"errors": [{"code": "unknown_node", "where": args.node}]}, 1)
    if args.status in ("failed", "blocked") and not args.error:
        return emit(False, {"errors": [{"code": "missing_error",
                                        "detail": "标记 failed/blocked 必须给 --error"}]}, 1)
    if args.status in ("done", "partial"):
        title = run["nodes"][args.node].get("title", "")
        if not title:
            return emit(False, {"errors": [{"code": "missing_title",
                                            "detail": "节点缺少 title,无法定位 icp 工作目录"}]}, 1)
        iole_doc_dir = Path(args.run).resolve().parent
        base = iole_doc_dir.parent.parent
        icp_dir = base / "icp" / title
        required = ["layout-blueprint.json", "api-contract.json"]
        if args.status == "done":
            required.append("behavior-result.json")
        missing = [f for f in required if not (icp_dir / f).exists()]
        if missing:
            return emit(False, {"errors": [{"code": "missing_evidence",
                        "icp_dir": str(icp_dir),
                        "detail": f"icp 产物缺失: {missing}"}]}, 1)
        if args.status == "done":
            for name in ("layout-blueprint.json", "api-contract.json"):
                try:
                    artifact = json.loads((icp_dir / name).read_text(encoding="utf-8"))
                    valid_artifact = isinstance(artifact, dict) and bool(artifact)
                except (OSError, UnicodeError, ValueError):
                    valid_artifact = False
                if not valid_artifact:
                    return emit(False, {"errors": [{"code": "invalid_evidence",
                                "where": str(icp_dir / name),
                                "detail": "产物须为可读取的非空 JSON 对象"}]}, 1)
            try:
                result = json.loads((icp_dir / "behavior-result.json").read_text(encoding="utf-8"))
                total, passed = result["behavior_total"], result["behavior_passed"]
                valid = (type(total) is int and type(passed) is int
                         and total > 0 and passed == total
                         and result["mock_violations"] == [])
                group_total = 0
                for name in ("positive", "negative"):
                    group = result[name]
                    count, successes = group["total"], group["passed"]
                    valid = valid and (type(count) is int and type(successes) is int
                                       and count >= 0 and successes == count
                                       and group["failed"] == [])
                    if type(count) is int:
                        group_total += count
                valid = valid and group_total == total
            except (OSError, UnicodeError, ValueError, TypeError, KeyError):
                valid = False
            if not valid:
                return emit(False, {"errors": [{"code": "invalid_behavior_result",
                            "icp_dir": str(icp_dir),
                            "detail": "behavior-result.json 须有非零且全部通过、分组计数一致的有效结果"}]}, 1)

    if args.check:
        return emit(True, {"node_id": args.node, "checked": "done", "written": False})

    cell = run["progress"][args.node]
    cell["status"] = args.status
    cell["error"] = args.error if args.status in ("failed", "partial", "blocked") else None
    if args.pr:
        cell["pr"] = args.pr
    save_run(args.run, run)

    order, _, _ = plan(run)
    return emit(True, {"node_id": args.node, "status": args.status,
                       "remaining": sum(1 for n in order
                                        if run["progress"][n]["status"] not in ("done", "partial", "failed"))})


def cmd_pick(args):
    run = load_run(args.run)
    if run is None:
        return emit(False, {"errors": [{"code": "no_run", "where": args.run}]}, 1)
    matches = [nid for nid, n in run["nodes"].items() if n.get("title") == args.title]
    if not matches:
        return emit(False, {"errors": [{"code": "unknown_title", "where": args.title}]}, 1)
    if len(matches) > 1:
        return emit(False, {"errors": [{"code": "duplicate_title", "where": args.title,
                    "detail": f"多个节点标题相同: {matches}"}]}, 1)
    target = matches[0]

    cell = run["progress"][target]
    cell["status"] = "doing"
    cell["error"] = None
    save_run(args.run, run)

    children = child_map(run["nodes"])
    node = run["nodes"][target]
    deps = [{"node_id": k, "title": run["nodes"][k].get("title"),
             "route": run["nodes"][k].get("route"),
             "pr": run["progress"][k].get("pr")}
            for k in children[target]]
    order, _, _ = plan(run)
    remaining = sum(1 for n in order if run["progress"][n]["status"] not in ("done", "partial", "failed"))
    return emit(True, {"node_id": target, "node": node, "depends_on": deps,
                       "remaining": remaining})


def render(run, out):
    nodes, progress = run["nodes"], run["progress"]
    kids = child_map(nodes)
    name = lambda i: nodes.get(i, {}).get("title", i)
    mark = {"pending": "·", "doing": "▶", "done": "✓", "partial": "△", "failed": "✗", "blocked": "!"}
    lines = [f"root={name(run['root'])}  role={run.get('role')}  mr={run.get('mr')}  "
             + "  ".join(f"{k}={v}" for k, v in out["counts"].items()),
             "", "| # | 状态 | node | 标题 | 来源 | route | 依赖(先实现) | pr |",
             "|---|---|---|---|---|---|---|---|"]
    for i, nid in enumerate(out["execution_order"], 1):
        n, p = nodes[nid], progress[nid]
        deps = "、".join(name(k) for k in kids[nid]) or "—"
        lines.append(f"| {i} | {mark[p['status']]} | {nid} | {n.get('title','—')} | "
                     f"{n.get('source_skill','—')} | {n.get('route','—')} | {deps} | "
                     f"{p.get('pr') or '—'} |")
    for a, b in out.get("cycle_edges", []):
        lines.append(f"\n回边(按 route 绑定,不参与排序): {name(a)} → {name(b)}")
    if out.get("unreachable"):
        lines.append(f"\n从 root 不可达: {'、'.join(name(i) for i in out['unreachable'])}")
    for m in out.get("undiscovered", []):
        lines.append(f"\n未录入子节点: {name(m['where'])} → {m['detail']}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="iole.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("source", help="链接 → 存储适配 skill")
    s.add_argument("--link", required=True)
    s.set_defaults(fn=cmd_source)

    rec = sub.add_parser("record", help="把节点(含行数据)落盘")
    rec.add_argument("--nodes", required=True)
    rec.add_argument("--root")
    rec.add_argument("--link")
    rec.add_argument("--role")
    rec.add_argument("--mr", type=int, default=None, choices=(0, 1, 2))
    rec.set_defaults(fn=cmd_record)

    st = sub.add_parser("status", help="计划 + 进度")
    st.add_argument("--format", choices=("json", "table"), default="json")
    st.set_defaults(fn=cmd_status)

    nx = sub.add_parser("next", help="交出下一个待做节点并标记 doing")
    nx.add_argument("--check", action="store_true", help="仅查询下一个节点，不改台账")
    nx.set_defaults(fn=cmd_next)

    mk = sub.add_parser("mark", help="标记节点状态")
    mk.add_argument("--node", required=True)
    mk.add_argument("--status", required=True, choices=STATUSES)
    mk.add_argument("--pr")
    mk.add_argument("--error")
    mk.add_argument("--check", action="store_true", help="仅检查 done 前提，不改台账")
    mk.set_defaults(fn=cmd_mark)

    pk = sub.add_parser("pick", help="按标题定位节点并标记 doing")
    pk.add_argument("--title", required=True)
    pk.set_defaults(fn=cmd_pick)

    for p in (rec, st, nx, mk, pk):
        p.add_argument("--run", required=True)

    args = ap.parse_args(argv)
    import io
    buf = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = buf
    try:
        code = args.fn(args)
    finally:
        sys.stdout = old_stdout
    output = buf.getvalue()
    if output:
        print(output, end="")
    args_dict = {k: v for k, v in vars(args).items() if k not in ("fn",)}
    parsed = None
    try:
        parsed = json.loads(output)
    except (json.JSONDecodeError, TypeError):
        parsed = output.strip()
    _log(args.cmd, args_dict, parsed)
    return code


if __name__ == "__main__":
    sys.exit(main())
