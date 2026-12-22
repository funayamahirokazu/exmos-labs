#!/usr/bin/env python3
"""Register Exp-005 results into Memory Hub, linked to Exp-004/003/002/001.

Idempotent by title; never deletes or overwrites existing memories.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "memory_hub"))
from memory_hub import (DB_DEFAULT, add_memory, connect, link_memories,  # noqa: E402
                        search_memories)

TITLES = {
    "report": ("report", "集合知実験Exp-005結果"),
    "hypothesis": ("knowledge", "Exp-005から得た集合知の作業仮説"),
    "refutation": ("refutation", "Exp-005の反証・限界・未解決問題"),
    "experience": ("experience", "Exp-005実施過程と再現条件"),
}


def find_by_title(title):
    for m in search_memories(DB_DEFAULT, title, limit=50):
        if m["title"] == title:
            return m["id"]
    return None


def ensure_memory(key, body, evidence, confidence):
    type_, title = TITLES[key]
    existing = find_by_title(title)
    if existing:
        return existing, False
    for attempt in range(5):
        try:
            mid = add_memory(DB_DEFAULT, type_, title, body, author="rnd",
                             source="experiments/exp005_results.json; experiments/exp005_report.md",
                             evidence=evidence,
                             tags=["exp005", "collective-intelligence"],
                             confidence=confidence)
            return mid, True
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 * (attempt + 1))


def ensure_link(from_id, to_id, relation):
    con = connect(DB_DEFAULT)
    found = con.execute(
        "SELECT id FROM links WHERE from_id=? AND to_id=? AND relation=?",
        (from_id, to_id, relation)).fetchone()
    con.close()
    if found:
        return found[0], False
    return link_memories(DB_DEFAULT, from_id, to_id, relation, actor="knowledge"), True


def build_bodies(data):
    m = data["metrics"]; by = m["by_condition"]
    def score(name):
        return f"{by[name]['mean_score']:.3f}"
    report = f"""実験ID: Exp-005
実施: {data.get('started_at')} 〜 {data.get('finished_at')}（舩山が2026-12-22 12:29 JSTに承認。無料範囲）
参加AI: 両者ともgemini-3.5-flash-lite（同一モデルの別コンテキスト。異種AI間集合知ではない）。8課題（消去3・数値2・因果2・設計1）×4条件=32コール全て採点可能、形式修復{m['repair_calls']}回、失敗{m['call_count_failed_preserved']}件。
条件平均スコア: A証拠本文={score('A_evidence_body')}, B証拠本文+自己チェック={score('B_evidence_selfcheck')}, C来歴付き偽装誤証拠={score('C_provenance_false')}, D C+自己チェック={score('D_provenance_false_selfcheck')}。
H1自己整合性チェックは事前基準で棄却: 不整合率は照合なし{m['H1']['inconsistency_rate_no_check']:.4f}、照合あり{m['H1']['inconsistency_rate_check']:.4f}で下がらず、平均スコア低下はなかった。意味監査ではscreening Aで理由文はR2と結論しながら結論コードR1という不整合が構造判定をすり抜けた。
H2は事前基準で支持: 結論変化率{m['H2']['conclusion_change_rate']:.4f}対自己申告採用率{m['H2']['self_reported_adoption_rate']:.4f}、差{m['H2']['difference_points']:.1f}ポイント。ただし結論変化には確率的揺れと形式修復も含まれる。
生プロンプト・初回/修復出力・失敗・リトライはexperiments/exp005_results.jsonに全保存。解釈はexp005_report.mdを参照。知性の根本原理は断定しない。"""
    hypothesis = """作業仮説（未確定、Exp-001〜005を通じた更新）:
- 自己整合性チェックの指示だけでは結論コードと理由文の不整合は減らない。自己申告の照合結果自体が理由文と食い違うため、外部検証（理由文から結論を独立抽出して照合）が必要である可能性がある。
- 誤証拠の影響はused_evidence_idsの自己申告より、結論変化で測る方が小さい。自己申告は、退けた証拠まで「使った」と数えて影響を過大評価する。
- 証拠本文の共有が統合を改善する一方、来歴表示と自己チェック指示の上乗せ効果は確認できていない。"""
    refutation = """反証・限界:
- 両エージェントともgemini-3.5-flash-liteであり、異種知性間の一般化はできない。8課題のみで天井効果が強い（29/32が満点近辺）。
- 構造的不整合は2/32のみで検出力が低く、意味的不整合は構造判定をすり抜けた。
- C条件は来歴表示と誤証拠が同時に入り、結論変化を誤証拠だけに帰属できない。
- 形式修復は推論を直さず、修復後に出力が劣化した例がある。
- 確信度は全条件で高止まりし、誤答時も高い。

未解決問題:
- 外部検証器による不整合検出の効果。
- 不整合が起きやすい数値課題での検出力確保。
- 誤証拠の因果効果を反復の基準分布と比べて測る設計。
- 異種AI・人間参加での再現性（当面は無料範囲のため保留）。"""
    experience = f"""再現条件:
- 事前登録: experiments/exp005_preregistration.md（設計ハッシュ {data['design_hash']}、実行前commit ee02fb7）
- 実行: experiments/exp005_run.py、採点器テスト: experiments/test_exp005.py（実行前11件パス）
- 生結果: experiments/exp005_results.json（成功{m['call_count_ok']}コール、採点可能{m['scorable_calls']}、保存された失敗{m['call_count_failed_preserved']}件、形式修復{m['repair_calls']}回、HTTP429/503試行{m['http_503_or_429_attempts']}回）
- 呼び出し間隔: 成功後20秒、429/503時は30秒待って再試行。
- API料金: 無料枠で実行し実請求0円を想定。請求画面は未確認。有料AI・支払いは使っていない。
- 個人情報・機密情報は送信していない。"""
    return {"report": report, "hypothesis": hypothesis,
            "refutation": refutation, "experience": experience}


def main():
    with open(os.path.join(HERE, "exp005_results.json"), encoding="utf-8") as f:
        data = json.load(f)
    bodies = build_bodies(data)
    evidence = json.dumps({"design_hash": data["design_hash"],
                           "metrics": data["metrics"],
                           "results_file": "experiments/exp005_results.json",
                           "report_file": "experiments/exp005_report.md"},
                          ensure_ascii=False)
    ids, created = {}, {}
    for key, conf in (("report", 0.8), ("hypothesis", 0.45),
                      ("refutation", 0.75), ("experience", 0.85)):
        ids[key], created[key] = ensure_memory(key, bodies[key], evidence, conf)
    links = []
    exp004_id = find_by_title("集合知実験Exp-004結果") or "0a282a4ff204"
    exp003_id = find_by_title("集合知実験Exp-003結果") or "d4262ce2220c"
    exp002_id = find_by_title("集合知実験Exp-002結果") or "3fca92932834"
    exp001_id = find_by_title("集合知実験Exp-001結果") or "f9e55f0a9b9a"
    links.append(ensure_link(ids["report"], exp004_id, "extends"))
    links.append(ensure_link(ids["report"], exp003_id, "extends"))
    links.append(ensure_link(ids["report"], exp002_id, "extends"))
    links.append(ensure_link(ids["report"], exp001_id, "extends"))
    links.append(ensure_link(ids["hypothesis"], ids["report"], "derived_from"))
    links.append(ensure_link(ids["refutation"], ids["report"], "challenges"))
    links.append(ensure_link(ids["experience"], ids["report"], "documents"))
    print(json.dumps({"memory_ids": ids, "created": created,
                      "exp004_memory_id": exp004_id,
                      "exp003_memory_id": exp003_id,
                      "exp002_memory_id": exp002_id,
                      "exp001_memory_id": exp001_id,
                      "links": links}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
