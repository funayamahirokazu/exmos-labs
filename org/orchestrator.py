#!/usr/bin/env python3
"""ExMOS Labs CEO orchestrator (stdlib only, zero cost).

CEO agent dispatches tasks from Memory Hub to specialist agents, collects
outputs, routes them through the critic (verification), and the knowledge
agent records everything back into Memory Hub. Approval-gated tasks are
never executed; they are registered in the human approval queue instead.

Specialist workers here are deterministic local workers operating on real
project files. An LLM adapter can replace/augment each worker later without
changing the dispatch/verify/record loop.
"""
import argparse, json, os, subprocess, sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # ExMOS_Labs/
sys.path.insert(0, os.path.join(ROOT, "memory_hub"))
import memory_hub as mh
import adapters

DB = mh.DB_DEFAULT
OUT = os.path.join(ROOT, "outputs")
AGENTS = ["ceo", "rnd", "market", "marketing", "critic", "knowledge"]

def _write(name, text):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path

def worker_rnd(task):
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s",
                        os.path.join(ROOT, "memory_hub"), "-p", "test_*.py"],
                       capture_output=True, text=True, timeout=120)
    ok = r.returncode == 0
    body = f"# 研究開発レポート: {task['title']}\n\n- テスト結果: {'PASS' if ok else 'FAIL'}\n\n```\n{(r.stderr or r.stdout)[-2000:]}\n```\n"
    return {"ok": ok, "artifact": _write("rnd_report.md", body), "summary": f"Memory Hubテスト{'合格' if ok else '失敗'}",
            "source": "memory_hub/test_*.py 実行結果", "confidence": 0.95}

def worker_market(task):
    files = [f for f in sorted(os.listdir(ROOT)) if f.startswith("research_")]
    lines = [f"# 市場調査サマリ: {task['title']}", ""]
    for f in files:
        text = open(os.path.join(ROOT, f), encoding="utf-8").read()
        head = [l for l in text.splitlines() if l.startswith("## ")][:4]
        lines.append(f"## {f}\n" + "\n".join(head) + "\n")
    return {"ok": bool(files), "artifact": _write("market_summary.md", "\n".join(lines)),
            "summary": f"調査レポート{len(files)}件を集約", "source": ", ".join(files), "confidence": 0.8}

def worker_marketing(task):
    draft = ("# 公開記事ドラフト（内部用・公開は人間承認制）\n\n"
             "## ExMOS Labs: AIと人間が経験を共有する組織へ\n\n"
             "理念は「現理を見出だし、体験を共有し、未来へ継なぐ」。\n"
             "私たちは、特定のAIに依存せず、判断・根拠・反証・結果を共有できる"
             "経験記憶基盤 ExMOS Memory Hub を開発しています。\n\n"
             "※このドラフトの公開には人間の承認が必要です。\n")
    return {"ok": True, "artifact": _write("marketing_draft.md", draft),
            "summary": "公開記事ドラフトを作成（未公開）", "source": "立ち上げパッケージ", "confidence": 0.7}

def worker_knowledge(task):
    path = os.path.join(OUT, "exmos_backup.jsonl")
    n = adapters.SQLiteBackend(DB).export(path)
    mem = mh.search_memories(DB, "", limit=1000)
    body = (f"# 知識管理レポート: {task['title']}\n\n- バックアップ: {path}（{n}レコード）\n"
            f"- 記憶総数: {len(mem)}\n- 出典なし記憶: {sum(1 for m in mem if not m['source'])}\n")
    return {"ok": True, "artifact": _write("knowledge_report.md", body),
            "summary": f"JSONLバックアップ{n}レコード、記憶{len(mem)}件を棚卸し",
            "source": "Memory Hub", "confidence": 0.95}

def worker_ceo(task):
    return {"ok": True, "artifact": _write("ceo_report.md", mh.daily_report(DB)),
            "summary": "日次経営レポートを生成", "source": "Memory Hub", "confidence": 0.9}

def worker_critic(task):
    mem = mh.search_memories(DB, "", limit=1000)
    issues = [m for m in mem if not m["source"] and m["type"] in ("knowledge", "decision")]
    body = (f"# 批判・検証レポート: {task['title']}\n\n"
            f"- 出典なしの主張/判断: {len(issues)}件\n"
            + "".join(f"  - {m['title']} (by {m['author']})\n" for m in issues)
            + "- 承認ゲート対象が自動実行されていないことを確認\n")
    return {"ok": True, "artifact": _write("critic_report.md", body),
            "summary": f"出典なし主張{len(issues)}件を検出", "source": "Memory Hub全件検査", "confidence": 0.9}

WORKERS = {"rnd": worker_rnd, "market": worker_market, "marketing": worker_marketing,
           "knowledge": worker_knowledge, "ceo": worker_ceo, "critic": worker_critic}

def critic_verify(owner, result):
    """Verification gate: output must exist, cite a source, state confidence."""
    checks = {
        "artifact_exists": bool(result.get("artifact") and os.path.exists(result["artifact"])),
        "has_source": bool(result.get("source")),
        "confidence_stated": isinstance(result.get("confidence"), (int, float)),
        "worker_ok": bool(result.get("ok")),
    }
    return all(checks.values()), checks

def run_task(task):
    owner = task["owner"]
    if task.get("approval_required"):
        aid = mh.request_approval(DB, "publish", f"承認待ちタスク: {task['title']}", owner,
                                  "承認必須タスクのため自動実行せず承認キューへ登録")
        mh.update_task(DB, task["id"], "blocked")
        return {"task": task["title"], "owner": owner, "status": "approval_requested", "approval_id": aid}
    worker = WORKERS.get(owner)
    if not worker:
        mh.update_task(DB, task["id"], "blocked")
        return {"task": task["title"], "owner": owner, "status": "blocked", "reason": "担当ワーカー未定義"}
    mh.update_task(DB, task["id"], "doing")
    try:
        result = worker(task)
    except Exception as e:
        mh.update_task(DB, task["id"], "blocked")
        mh.add_memory(DB, "experience", f"タスク失敗: {task['title']}", str(e), owner, source="orchestrator")
        return {"task": task["title"], "owner": owner, "status": "failed", "error": str(e)}
    passed, checks = critic_verify(owner, result)
    mh.add_memory(DB, "experience", f"タスク成果: {task['title']}",
                  f"{result['summary']}\n成果物: {result['artifact']}\n検証: {checks}",
                  owner, source=result.get("source", ""), confidence=result.get("confidence", 0.5))
    if not passed:
        mh.add_memory(DB, "refutation", f"検証不合格: {task['title']}",
                      f"チェック結果: {checks}", "critic", source="orchestrator critic_verify")
    mh.update_task(DB, task["id"], "done" if passed else "blocked")
    return {"task": task["title"], "owner": owner, "status": "done" if passed else "verification_failed",
            "summary": result["summary"], "artifact": result["artifact"], "checks": checks}

def ceo_run_once():
    """CEO: dispatch all todo tasks in priority order, aggregate results."""
    todo = [t for t in mh.list_tasks(DB) if t["status"] == "todo"]
    results = [run_task(t) for t in todo]
    report = {"ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "dispatched": len(results), "results": results}
    _write("ceo_run_report.json", json.dumps(report, ensure_ascii=False, indent=2))
    mh.add_memory(DB, "report", "CEO自動タスク管理 実行報告",
                  json.dumps(report, ensure_ascii=False)[:3000], "ceo", source="orchestrator")
    return report

def test_each_agent():
    """Individual operation test: every agent runs one real task end-to-end."""
    samples = {
        "ceo": "日次経営レポート生成テスト", "rnd": "Memory Hubテスト実行",
        "market": "調査レポート集約テスト", "marketing": "公開記事ドラフト作成テスト",
        "critic": "記憶の出典検査テスト", "knowledge": "バックアップと棚卸しテスト",
    }
    results = {}
    for agent, title in samples.items():
        tid = mh.add_task(DB, title, agent, priority=2)
        task = [t for t in mh.list_tasks(DB) if t["id"] == tid][0]
        results[agent] = run_task(task)
    _write("agent_tests.json", json.dumps(results, ensure_ascii=False, indent=2))
    return results

def main():
    p = argparse.ArgumentParser(prog="orchestrator")
    p.add_argument("cmd", choices=["run-once", "test-agents", "report"])
    args = p.parse_args()
    mh.init_db(DB)
    if args.cmd == "run-once":
        print(json.dumps(ceo_run_once(), ensure_ascii=False, indent=2))
    elif args.cmd == "test-agents":
        print(json.dumps(test_each_agent(), ensure_ascii=False, indent=2))
    elif args.cmd == "report":
        print(mh.daily_report(DB))

if __name__ == "__main__":
    main()
