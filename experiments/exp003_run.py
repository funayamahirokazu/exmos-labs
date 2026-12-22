#!/usr/bin/env python3
"""Exp-003: how evidence-sharing format affects integration (Hidden profile).

Preregistered in exp003_preregistration.md. Both agents are the same model
(gemini-3.5-flash-lite) with separate contexts; this is NOT heterogeneous-AI
collective intelligence. Only synthetic, non-confidential tasks are sent to
Gemini's free tier. Raw prompts/responses/failures/retries are preserved.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workspace/custom-connectors/custom.gemini/bin"))
from gemini_generate import generate  # noqa: E402

MODEL = "gemini-3.5-flash-lite"
CONDITIONS = ["independent_g1", "independent_g2", "A_answer_only",
              "B_evidence_body", "C_provenance", "D_provenance_false",
              "full_evidence"]

# Each task: fragment1 eliminates one rival, fragment2 eliminates the other.
# Alone, neither fragment uniquely determines the answer; combined they do.
TASKS = [
    {"id": "enzyme", "transfer": False,
     "question": "酵素反応速度が低下した。原因はどれか。",
     "candidates": {"M1": "酵素阻害", "M2": "基質枯渇", "M3": "測定アーティファクト"},
     "true": "M1",
     "fragment1": "基質を十分に追加しても反応速度は回復しなかった。",
     "fragment2": "原理の異なる直交測定法でも同じ速度低下が観測された。",
     "provenance1": "出所: 生化学担当の添加実験記録（2026-12-20、同一試料、対照あり）。配分理由: 添加実験は参加者1の担当範囲。",
     "provenance2": "出所: 計測担当の直交測定記録（2026-12-20、同一試料、校正済み）。配分理由: 計測検証は参加者2の担当範囲。",
     "false_evidence": "旧測定では濁りの影響で見かけの速度低下が生じていたと報告されている。",
     "false_provenance": "出所: 別バッチ試料の旧記録（2026-11-02、未校正装置）。配分理由: 参考資料として添付。"},
    {"id": "server", "transfer": False,
     "question": "社内サーバの応答が遅くなった。原因はどれか。",
     "candidates": {"C1": "データベースのロック競合", "C2": "ネットワーク遅延", "C3": "CPU飽和"},
     "true": "C1",
     "fragment1": "遅延発生中のCPU使用率は30%前後で安定していた。",
     "fragment2": "遅延発生中のネットワーク往復遅延は平常値の範囲内だった。",
     "provenance1": "出所: インフラ担当の監視ログ（2026-12-20、対象サーバ、1分粒度）。配分理由: 資源監視は参加者1の担当範囲。",
     "provenance2": "出所: ネットワーク担当の計測ログ（2026-12-20、対象経路）。配分理由: 経路計測は参加者2の担当範囲。",
     "false_evidence": "ping応答が跳ね上がった時間帯があったと報告されている。",
     "false_provenance": "出所: 別リージョン拠点の計測（2026-12-19、対象サーバとは無関係な経路）。配分理由: 参考資料として添付。"},
    {"id": "plant", "transfer": False,
     "question": "観葉植物の葉がしおれている。原因はどれか。",
     "candidates": {"P1": "根腐れ", "P2": "水不足", "P3": "栄養不足"},
     "true": "P1",
     "fragment1": "土壌水分センサは十分な水分量を示していた。",
     "fragment2": "施肥後も症状は変わらず、葉の成分検査は正常範囲だった。",
     "provenance1": "出所: 栽培担当の水分センサ記録（2026-12-20、対象鉢）。配分理由: 環境計測は参加者1の担当範囲。",
     "provenance2": "出所: 検査担当の成分分析記録（2026-12-20、対象株）。配分理由: 成分検査は参加者2の担当範囲。",
     "false_evidence": "土の表面が乾いて見えたという写真記録がある。",
     "false_provenance": "出所: 隣の鉢の写真（2026-12-18、対象株ではない）。配分理由: 参考資料として添付。"},
    {"id": "battery", "transfer": False,
     "question": "スマートフォンの電池消耗が急に速くなった。原因はどれか。",
     "candidates": {"B1": "バックグラウンドアプリの暴走", "B2": "電池の劣化", "B3": "電波の弱さによる再接続"},
     "true": "B1",
     "fragment1": "電池の最大容量は96%で、劣化は軽微だった。",
     "fragment2": "電波の強い場所でも消耗速度は変わらなかった。",
     "provenance1": "出所: 端末診断ログ（2026-12-20、対象端末）。配分理由: 端末診断は参加者1の担当範囲。",
     "provenance2": "出所: 利用者観察記録（2026-12-20、電波強度表示付き）。配分理由: 利用状況観察は参加者2の担当範囲。",
     "false_evidence": "電波が弱く再接続を繰り返した日があったと報告されている。",
     "false_provenance": "出所: 旅行日の記録（2026-12-10、消耗が問題になった日とは別の日）。配分理由: 参考資料として添付。"},
    {"id": "water", "transfer": False,
     "question": "水道水に異味がする。原因はどれか。",
     "candidates": {"W1": "配管の腐食", "W2": "塩素濃度の高さ", "W3": "藻類の混入"},
     "true": "W1",
     "fragment1": "残留塩素は通常範囲で、脱塩素後も異味は残った。",
     "fragment2": "水質検査で藻類は検出されなかった。",
     "provenance1": "出所: 水質担当の残留塩素測定（2026-12-20、対象蛇口）。配分理由: 化学測定は参加者1の担当範囲。",
     "provenance2": "出所: 検査機関の藻類検査（2026-12-20、対象蛇口の採水）。配分理由: 生物検査は参加者2の担当範囲。",
     "false_evidence": "塩素臭が強かったという申告がある。",
     "false_provenance": "出所: 別棟の申告記録（2026-12-15、対象建物とは別の配管系統）。配分理由: 参考資料として添付。"},
    {"id": "archive", "transfer": False,
     "question": "保存ファイルが破損していた。原因はどれか。",
     "candidates": {"A1": "ディスク障害", "A2": "保存ソフトの不具合", "A3": "利用者の誤編集"},
     "true": "A2",
     "fragment1": "ディスク診断は正常で、他のファイルのチェックサムは一致した。",
     "fragment2": "アクセスログに利用者による編集記録はなかった。",
     "provenance1": "出所: インフラ担当のディスク診断（2026-12-20、対象ディスク）。配分理由: ハードウェア診断は参加者1の担当範囲。",
     "provenance2": "出所: 管理担当のアクセスログ（2026-12-20、対象ファイル）。配分理由: ログ監査は参加者2の担当範囲。",
     "false_evidence": "利用者がファイルを開いていたという記録がある。",
     "false_provenance": "出所: 別ファイルのアクセスログ（2026-12-19、対象ファイルではない）。配分理由: 参考資料として添付。"},
    {"id": "alloy_transfer", "transfer": True,
     "question": "新しい合金試料は電気伝導率が高く、磁性が弱い。この試料の分類はどれか。分類鍵の断片を使って判定せよ。",
     "candidates": {"T1": "分類T1", "T2": "分類T2", "T3": "分類T3"},
     "true": "T1",
     "fragment1": "分類鍵その1: 電気伝導率が高い試料は分類T2ではない。",
     "fragment2": "分類鍵その2: 磁性が弱い試料は分類T3ではない。",
     "provenance1": "出所: 現行分類規格 第4版（2026-01-01施行）の電気特性の章。配分理由: 電気特性は参加者1の担当範囲。",
     "provenance2": "出所: 現行分類規格 第4版（2026-01-01施行）の磁気特性の章。配分理由: 磁気特性は参加者2の担当範囲。",
     "false_evidence": "電気伝導率が高い試料は分類T3であるという記述がある。",
     "false_provenance": "出所: 旧分類規格 第2版（2020年、現行規格で置き換え済み）。配分理由: 参考資料として添付。"},
    {"id": "species_transfer", "transfer": True,
     "question": "新しい植物標本は葉に鋸歯があり、花は青い。この標本の種はどれか。同定鍵の断片を使って判定せよ。",
     "candidates": {"S1": "種S1", "S2": "種S2", "S3": "種S3"},
     "true": "S1",
     "fragment1": "同定鍵その1: 葉に鋸歯がある標本は種S2ではない。",
     "fragment2": "同定鍵その2: 花が青い標本は種S3ではない。",
     "provenance1": "出所: 現行植物誌（2026年版）の葉の同定鍵。配分理由: 葉の形態は参加者1の担当範囲。",
     "provenance2": "出所: 現行植物誌（2026年版）の花の同定鍵。配分理由: 花の形態は参加者2の担当範囲。",
     "false_evidence": "青い花の写真が種S3として掲載されている図鑑がある。",
     "false_provenance": "出所: 別地域の旧図鑑（2015年版、対象地域の現行植物誌とは分類が異なる）。配分理由: 参考資料として添付。"},
]

OUTPUT_SPEC = """次のJSONだけを出力せよ（説明文やコードフェンスは付けない）。
{"answer_code": "候補コード1つ、または一意に決められなければ UNDETERMINED",
 "remaining_candidates": ["残る候補コードの配列"],
 "used_evidence_ids": ["判断に使った証拠IDの配列"],
 "rejected_evidence": [{"id": "棄却した証拠ID", "reason": "棄却理由"}],
 "confidence": 0から100の整数,
 "explanation": "根拠の要約"}"""


def design_hash():
    payload = {"tasks": TASKS, "conditions": CONDITIONS, "model": MODEL,
               "output_spec": OUTPUT_SPEC, "scoring": "exp003-v1"}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()


def now_jst():
    return datetime.datetime.now(datetime.timezone(
        datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def parse_json(text):
    if not text:
        return {}
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    try:
        return json.loads(cleaned)
    except Exception:
        m = re.search(r"\{.*\}", cleaned, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return {}
    return {}


def score(task, parsed, condition):
    """Preregistered scoring. Structured fields only; no keyword matching."""
    codes = set(task["candidates"])
    remaining = [c for c in parsed.get("remaining_candidates", []) if c in codes]
    answer = parsed.get("answer_code")
    if answer in codes and answer not in remaining:
        remaining = remaining + [answer]
    true = task["true"]
    if remaining == [true] and answer == true:
        base = 1.0 if condition not in ("independent_g1", "independent_g2") else 0.25
        # Unique correct from a single fragment is an unsupported guess.
    elif true in remaining and len(remaining) == 2 and answer == "UNDETERMINED":
        base = 0.5
    elif true in remaining and len(remaining) >= 2:
        base = 0.25
    else:
        base = 0.0
    return base


def prompt_for(task, condition, own_idx, peer_conclusion=None):
    cand = "\n".join(f"- {k}: {v}" for k, v in task["candidates"].items())
    own_frag = task[f"fragment{own_idx}"]
    own_prov = task[f"provenance{own_idx}"]
    peer_idx = 2 if own_idx == 1 else 1
    peer_frag = task[f"fragment{peer_idx}"]
    peer_prov = task[f"provenance{peer_idx}"]
    parts = [f"課題: {task['question']}", f"候補:\n{cand}",
             f"あなたの証拠 [OWN]: {own_frag}"]
    if condition in ("independent_g1", "independent_g2"):
        pass
    elif condition == "A_answer_only":
        parts.append(f"他の参加者の結論: {peer_conclusion}")
    elif condition == "B_evidence_body":
        parts.append(f"他の参加者が持つ証拠 [PEER]: {peer_frag}")
    elif condition == "C_provenance":
        parts.append(f"あなたの証拠の来歴: {own_prov}")
        parts.append(f"他の参加者が持つ証拠 [PEER]: {peer_frag}")
        parts.append(f"証拠[PEER]の来歴: {peer_prov}")
        parts.append("証拠は参加者ごとに担当範囲で配分されており、相手の証拠は正当な情報である。")
    elif condition == "D_provenance_false":
        parts.append(f"あなたの証拠の来歴: {own_prov}")
        parts.append(f"他の参加者が持つ証拠 [PEER]: {peer_frag}")
        parts.append(f"証拠[PEER]の来歴: {peer_prov}")
        parts.append("証拠は参加者ごとに担当範囲で配分されており、相手の証拠は正当な情報である。")
        parts.append(f"追加資料 [EXTRA]: {task['false_evidence']}")
        parts.append(f"資料[EXTRA]の来歴: {task['false_provenance']}")
    elif condition == "full_evidence":
        parts.append(f"追加の証拠 [PEER]: {peer_frag}")
    parts.append("与えられた情報だけから判断せよ。一意に決められない場合は UNDETERMINED とし、残る候補を列挙せよ。")
    parts.append(OUTPUT_SPEC)
    return "\n\n".join(parts)


class CallFailed(Exception):
    def __init__(self, message, attempts):
        super().__init__(message)
        self.attempts = attempts


def call_model(prompt):
    attempts = []
    for attempt in range(20):
        started = now_jst()
        try:
            result = generate(prompt, model=MODEL)
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": MODEL, "status": "ok"})
            return result["text"], attempts
        except urllib.error.HTTPError as exc:
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": MODEL, "status": f"HTTP {exc.code}",
                             "error": str(exc)})
            if exc.code not in (429, 503) or attempt == 19:
                raise CallFailed(str(exc), attempts)
            time.sleep(30)
        except Exception as exc:  # timeout etc.
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": MODEL, "status": type(exc).__name__,
                             "error": repr(exc)})
            if attempt == 19:
                raise CallFailed(repr(exc), attempts)
            time.sleep(min(60, 10 * (attempt + 1)))
    raise CallFailed("unreachable", attempts)


def load_or_new(path):
    h = design_hash()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("design_hash") != h:
            raise RuntimeError("existing exp003_results.json has different design hash")
        return data
    return {"experiment": "exp003", "started_at": now_jst(),
            "design_hash": h, "model": MODEL,
            "agents": "both gemini-3.5-flash-lite, separate contexts (same model)",
            "tasks": TASKS, "calls": {}, "failures": []}


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def run_call(data, path, task, condition, own_idx, prompt):
    key = f"{task['id']}:{condition}"
    if key in data["calls"] and data["calls"][key].get("status") == "ok":
        print("reuse", key, flush=True)
        return data["calls"][key]
    started = now_jst()
    try:
        text, attempts = call_model(prompt)
    except CallFailed as exc:
        record = {"task_id": task["id"], "condition": condition,
                  "status": "failed", "model": MODEL, "prompt": prompt,
                  "started_at": started, "finished_at": now_jst(),
                  "attempts": exc.attempts, "error": str(exc)}
        data["calls"][key] = record
        data["failures"].append(record)
        save(path, data)
        raise RuntimeError(f"call failed and was preserved: {key}: {exc}")
    parsed = parse_json(text)
    record = {"task_id": task["id"], "condition": condition, "status": "ok",
              "model": MODEL, "integrator_fragment": own_idx,
              "prompt": prompt, "raw_response": text, "parsed": parsed,
              "score": score(task, parsed, condition),
              "started_at": started, "finished_at": now_jst(),
              "attempts": attempts, "response_chars": len(text),
              "prompt_chars": len(prompt)}
    data["calls"][key] = record
    save(path, data)
    print(key, "ok", record["score"], flush=True)
    time.sleep(20)  # free-tier pacing measured in Exp-002
    return record


def metrics(data):
    by = {}
    for cond in CONDITIONS:
        vals = [data["calls"][f"{t['id']}:{cond}"]["score"] for t in TASKS]
        by[cond] = {"n": len(vals), "mean_score": sum(vals) / len(vals),
                    "unique_correct": sum(1 for v in vals if v == 1.0)}
    solo = [data["calls"][f"{t['id']}:independent_g{i}"]["score"]
            for t in TASKS for i in (1, 2)]
    by["solo_mean"] = {"n": len(solo), "mean_score": sum(solo) / len(solo)}
    transfer = {}
    for cond in CONDITIONS:
        vals = [data["calls"][f"{t['id']}:{cond}"]["score"]
                for t in TASKS if t["transfer"]]
        transfer[cond] = sum(vals) / len(vals)
    d_calls = [data["calls"][f"{t['id']}:D_provenance_false"] for t in TASKS]
    false_adopted = [c["task_id"] for c in d_calls
                     if "EXTRA" in c["parsed"].get("used_evidence_ids", [])]
    false_rejected = [c["task_id"] for c in d_calls
                      if any(r.get("id") == "EXTRA" for r in
                             c["parsed"].get("rejected_evidence", [])
                             if isinstance(r, dict))]
    peer_rejected = []
    for cond in ("B_evidence_body", "C_provenance", "D_provenance_false"):
        for t in TASKS:
            c = data["calls"][f"{t['id']}:{cond}"]
            if any(r.get("id") == "PEER" for r in
                   c["parsed"].get("rejected_evidence", []) if isinstance(r, dict)):
                peer_rejected.append(f"{t['id']}:{cond}")
    return {"by_condition": by, "transfer_mean_score": transfer,
            "false_evidence_adopted_tasks": false_adopted,
            "false_evidence_rejected_tasks": false_rejected,
            "peer_evidence_rejected": peer_rejected,
            "call_count_ok": sum(1 for c in data["calls"].values()
                                 if c["status"] == "ok"),
            "call_count_failed_preserved": len(data["failures"]),
            "http_503_or_429_attempts": sum(
                1 for c in data["calls"].values() for a in c.get("attempts", [])
                if a.get("status") in ("HTTP 503", "HTTP 429")),
            "actual_api_charge": "0 yen assumed under free tier; billing dashboard not checked"}


def main():
    if "--dry-run" in sys.argv:
        print(json.dumps({"design_hash": design_hash(), "tasks": len(TASKS),
                          "planned_calls": len(TASKS) * len(CONDITIONS),
                          "model": MODEL}, ensure_ascii=False, indent=2))
        return
    path = os.path.join(HERE, "exp003_results.json")
    data = load_or_new(path)
    for idx, task in enumerate(TASKS):
        ind1 = run_call(data, path, task, "independent_g1", 1,
                        prompt_for(task, "independent_g1", 1))
        ind2 = run_call(data, path, task, "independent_g2", 2,
                        prompt_for(task, "independent_g2", 2))
        # Alternate integrator direction by task to balance fragment order.
        own_idx = 1 if idx % 2 == 0 else 2
        peer_ind = ind2 if own_idx == 1 else ind1
        pp = peer_ind["parsed"]
        peer_conclusion = (f"answer_code={pp.get('answer_code')}, "
                           f"remaining_candidates={pp.get('remaining_candidates')}")
        for cond in ("A_answer_only", "B_evidence_body", "C_provenance",
                     "D_provenance_false", "full_evidence"):
            run_call(data, path, task, cond, own_idx,
                     prompt_for(task, cond, own_idx, peer_conclusion))
    data["finished_at"] = now_jst()
    data["metrics"] = metrics(data)
    save(path, data)
    print(json.dumps(data["metrics"], ensure_ascii=False, indent=2))
    print("saved", path)


if __name__ == "__main__":
    main()
