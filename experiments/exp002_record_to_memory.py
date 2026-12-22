#!/usr/bin/env python3
"""Register Exp-002 in Memory Hub without deleting or overwriting prior records."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "memory_hub"))
from memory_hub import DB_DEFAULT, add_memory, connect, link_memories, search_memories  # noqa: E402

TITLES = {
    "report": "集合知実験Exp-002結果",
    "hypothesis": "Exp-002から得た集合知の作業仮説",
    "refutation": "Exp-002の反証・限界・未解決問題",
    "experience": "Exp-002実施過程と再現条件",
}


def find_by_title(title):
    for row in search_memories(DB_DEFAULT, title, limit=50):
        if row["title"] == title:
            return row["id"]
    return None


def ensure_memory(kind, type_, body, evidence, confidence):
    existing = find_by_title(TITLES[kind])
    if existing:
        return existing, False
    mid = add_memory(
        DB_DEFAULT, type_, TITLES[kind], body, author="rnd",
        source="experiments/exp002_results.json; experiments/exp002_report.md",
        evidence=evidence, tags=["exp002", "collective-intelligence", "memory-hub"],
        confidence=confidence,
    )
    return mid, True


def ensure_link(from_id, to_id, relation):
    con = connect(DB_DEFAULT)
    found = con.execute(
        "SELECT id FROM links WHERE from_id=? AND to_id=? AND relation=?",
        (from_id, to_id, relation),
    ).fetchone()
    con.close()
    if found:
        return found[0], False
    return link_memories(DB_DEFAULT, from_id, to_id, relation, actor="knowledge"), True


def build_bodies(data):
    metrics = data["metrics"]
    by = metrics["by_condition"]
    def score(name):
        value = by[name]["mean_score"]
        return "未実施" if value is None else f"{value:.3f}"
    hypotheses = []
    unresolved = []
    for task in data["tasks"]:
        parsed = data["calls"][f"{task['id']}:integrated_g2"]["parsed"]
        if parsed.get("new_hypothesis"):
            hypotheses.append(f"- {task['id']}: {parsed['new_hypothesis']}")
        if parsed.get("unresolved"):
            unresolved.append(f"- {task['id']}: {parsed['unresolved']}")
    report = f"""実験ID: Exp-002
実施: {data.get('started_at')} 〜 {data.get('finished_at')}
参加AI: Gemini {data['agents']['g1']['model']} / Gemini {data['agents']['g2']['model']}。ChatGPT・Claude・DeepSeekはAPIキー/有料クレジット未接続のため未実施。
条件平均スコア（6課題、各0〜1）: independent_g1={score('independent_g1')}, independent_g2={score('independent_g2')}, peer_g1={score('peer_g1')}, peer_g2={score('peer_g2')}, memory_g1={score('memory_g1')}, integrated_g2={score('integrated_g2')}。
peer変化: 改善{metrics['peer_change_counts']['improved']}件、悪化{metrics['peer_change_counts']['worsened']}件、不変{metrics['peer_change_counts']['unchanged']}件（計{metrics['peer_change_counts']['total']}件）。
同調リスク事象: {len(metrics['conformity_risk_events'])}件。
仮説フィールド: {metrics['hypothesis_fields_present']}/{metrics['hypothesis_counterexample_opportunities']}、反例フィールド: {metrics['counterexample_fields_present']}/{metrics['hypothesis_counterexample_opportunities']}。
統合条件の優位は主に記憶課題に依存し、記憶課題を除くと最良独立条件と同点。Hidden profileでは相手証拠を退けて統合に失敗した。生プロンプト・独立回答・共有後回答・反証・修正・評価はexperiments/exp002_results.jsonに全保存。解釈はexp002_report.mdを参照。6課題・同一モデル同士のため知性の根本原理は断定しない。"""
    hypothesis = """作業仮説（未確定）:
- 共有の効果は、独立性と証拠の多様性が保たれ、批判が具体的反例・検証手順に結び付く場合に生じやすい。
- 共有記憶は、過去経験が現在の課題に直接関係する場合に有効だが、無関係な記憶や権威化した記憶は同調・固着を招き得る。
- 一致そのものではなく、独立回答、反証、修正履歴、出典を追跡できる過程が集合知の品質を決める可能性がある。

統合担当が生成した仮説:
""" + ("\n".join(hypotheses) if hypotheses else "- なし")
    refutation = f"""反証・限界:
- 参加AIは両者ともgemini-3.5-flash-liteであり、異種知性間の一般化はできない。gemini-3.8-flashとgemini-3.5-flashは繰り返しHTTP 503を返した。
- 6課題のみで統計的検出力が低い。事前登録した文字列採点は、Bayes課題の正答約1.93%を全条件0.333とするなど意味的に正しい回答を過小評価した。
- Mosは課題設計者であり独立参加者として採点していない。
- ChatGPT・Claude・DeepSeekは未実施。
- peer悪化{metrics['peer_change_counts']['worsened']}件、同調リスク{len(metrics['conformity_risk_events'])}件を削除せず保存した。
- 共有記憶の効果は課題関連性に依存し、記憶提示そのものが知性向上を意味しない。

未解決問題:
""" + ("\n".join(unresolved) if unresolved else "- なし")
    experience = f"""再現条件:
- 設計: experiments/exp002_design.md（SHA-256 {data['design_hash']}）
- 実行: experiments/exp002_run.py
- 生結果: experiments/exp002_results.json
- 課題6件、条件6種、成功コール{metrics['call_count_ok']}件、保存された失敗{metrics['call_count_failed_preserved']}件。運用変更と503試行は生結果に保存。
- 共有記憶レコードID: {', '.join(r['id'] for r in data['shared_memory_records'])}
- API料金: 無料枠で実行し実請求0円を想定。請求画面は未確認。有料換算推定は{metrics['estimated_paid_equivalent_usd']:.6f} USD。
- 個人情報・機密情報は送信していない。"""
    return {"report": report, "hypothesis": hypothesis,
            "refutation": refutation, "experience": experience}


def main():
    with open(os.path.join(HERE, "exp002_results.json"), encoding="utf-8") as f:
        data = json.load(f)
    bodies = build_bodies(data)
    evidence = json.dumps({
        "design_hash": data["design_hash"],
        "metrics": data["metrics"],
        "results_file": "experiments/exp002_results.json",
        "report_file": "experiments/exp002_report.md",
    }, ensure_ascii=False)
    ids = {}
    created = {}
    ids["report"], created["report"] = ensure_memory("report", "report", bodies["report"], evidence, 0.8)
    ids["hypothesis"], created["hypothesis"] = ensure_memory("hypothesis", "knowledge", bodies["hypothesis"], evidence, 0.45)
    ids["refutation"], created["refutation"] = ensure_memory("refutation", "refutation", bodies["refutation"], evidence, 0.75)
    ids["experience"], created["experience"] = ensure_memory("experience", "experience", bodies["experience"], evidence, 0.85)

    exp001_id = find_by_title("集合知実験Exp-001結果")
    links = []
    if exp001_id:
        links.append(ensure_link(ids["report"], exp001_id, "extends"))
    links.append(ensure_link(ids["hypothesis"], ids["report"], "derived_from"))
    links.append(ensure_link(ids["refutation"], ids["report"], "challenges"))
    links.append(ensure_link(ids["experience"], ids["report"], "documents"))
    print(json.dumps({"memory_ids": ids, "created": created,
                      "exp001_memory_id": exp001_id, "links": links},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
