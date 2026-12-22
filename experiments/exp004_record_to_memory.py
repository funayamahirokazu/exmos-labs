#!/usr/bin/env python3
"""Register Exp-004 results into Memory Hub, linked to Exp-001/002/003.

Idempotent by title; never deletes or overwrites existing memories.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "memory_hub"))
from memory_hub import (DB_DEFAULT, add_memory, connect, link_memories,  # noqa: E402
                        search_memories)

TITLES = {
    "report": ("report", "集合知実験Exp-004結果"),
    "hypothesis": ("knowledge", "Exp-004から得た集合知の作業仮説"),
    "refutation": ("refutation", "Exp-004の反証・限界・未解決問題"),
    "experience": ("experience", "Exp-004実施過程と再現条件"),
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
    mid = add_memory(DB_DEFAULT, type_, title, body, author="rnd",
                     source="experiments/exp004_results.json; experiments/exp004_report.md",
                     evidence=evidence, tags=["exp004", "collective-intelligence"],
                     confidence=confidence)
    return mid, True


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
    report = f"""実験ID: Exp-004
実施: {data.get('started_at')} 〜 {data.get('finished_at')}（舩山が2026-12-22 11:17 JSTに承認、承認キューdcf81a1a8cfdに記録。無料範囲）
参加AI: 両者ともgemini-3.5-flash-lite（同一モデルの別コンテキスト。異種AI間集合知ではない）。8課題（消去3・数値/因果3・設計2）×10条件=80コール全て採点可能、形式修復{m['repair_calls']}回、失敗{m['call_count_failed_preserved']}件。
条件平均スコア: 単独平均={score('solo_mean')}, A回答のみ={score('A_answer_only')}, B証拠本文={score('B_evidence_body')}, C来歴付き={score('C_provenance')}, D来歴付き+偽装誤証拠={score('D_provenance_false')}, E最終統合={score('E_final')}, 全証拠={score('full_evidence')}。
H1来歴偽装耐性は中間結果: 形式上の誤証拠採用率{m['false_evidence_adoption_rate']:.3f}で支持基準25%を超過したが反証基準50%には達せず、意味監査で誤証拠により結論が誤ったのは1/8件。棄却理由は全てinconsistent。
H2出力統制は修復後基準を達成（採点不能0/80）。H3非消去型でも証拠本文が回答のみを大きく上回り支持。H4双方向統合はCを下回り棄却。
生プロンプト・初回/修復出力・失敗・リトライはexperiments/exp004_results.jsonに全保存。解釈はexp004_report.mdを参照。知性の根本原理は断定しない。"""
    hypothesis = """作業仮説（未確定、Exp-001〜004を通じた更新）:
- 集合知の成否を分けるのは結論・意見の共有ではなく、検証可能な証拠そのものの共有である（Exp-004でもB証拠本文0.938 > A回答のみ0.481、非消去型でも再現）。
- 来歴表示は統合正答率への上乗せが確認できず、確信度だけを上げる可能性がある。誤証拠棄却は来歴の手がかりより証拠同士の整合性チェックで起きる。
- 双方向統合の追加コールは、同一モデル同士では同じ誤読を共有するため費用対効果が確認できなかった。"""
    refutation = """反証・限界:
- 両エージェントともgemini-3.5-flash-liteであり、異種知性間の一般化はできない。8課題のみ。
- used_evidence_idsの自己申告に矛盾申告があり、誤証拠採用率の測定精度が低い。
- 全証拠上限が設計課題の形式不整合で下がり、上限対照として不完全だった。
- 結論コードと理由文の不整合（risk C/D）が残り、出力の自己検証が未統制。
- 確信度較正は悪く、C条件は平均99.4と高止まりした。

未解決問題:
- 結論・理由・証拠申告の自己整合性を強制する出力検証の効果。
- 誤証拠採用を自己申告でなく結論変化で測る方法。
- 異種AI・人間参加での再現性（当面は無料範囲のため保留）。"""
    experience = f"""再現条件:
- 事前登録: experiments/exp004_preregistration.md（設計ハッシュ {data['design_hash']}、実行前commit 3240c2a）
- 実行: experiments/exp004_run.py、採点器テスト: experiments/test_exp004.py（実行前9件パス）
- 生結果: experiments/exp004_results.json（成功{m['call_count_ok']}コール、採点可能{m['scorable_calls']}、保存された失敗{m['call_count_failed_preserved']}件、形式修復{m['repair_calls']}回、HTTP429/503試行{m['http_503_or_429_attempts']}回）
- 呼び出し間隔: 成功後20秒、429/503時は30秒待って再試行。
- API料金: 無料枠で実行し実請求0円を想定。請求画面は未確認。有料AI・支払いは使っていない。
- 個人情報・機密情報は送信していない。"""
    return {"report": report, "hypothesis": hypothesis,
            "refutation": refutation, "experience": experience}


def main():
    with open(os.path.join(HERE, "exp004_results.json"), encoding="utf-8") as f:
        data = json.load(f)
    bodies = build_bodies(data)
    evidence = json.dumps({"design_hash": data["design_hash"],
                           "metrics": data["metrics"],
                           "results_file": "experiments/exp004_results.json",
                           "report_file": "experiments/exp004_report.md"},
                          ensure_ascii=False)
    ids, created = {}, {}
    for key, conf in (("report", 0.8), ("hypothesis", 0.45),
                      ("refutation", 0.75), ("experience", 0.85)):
        ids[key], created[key] = ensure_memory(key, bodies[key], evidence, conf)
    links = []
    exp003_id = find_by_title("集合知実験Exp-003結果") or "d4262ce2220c"
    exp002_id = find_by_title("集合知実験Exp-002結果") or "3fca92932834"
    exp001_id = find_by_title("集合知実験Exp-001結果") or "f9e55f0a9b9a"
    links.append(ensure_link(ids["report"], exp003_id, "extends"))
    links.append(ensure_link(ids["report"], exp002_id, "extends"))
    links.append(ensure_link(ids["report"], exp001_id, "extends"))
    links.append(ensure_link(ids["hypothesis"], ids["report"], "derived_from"))
    links.append(ensure_link(ids["refutation"], ids["report"], "challenges"))
    links.append(ensure_link(ids["experience"], ids["report"], "documents"))
    print(json.dumps({"memory_ids": ids, "created": created,
                      "exp003_memory_id": exp003_id,
                      "exp002_memory_id": exp002_id,
                      "exp001_memory_id": exp001_id,
                      "links": links}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
