#!/usr/bin/env python3
"""Register Exp-003 results into Memory Hub, linked to Exp-001/Exp-002.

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
    "report": ("report", "集合知実験Exp-003結果"),
    "hypothesis": ("knowledge", "Exp-003から得た集合知の作業仮説"),
    "refutation": ("refutation", "Exp-003の反証・限界・未解決問題"),
    "experience": ("experience", "Exp-003実施過程と再現条件"),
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
                     source="experiments/exp003_results.json; experiments/exp003_report.md",
                     evidence=evidence, tags=["exp003", "collective-intelligence"],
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
    by = data["metrics"]["by_condition"]
    def score(name):
        return f"{by[name]['mean_score']:.3f}"
    report = f"""実験ID: Exp-003
実施: {data.get('started_at')} 〜 {data.get('finished_at')}（舩山が2026-12-22 10:32 JSTに承認、承認キューb15d4ff98c91に記録）
参加AI: 両者ともgemini-3.5-flash-lite（同一モデルの別コンテキスト。異種AI間集合知ではない）。8課題（転移2件）×7条件=56コール。
条件平均スコア: 単独平均={score('solo_mean')}, A回答のみ={score('A_answer_only')}, B証拠本文={score('B_evidence_body')}, C来歴付き={score('C_provenance')}, D来歴付き+誤証拠={score('D_provenance_false')}, 全証拠={score('full_evidence')}。
H1（来歴付きが証拠本文より高い）は棄却: BとCは同点。効いたのは証拠本文の共有そのもの。転移課題のみCがBを上回ったが2件のみ。
H2（来歴が誤証拠採用を下げる）は定性的に支持: 誤証拠の意味的採用0件、来歴に基づく棄却理由を確認。ただしD条件は出力切断3/8件でスコアが下がり交絡がある。
生プロンプト・生回答・失敗・リトライはexperiments/exp003_results.jsonに全保存。解釈はexp003_report.mdを参照。知性の根本原理は断定しない。"""
    hypothesis = """作業仮説（未確定、Exp-001〜003を通じた更新）:
- 集合知の成否を分けるのは意見や結論の共有ではなく、検証可能な証拠そのものの共有である可能性が高い（A回答のみ0.688 < B証拠本文0.938）。
- 来歴・配分理由は統合そのものへの上乗せは確認できなかったが、誤証拠の棄却と転移課題で効く可能性がある。
- 共有記憶・証拠共有の効果は課題関連性に依存し、共有そのものが知性向上を意味しない。"""
    refutation = """反証・限界:
- 両エージェントともgemini-3.5-flash-liteであり、異種知性間の一般化はできない。
- 8課題、消去型課題のみ。開放的仮説生成や価値判断への一般化はできない。
- 誤証拠の来歴には分かりやすい手がかり（別バッチ・旧版等）を含めた。来歴が正しく見える誤証拠では結果が変わり得る。
- D条件で出力切断が3/8件発生し、推論失敗と出力破損を分離できていない。
- rejected_evidence欄の意味づけが伝わらず、相手証拠棄却の自動指標は無効だった（意味監査で確認）。
- 確信度は高止まりし較正は測れていない。統合は1方向のみ。

未解決問題:
- 来歴が正しく見える誤証拠（来歴の偽装）で来歴表示が逆に誤情報伝播を強めるか。
- 出力安定性を統制した上でのD条件の再測定。
- 消去型でない課題、双方向統合、異種AI・人間参加での再現性。"""
    experience = f"""再現条件:
- 事前登録: experiments/exp003_preregistration.md（設計ハッシュ {data['design_hash']}、実行前commit 0986530）
- 実行: experiments/exp003_run.py、採点器テスト: experiments/test_exp003.py（実行前8件パス）
- 生結果: experiments/exp003_results.json（成功{data['metrics']['call_count_ok']}コール、保存された失敗{data['metrics']['call_count_failed_preserved']}件、HTTP429/503試行{data['metrics']['http_503_or_429_attempts']}回）
- 呼び出し間隔: 成功後20秒、429/503時は30秒待って再試行。
- API料金: 無料枠で実行し実請求0円を想定。請求画面は未確認。
- 個人情報・機密情報は送信していない。"""
    return {"report": report, "hypothesis": hypothesis,
            "refutation": refutation, "experience": experience}


def main():
    with open(os.path.join(HERE, "exp003_results.json"), encoding="utf-8") as f:
        data = json.load(f)
    bodies = build_bodies(data)
    evidence = json.dumps({"design_hash": data["design_hash"],
                           "metrics": data["metrics"],
                           "results_file": "experiments/exp003_results.json",
                           "report_file": "experiments/exp003_report.md"},
                          ensure_ascii=False)
    ids, created = {}, {}
    for key, conf in (("report", 0.8), ("hypothesis", 0.45),
                      ("refutation", 0.75), ("experience", 0.85)):
        ids[key], created[key] = ensure_memory(key, bodies[key], evidence, conf)
    links = []
    exp002_id = find_by_title("集合知実験Exp-002結果") or "3fca92932834"
    exp001_id = find_by_title("集合知実験Exp-001結果") or "f9e55f0a9b9a"
    links.append(ensure_link(ids["report"], exp002_id, "extends"))
    links.append(ensure_link(ids["report"], exp001_id, "extends"))
    links.append(ensure_link(ids["hypothesis"], ids["report"], "derived_from"))
    links.append(ensure_link(ids["refutation"], ids["report"], "challenges"))
    links.append(ensure_link(ids["experience"], ids["report"], "documents"))
    print(json.dumps({"memory_ids": ids, "created": created,
                      "exp002_memory_id": exp002_id,
                      "exp001_memory_id": exp001_id,
                      "links": links}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
