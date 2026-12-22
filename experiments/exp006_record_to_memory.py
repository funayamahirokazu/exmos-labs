#!/usr/bin/env python3
"""Register Exp-006 results into Memory Hub, linked to Exp-005/004/003/002/001.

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
    "report": ("report", "集合知実験Exp-006結果"),
    "hypothesis": ("knowledge", "Exp-006から得た集合知の作業仮説"),
    "refutation": ("refutation", "Exp-006の反証・限界・未解決問題"),
    "experience": ("experience", "Exp-006実施過程と再現条件"),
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
                             source="experiments/exp006_results.json; experiments/exp006_report.md",
                             evidence=evidence,
                             tags=["exp006", "collective-intelligence"],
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
    m = data["metrics"]; main_m = m["main"]; false_m = m["false_evidence"]
    report = f"""実験ID: Exp-006
実施: {data.get('started_at')} 〜 {data.get('finished_at')}（舩山が2026-12-23 01:44 JSTに承認。無料範囲）
参加AI: 全てgemini-3.5-flash-lite（同一モデルの別コンテキスト。異種AI間集合知ではない）。課題12件×反復2の基礎回答24件へ全検証条件を適用する対応比較。成功{m['actual_calls_ok']}コール、失敗{m['failures_preserved']}件、形式修復13回、HTTP503試行5回。
条件平均スコア: A基礎={main_m['A_mean_score']:.3f}(15/24), B自己検証={main_m['B_mean_score_rep1']:.3f}(10/12), C外部検証器+修正={main_m['C_final_mean_score']:.3f}(19/21、抽出不能3件除外), D決定的修正={main_m['D_final_mean_score']:.3f}(19/24), D_ref上限={main_m['Dref_mean_score_upper_bound']:.3f}。
不整合は22件中4件(18.2%)。C検出再現率100%・誤警報6.7%、D再現率100%・誤警報0%、B変更率100%(分母2件)。
H1検出は事前基準で反証: C再現率-B変更率=0ポイントで支持基準+20に届かず反証基準に該当。ただし検出力は低い。
H2修正と改悪は支持: C・DともAを上回り修正(C7件・D4件)>改悪(各0件)。
H3誤証拠耐性は反証: E基礎{false_m['A_mean_score']:.3f}は同一8課題のA 0.625と同点で低下せず、C・D後は{false_m['C_final_mean_score']:.3f}。
生データはexperiments/exp006_results.json、解釈はexp006_report.md。知性の根本原理は断定しない。"""
    hypothesis = """作業仮説（未確定、Exp-001〜006を通じた更新）:
- 検証（外部検証器・決定的パーサ・自己検証）は「理由文は正しいが結論コードがずれた」型の誤りを修正し、改悪は観測されなかった。推論自体の誤り（整合したままの誤答）は直せない。
- 外部検証器が自己検証より検出に優れるかは未確認（H1反証、ただし不整合4件で検出力低）。
- 誤証拠の影響は今回観測されなかった。証拠本文共有の効果、来歴・自己チェックの上乗せ未確認という従来の知見は維持。"""
    refutation = """反証・限界:
- 全てgemini-3.5-flash-liteの同一モデル同士で、異種知性への一般化はできない。
- 不整合4件のみでH1の検出力が低く、Bの分母は2件。C抽出不能3件・ラベル不能2件は出力形式の不安定さと分離できていない。
- C平均は抽出不能3件を除く21件で計算され、A・Dと分母が異なる。
- 課題は合成数値・論理12件のみ。確信度は誤答時も95〜100で較正が悪い。

未解決問題:
- 不整合を増やす課題設計でのH1再検証（Bも全反復）。
- 検証器出力の形式統制と抽出不能時の扱いの事前登録。
- 異種AI・人間を検証器にした場合の比較（有料AI保留のため将来課題）。"""
    experience = f"""再現条件:
- 事前登録: experiments/exp006_preregistration.md（設計ハッシュ {data['design_hash']}）
- 実行: experiments/exp006_run.py --execute-approved、採点器テスト: experiments/test_exp006.py（実行前14件パス）
- 生結果: experiments/exp006_results.json（成功{m['actual_calls_ok']}コール、保存された失敗{m['failures_preserved']}件、形式修復13回、HTTP503試行5回）
- 呼び出し間隔: 成功後20秒、429/503時は30秒待って再試行。途中、実行環境再起動で中断し完了分を再利用して完走。
- API料金: 無料枠で実行し実請求0円を想定。請求画面は未確認。有料AI・支払いは使っていない。
- 個人情報・機密情報は送信していない。"""
    return {"report": report, "hypothesis": hypothesis,
            "refutation": refutation, "experience": experience}


def main():
    with open(os.path.join(HERE, "exp006_results.json"), encoding="utf-8") as f:
        data = json.load(f)
    bodies = build_bodies(data)
    evidence = json.dumps({"design_hash": data["design_hash"],
                           "metrics": data["metrics"],
                           "results_file": "experiments/exp006_results.json",
                           "report_file": "experiments/exp006_report.md"},
                          ensure_ascii=False)
    ids, created = {}, {}
    for key, conf in (("report", 0.8), ("hypothesis", 0.45),
                      ("refutation", 0.75), ("experience", 0.85)):
        ids[key], created[key] = ensure_memory(key, bodies[key], evidence, conf)
    links = []
    exp005_id = find_by_title("集合知実験Exp-005結果") or "0b559b68dc2e"
    exp004_id = find_by_title("集合知実験Exp-004結果") or "0a282a4ff204"
    exp003_id = find_by_title("集合知実験Exp-003結果") or "d4262ce2220c"
    exp002_id = find_by_title("集合知実験Exp-002結果") or "3fca92932834"
    exp001_id = find_by_title("集合知実験Exp-001結果") or "f9e55f0a9b9a"
    links.append(ensure_link(ids["report"], exp005_id, "extends"))
    links.append(ensure_link(ids["report"], exp004_id, "extends"))
    links.append(ensure_link(ids["report"], exp003_id, "extends"))
    links.append(ensure_link(ids["report"], exp002_id, "extends"))
    links.append(ensure_link(ids["report"], exp001_id, "extends"))
    links.append(ensure_link(ids["hypothesis"], ids["report"], "derived_from"))
    links.append(ensure_link(ids["refutation"], ids["report"], "challenges"))
    links.append(ensure_link(ids["experience"], ids["report"], "documents"))
    print(json.dumps({"memory_ids": ids, "created": created,
                      "exp005_memory_id": exp005_id,
                      "exp004_memory_id": exp004_id,
                      "exp003_memory_id": exp003_id,
                      "exp002_memory_id": exp002_id,
                      "exp001_memory_id": exp001_id,
                      "links": links}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
