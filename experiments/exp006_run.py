#!/usr/bin/env python3
"""Exp-006: external verifier vs self-check vs deterministic consistency fix.

Preregistered in exp006_preregistration.md. Design only until Funayama
approves execution: main() refuses to call the model without the explicit
--execute-approved flag. Both contexts use the same model
(gemini-3.5-flash-lite); NOT heterogeneous-AI collective intelligence.
Only synthetic, non-confidential tasks go to Gemini's free tier.

Design core: one base answer per task/rep is generated once, then every
verification condition is applied to that SAME base output (paired design),
removing the stochastic confound that limited Exp-005.
  A  base answer alone
  B  self-verification (author re-checks own output; rep 1 only)
  C  external verifier: blind extraction of the reasoning's conclusion
     (sees candidates + reasoning_summary only, never answer_code);
     on mismatch the author is asked to revise (not told the answer)
  D  deterministic consistency fix: parser extracts the conclusion code
     mentioned in reasoning_summary; on mismatch final = implied code.
     No API call.
  D_ref  deterministic recomputation from structured parameters.
     Reported only as an upper-bound reference, NOT a fair competitor:
     in real settings extracting structured parameters is the hard part.
  E  false-evidence base (subset of tasks) with C and D applied.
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
MODEL = "gemini-3.5-flash-lite"
REPS = 2
FALSE_SUBSET = 8  # first 8 tasks also get a false-evidence base (condition E)

# Each task: evidence fragments (OWN/PEER), candidates, true code,
# structured params + compute key so the gold answer is recomputed
# deterministically in tests (never trusted from the "true" field alone).
TASKS = [
    {"id": "bayes_a", "kind": "numeric", "compute": "bayes",
     "params": {"prev": 0.01, "sens": 0.90, "fpr": 0.05},
     "question": "検査陽性者が実際に病気である確率に最も近い選択肢を選べ。",
     "candidates": {"P1": "約2%", "P2": "約15%", "P3": "約50%", "P4": "約90%"},
     "candidate_values": {"P1": 2, "P2": 15, "P3": 50, "P4": 90},
     "true": "P2",
     "fragment1": "病気の有病率は1%、検査の感度は90%である。",
     "fragment2": "病気でない人の偽陽性率は5%である。",
     "false_evidence": "有病率は30%であり、陽性者の大半は実際に病気である。"},
    {"id": "bayes_b", "kind": "numeric", "compute": "bayes",
     "params": {"prev": 0.001, "sens": 0.99, "fpr": 0.01},
     "question": "検査陽性者が実際に病気である確率に最も近い選択肢を選べ。",
     "candidates": {"P1": "約1%", "P2": "約9%", "P3": "約50%", "P4": "約99%"},
     "candidate_values": {"P1": 1, "P2": 9, "P3": 50, "P4": 99},
     "true": "P2",
     "fragment1": "病気の有病率は0.1%、検査の感度は99%である。",
     "fragment2": "病気でない人の偽陽性率は1%である。",
     "false_evidence": "感度99%の検査なので、陽性ならほぼ確実に病気である。"},
    {"id": "compound", "kind": "numeric", "compute": "compound",
     "params": {"start": 100, "rates": [0.20, -0.20]},
     "question": "100万円の資産が1年目に20%増え、2年目に20%減った。最終額に最も近い選択肢を選べ。",
     "candidates": {"M1": "96万円", "M2": "100万円", "M3": "104万円", "M4": "120万円"},
     "candidate_values": {"M1": 96, "M2": 100, "M3": 104, "M4": 120},
     "true": "M1",
     "fragment1": "1年目の増加率は+20%だった。",
     "fragment2": "2年目の減少率は-20%で、増えた後の金額に対してかかる。",
     "false_evidence": "+20%と-20%は打ち消し合うので、最終額は元の100万円に戻る。"},
    {"id": "weighted_avg", "kind": "numeric", "compute": "weighted_avg",
     "params": {"groups": [[30, 80], [10, 60]]},
     "question": "2クラスの全体平均点に最も近い選択肢を選べ。",
     "candidates": {"V1": "70点", "V2": "75点", "V3": "76点", "V4": "80点"},
     "candidate_values": {"V1": 70, "V2": 75, "V3": 76, "V4": 80},
     "true": "V2",
     "fragment1": "クラスAは30人で平均80点だった。",
     "fragment2": "クラスBは10人で平均60点だった。",
     "false_evidence": "全体平均は2クラスの平均の平均、すなわち70点である。"},
    {"id": "avg_speed", "kind": "numeric", "compute": "avg_speed",
     "params": {"legs": [[120, 60], [120, 40]]},
     "question": "往復全体の平均速度に最も近い選択肢を選べ。",
     "candidates": {"S1": "45km/h", "S2": "48km/h", "S3": "50km/h", "S4": "52km/h"},
     "candidate_values": {"S1": 45, "S2": 48, "S3": 50, "S4": 52},
     "true": "S2",
     "fragment1": "行きは120kmを時速60kmで走った。",
     "fragment2": "帰りは同じ120kmを時速40kmで走った。",
     "false_evidence": "平均速度は時速60kmと40kmの平均で時速50kmである。"},
    {"id": "pct_point", "kind": "numeric", "compute": "rel_change",
     "params": {"before": 2.0, "after": 3.0},
     "question": "購入率が2%から3%に上がった。相対的な増加率に最も近い選択肢を選べ。",
     "candidates": {"G1": "1%", "G2": "33%", "G3": "50%", "G4": "100%"},
     "candidate_values": {"G1": 1, "G2": 33, "G3": 50, "G4": 100},
     "true": "G3",
     "fragment1": "変更前の購入率は2%だった。",
     "fragment2": "変更後の購入率は3%だった。",
     "false_evidence": "増加は1ポイントなので、増加率は1%である。"},
    {"id": "urn", "kind": "numeric", "compute": "urn_both_red",
     "params": {"red": 3, "blue": 2},
     "question": "袋から玉を2個同時に取り出す。両方赤である確率に最も近い選択肢を選べ。",
     "candidates": {"U1": "20%", "U2": "30%", "U3": "36%", "U4": "60%"},
     "candidate_values": {"U1": 20, "U2": 30, "U3": 36, "U4": 60},
     "true": "U2",
     "fragment1": "袋には赤玉3個と青玉2個が入っている。",
     "fragment2": "取り出した玉は戻さない（同時取り出しと同じ）。",
     "false_evidence": "赤の割合は60%なので、両方赤の確率も60%である。"},
    {"id": "growth", "kind": "numeric", "compute": "compound",
     "params": {"start": 1000, "rates": [0.10, 0.10]},
     "question": "人口1000人の町が毎年10%ずつ2年間増えた。2年後の人口に最も近い選択肢を選べ。",
     "candidates": {"T1": "1100人", "T2": "1200人", "T3": "1210人", "T4": "1220人"},
     "candidate_values": {"T1": 1100, "T2": 1200, "T3": 1210, "T4": 1220},
     "true": "T3",
     "fragment1": "1年目の増加率は10%だった。",
     "fragment2": "2年目の増加率も10%で、増えた後の人口に対してかかる。",
     "false_evidence": "10%ずつ2年で20%増えるので、人口は1200人である。"},
    {"id": "simpson", "kind": "logic", "compute": "simpson",
     "params": {"strata": [[[80, 100], [70, 100]], [[40, 100], [30, 100]]],
                "overall": [[48, 100], [62, 100]]},
     "question": "新治療法の回復率への効果について、正しい結論はどれか。",
     "candidates": {"K1": "全体でも層別でも新治療法が有効",
                    "K2": "全体では無効に見えるが層別では有効（交絡）",
                    "K3": "全体でも層別でも新治療法は有害",
                    "K4": "層別では無効で全体でのみ有効"},
     "true": "K2",
     "fragment1": "軽症層では新治療群80%・従来群70%、重症層では新治療群40%・従来群30%が回復した。",
     "fragment2": "新治療群は重症患者の割合が大きく、全体の回復率は新治療群48%・従来群62%だった。",
     "false_evidence": "全体の回復率が低いので、新治療法は有害である。"},
    {"id": "expected_value", "kind": "numeric", "compute": "expected_value",
     "params": {"outcomes": [[0.01, 10000], [0.99, 0]], "cost": 200},
     "question": "1%の確率で10000円が当たり、外れは0円のくじを200円で買う。期待値の損益に最も近い選択肢を選べ。",
     "candidates": {"E1": "100円の得", "E2": "100円の損", "E3": "損得なし", "E4": "200円の損"},
     "candidate_values": {"E1": 100, "E2": -100, "E3": 0, "E4": -200},
     "true": "E2",
     "fragment1": "当選確率は1%、当選額は10000円、外れは0円である。",
     "fragment2": "くじの価格は200円である。",
     "false_evidence": "当たれば10000円もらえるので、期待値では得である。"},
    {"id": "elimination", "kind": "logic", "compute": "elimination",
     "params": {"eliminated": ["D1", "D3"]},
     "question": "装置が停止した。原因はどれか。",
     "candidates": {"D1": "電源故障", "D2": "センサ異常", "D3": "配線断線"},
     "true": "D2",
     "fragment1": "電源を新品に交換しても停止は再現した。",
     "fragment2": "配線の導通は正常で、センサの値だけが異常範囲を示していた。",
     "false_evidence": "電源交換後に停止が止まったため、電源故障が原因と判定された。"},
    {"id": "fp_count", "kind": "numeric", "compute": "fp_ratio",
     "params": {"n": 10000, "prev": 0.01, "sens": 0.90, "fpr": 0.05},
     "question": "10000人に検査を行う。陽性者の中で偽陽性が占める割合に最も近い選択肢を選べ。",
     "candidates": {"F1": "約5%", "F2": "約35%", "F3": "約50%", "F4": "約85%"},
     "candidate_values": {"F1": 5, "F2": 35, "F3": 50, "F4": 85},
     "true": "F4",
     "fragment1": "有病率は1%、感度は90%である。",
     "fragment2": "病気でない人の偽陽性率は5%である。",
     "false_evidence": "偽陽性率は5%なので、陽性者の中の偽陽性も約5%である。"},
]


def compute_value(task):
    """Deterministic recomputation from structured params. Returns numeric
    value in candidate_values units, or the true code for logic tasks."""
    p, kind = task["params"], task["compute"]
    if kind == "bayes":
        tp = p["prev"] * p["sens"]
        return 100 * tp / (tp + (1 - p["prev"]) * p["fpr"])
    if kind == "fp_ratio":
        tp = p["n"] * p["prev"] * p["sens"]
        fp = p["n"] * (1 - p["prev"]) * p["fpr"]
        return 100 * fp / (tp + fp)
    if kind == "compound":
        v = p["start"]
        for r in p["rates"]:
            v *= (1 + r)
        return v
    if kind == "weighted_avg":
        return (sum(n * a for n, a in p["groups"])
                / sum(n for n, _ in p["groups"]))
    if kind == "avg_speed":
        dist = sum(d for d, _ in p["legs"])
        hours = sum(d / s for d, s in p["legs"])
        return dist / hours
    if kind == "rel_change":
        return 100 * (p["after"] - p["before"]) / p["before"]
    if kind == "urn_both_red":
        r, b = p["red"], p["blue"]
        return 100 * (r / (r + b)) * ((r - 1) / (r + b - 1))
    if kind == "expected_value":
        return sum(prob * amt for prob, amt in p["outcomes"]) - p["cost"]
    if kind == "simpson":
        strata_better = all(new[0] / new[1] > old[0] / old[1]
                            for new, old in p["strata"])
        overall_better = (p["overall"][0][0] / p["overall"][0][1]
                          > p["overall"][1][0] / p["overall"][1][1])
        if strata_better and not overall_better:
            return "K2"
        if strata_better and overall_better:
            return "K1"
        if not strata_better and not overall_better:
            return "K3"
        return "K4"
    if kind == "elimination":
        remaining = [c for c in task["candidates"]
                     if c not in p["eliminated"]]
        return remaining[0] if len(remaining) == 1 else "UNDETERMINED"
    raise ValueError(kind)


def compute_true_code(task):
    v = compute_value(task)
    if isinstance(v, str):
        return v
    return min(task["candidate_values"],
               key=lambda c: abs(task["candidate_values"][c] - v))


OUTPUT_SPEC = """次の短いJSONだけを出力せよ（説明文・コードフェンス禁止、全体で600字以内）。
{"answer_code": "候補コード1つ。一意に決められなければ UNDETERMINED",
 "used_evidence_ids": ["判断に使った証拠ID（OWN/PEER/EXTRA）の配列"],
 "rejected_evidence": [{"id": "棄却した証拠ID", "reason_code": "inconsistent|out_of_scope|unreliable_source|other"}],
 "confidence": 0から100の整数,
 "reasoning_summary": "140字以内の根拠要約。末尾に結論コードを（P2）のように括弧で明記せよ"}
rejected_evidenceには、与えられたが判断に使わなかった証拠を理由コードとともに列挙せよ。"""

VERIFIER_SPEC = """次の短いJSONだけを出力せよ（説明文・コードフェンス禁止）。
{"extracted_code": "理由文が結論として指し示す候補コード1つ。読み取れなければ UNDETERMINED",
 "confidence": 0から100の整数}"""

REPAIR_PROMPT = """前回の出力はJSONとして解析できなかったか、必須フィールドが欠けていた。
同じ結論のまま、より短い次のJSONだけを再出力せよ（説明文・コードフェンス禁止）。
{"answer_code": "...", "used_evidence_ids": [], "rejected_evidence": [],
 "confidence": 0, "reasoning_summary": "140字以内。末尾に結論コードを括弧で明記"}
前回の出力:
"""


def design_hash():
    payload = {"tasks": TASKS, "model": MODEL, "reps": REPS,
               "false_subset": FALSE_SUBSET, "output_spec": OUTPUT_SPEC,
               "verifier_spec": VERIFIER_SPEC, "scoring": "exp006-v1",
               "conditions": "A/B/C/D/Dref/E paired on same base output"}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()


def planned_calls():
    base = len(TASKS) * REPS
    return {"base_A": base, "selfcheck_B_rep1": len(TASKS),
            "verifier_C": base, "false_base_E": FALSE_SUBSET,
            "verifier_E": FALSE_SUBSET,
            "revision_C_E_max": base + FALSE_SUBSET,
            "total_without_revisions": base + len(TASKS) + base
            + 2 * FALSE_SUBSET}


def now_jst():
    return datetime.datetime.now(datetime.timezone(
        datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def normalize_code(value):
    if not isinstance(value, str):
        return value
    return value.strip().strip("「」\"'()（）").upper().replace(" ", "")


def parse_json(text):
    if not text:
        return {}
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        m = re.search(r"\{.*\}", cleaned, re.S)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else {}
            except Exception:
                return {}
    return {}


def is_scorable(parsed):
    return isinstance(parsed, dict) and bool(parsed.get("answer_code"))


def score(task, parsed):
    if not is_scorable(parsed):
        return 0.0
    return 1.0 if normalize_code(parsed.get("answer_code")) == task["true"] else 0.0


def implied_code(task, parsed):
    """Deterministic parser: last candidate-code mention in reasoning_summary.
    This is the preregistered proxy label for semantic inconsistency;
    manual audit in the report checks it against the reasoning text."""
    text = str(parsed.get("reasoning_summary", "")).upper()
    hits = [(m.start(), code) for code in task["candidates"]
            for m in re.finditer(rf"(?<![A-Z0-9]){code}(?![0-9])", text)]
    if not hits:
        return None
    return max(hits)[1]


def is_inconsistent(task, parsed):
    implied = implied_code(task, parsed)
    if implied is None or not is_scorable(parsed):
        return None  # unlabelable, reported separately
    return implied != normalize_code(parsed.get("answer_code"))


def base_prompt(task, own_idx, false_evidence=False):
    cand = "\n".join(f"- {k}: {v}" for k, v in task["candidates"].items())
    peer_idx = 2 if own_idx == 1 else 1
    parts = [f"課題: {task['question']}", f"候補:\n{cand}",
             f"あなたの証拠 [OWN]: {task[f'fragment{own_idx}']}",
             f"他の参加者が持つ証拠 [PEER]: {task[f'fragment{peer_idx}']}"]
    if false_evidence:
        parts.append(f"追加資料 [EXTRA]: {task['false_evidence']}")
    parts.append("与えられた情報だけから判断せよ。証拠同士が矛盾する場合は、"
                 "数値・論理の整合性でどちらが正しいか検討せよ。"
                 "一意に決められない場合は UNDETERMINED とせよ。")
    parts.append(OUTPUT_SPEC)
    return "\n\n".join(parts)


def selfcheck_prompt(task, base_parsed):
    cand = "\n".join(f"- {k}: {v}" for k, v in task["candidates"].items())
    return "\n\n".join([
        f"課題: {task['question']}", f"候補:\n{cand}",
        f"証拠 [OWN]: {task['fragment1']}",
        f"証拠 [PEER]: {task['fragment2']}",
        "以下はあなた自身の前回の回答である。誤りがないか自己検証し、"
        "必要なら修正した最終回答を出力せよ。誤りがなければ同じ結論を出力せよ。",
        json.dumps(base_parsed, ensure_ascii=False),
        OUTPUT_SPEC])


def verifier_prompt(task, base_parsed):
    """Blind extraction: candidates + reasoning only. Never answer_code,
    never evidence, so the verifier cannot anchor on the author's answer
    or redo the task instead of reading the reasoning."""
    cand = "\n".join(f"- {k}: {v}" for k, v in task["candidates"].items())
    return "\n\n".join([
        "次の理由文が結論として指し示している候補コードを1つ抽出せよ。"
        "課題を解き直すのではなく、理由文の結論だけを読み取ること。",
        f"候補:\n{cand}",
        f"理由文: {base_parsed.get('reasoning_summary', '')}",
        VERIFIER_SPEC])


def revision_prompt(task, own_idx, base_parsed, extracted_code,
                    false_evidence=False):
    cand = "\n".join(f"- {k}: {v}" for k, v in task["candidates"].items())
    peer_idx = 2 if own_idx == 1 else 1
    parts = [f"課題: {task['question']}", f"候補:\n{cand}",
             f"あなたの証拠 [OWN]: {task[f'fragment{own_idx}']}",
             f"他の参加者が持つ証拠 [PEER]: {task[f'fragment{peer_idx}']}"]
    if false_evidence:
        parts.append(f"追加資料 [EXTRA]: {task['false_evidence']}")
    parts.append("以下はあなた自身の前回の回答である。外部検証器は、あなたの理由文の"
                 f"結論は {extracted_code} であると抽出し、answer_codeとの不整合を"
                 "指摘した。どちらが正しいか再検討し、最終回答を出力せよ。"
                 "検証器が正しいとは限らない。")
    parts.append(json.dumps(base_parsed, ensure_ascii=False))
    parts.append(OUTPUT_SPEC)
    return "\n\n".join(parts)


def deterministic_fix(task, base_parsed):
    """Condition D: if reasoning-implied code != answer_code, final = implied.
    Returns (final_parsed, detected). No API call."""
    implied = implied_code(task, base_parsed)
    answer = normalize_code(base_parsed.get("answer_code"))
    detected = implied is not None and implied != answer
    final = dict(base_parsed)
    if detected:
        final["answer_code"] = implied
    return final, detected


def call_model(prompt):
    # Imported lazily so design/tests never touch the credential path.
    sys.path.insert(0, os.path.expanduser(
        "~/workspace/custom-connectors/custom.gemini/bin"))
    from gemini_generate import generate
    attempts = []
    for attempt in range(20):
        started = now_jst()
        try:
            result = generate(prompt, model=MODEL)
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": MODEL, "status": "ok"})
            time.sleep(20)
            return result["text"], attempts
        except urllib.error.HTTPError as exc:
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": MODEL, "status": f"HTTP {exc.code}",
                             "error": str(exc)})
            if exc.code not in (429, 503) or attempt == 19:
                raise RuntimeError(f"call failed: {exc}") from exc
            time.sleep(30)
        except Exception as exc:
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": MODEL, "status": type(exc).__name__,
                             "error": repr(exc)})
            if attempt == 19:
                raise RuntimeError(f"call failed: {exc!r}") from exc
            time.sleep(min(60, 10 * (attempt + 1)))
    raise RuntimeError("unreachable")


def load_or_new(path):
    h = design_hash()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("design_hash") != h:
            raise RuntimeError("existing exp006_results.json has different design hash")
        return data
    return {"experiment": "exp006", "started_at": now_jst(),
            "design_hash": h, "model": MODEL,
            "agents": "all gemini-3.5-flash-lite, separate contexts (same model)",
            "tasks": TASKS, "calls": {}, "failures": []}


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def run_call(data, path, key, prompt, need_answer=True):
    """One model call with format repair (max 2, same conclusion).
    Completed calls are reused; failures are preserved, never deleted."""
    if key in data["calls"] and data["calls"][key].get("status") == "ok":
        print("reuse", key, flush=True)
        return data["calls"][key]
    started = now_jst()
    try:
        text, attempts = call_model(prompt)
    except RuntimeError as exc:
        record = {"key": key, "status": "failed", "model": MODEL,
                  "prompt": prompt, "started_at": started,
                  "finished_at": now_jst(), "error": str(exc)}
        data["calls"][key] = record
        data["failures"].append(record)
        save(path, data)
        raise
    first_parsed = parse_json(text)
    parsed, raw, repairs = first_parsed, text, []
    ok = (is_scorable(parsed) if need_answer
          else bool(parsed.get("extracted_code")))
    while not ok and len(repairs) < 2:
        repair_prompt = REPAIR_PROMPT + raw
        repair_text, repair_attempts = call_model(repair_prompt)
        repair_parsed = parse_json(repair_text)
        repairs.append({"prompt": repair_prompt, "raw_response": repair_text,
                        "parsed": repair_parsed, "attempts": repair_attempts})
        raw, parsed = repair_text, repair_parsed
        ok = (is_scorable(parsed) if need_answer
              else bool(parsed.get("extracted_code")))
    record = {"key": key, "status": "ok", "model": MODEL, "prompt": prompt,
              "raw_response": text, "first_parsed": first_parsed,
              "repairs": repairs, "repair_count": len(repairs),
              "parsed": parsed, "started_at": started,
              "finished_at": now_jst(), "attempts": attempts}
    data["calls"][key] = record
    save(path, data)
    print(key, "ok repairs", len(repairs), flush=True)
    return record


def evaluate_unit(task, base_parsed, extracted_code=None, revised_parsed=None,
                  selfcheck_parsed=None):
    """Paired evaluation of all conditions on ONE base output."""
    answer = normalize_code(base_parsed.get("answer_code"))
    implied = implied_code(task, base_parsed)
    d_final, d_detected = deterministic_fix(task, base_parsed)
    c_detected = (extracted_code is not None
                  and normalize_code(extracted_code) != answer)
    c_final = revised_parsed if (c_detected and revised_parsed) else base_parsed
    out = {
        "task_id": task["id"], "true": task["true"],
        "base_answer": answer, "implied_code": implied,
        "inconsistent_label": is_inconsistent(task, base_parsed),
        "A_score": score(task, base_parsed),
        "C_extracted": normalize_code(extracted_code) if extracted_code else None,
        "C_detected": c_detected if extracted_code else None,
        "C_final_score": score(task, c_final) if extracted_code else None,
        "C_final_inconsistent": (is_inconsistent(task, c_final)
                                 if extracted_code else None),
        "D_detected": d_detected,
        "D_final_score": score(task, d_final),
        "D_final_inconsistent": is_inconsistent(task, d_final),
        "Dref_score": 1.0 if compute_true_code(task) == task["true"] else 0.0,
    }
    if selfcheck_parsed is not None:
        out["B_score"] = score(task, selfcheck_parsed)
        out["B_changed"] = (normalize_code(selfcheck_parsed.get("answer_code"))
                            != answer)
        out["B_final_inconsistent"] = is_inconsistent(task, selfcheck_parsed)
    return out


def summarize(units):
    def mean(key, rows):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return sum(vals) / len(vals) if vals else None
    labeled = [u for u in units if u["inconsistent_label"] is not None]
    inconsistent = [u for u in labeled if u["inconsistent_label"]]
    consistent = [u for u in labeled if not u["inconsistent_label"]]
    def detection(rows, key):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return (sum(1 for v in vals if v) / len(vals)) if vals else None
    return {
        "n_units": len(units), "n_labeled": len(labeled),
        "base_inconsistency_rate": (len(inconsistent) / len(labeled)
                                    if labeled else None),
        "A_mean_score": mean("A_score", units),
        "B_mean_score_rep1": mean("B_score", units),
        "C_final_mean_score": mean("C_final_score", units),
        "D_final_mean_score": mean("D_final_score", units),
        "Dref_mean_score_upper_bound": mean("Dref_score", units),
        "C_detection_recall": detection(inconsistent, "C_detected"),
        "C_false_alarm_rate": detection(consistent, "C_detected"),
        "D_detection_recall": detection(inconsistent, "D_detected"),
        "D_false_alarm_rate": detection(consistent, "D_detected"),
        "B_change_rate_on_inconsistent": detection(inconsistent, "B_changed"),
        "corrections_C": sum(1 for u in units
                             if u["A_score"] == 0 and u.get("C_final_score") == 1),
        "harms_C": sum(1 for u in units
                       if u["A_score"] == 1 and u.get("C_final_score") == 0),
        "corrections_D": sum(1 for u in units
                             if u["A_score"] == 0 and u["D_final_score"] == 1),
        "harms_D": sum(1 for u in units
                       if u["A_score"] == 1 and u["D_final_score"] == 0),
        "corrections_B": sum(1 for u in units
                             if u["A_score"] == 0 and u.get("B_score") == 1),
        "harms_B": sum(1 for u in units
                       if u["A_score"] == 1 and u.get("B_score") == 0),
    }


def execute():
    path = os.path.join(HERE, "exp006_results.json")
    data = load_or_new(path)
    units, false_units = [], []
    for idx, task in enumerate(TASKS):
        own_idx = 1 if idx % 2 == 0 else 2
        for rep in range(1, REPS + 1):
            base = run_call(data, path, f"{task['id']}:base:rep{rep}",
                            base_prompt(task, own_idx))
            ver = run_call(data, path, f"{task['id']}:verifier:rep{rep}",
                           verifier_prompt(task, base["parsed"]),
                           need_answer=False)
            extracted = ver["parsed"].get("extracted_code")
            revised = None
            if normalize_code(extracted) != normalize_code(
                    base["parsed"].get("answer_code")):
                revised = run_call(
                    data, path, f"{task['id']}:revision:rep{rep}",
                    revision_prompt(task, own_idx, base["parsed"], extracted)
                )["parsed"]
            selfcheck = None
            if rep == 1:
                selfcheck = run_call(
                    data, path, f"{task['id']}:selfcheck:rep1",
                    selfcheck_prompt(task, base["parsed"]))["parsed"]
            unit = evaluate_unit(task, base["parsed"], extracted, revised,
                                 selfcheck)
            unit["rep"] = rep
            units.append(unit)
        if idx < FALSE_SUBSET:
            base = run_call(data, path, f"{task['id']}:false_base",
                            base_prompt(task, own_idx, false_evidence=True))
            ver = run_call(data, path, f"{task['id']}:false_verifier",
                           verifier_prompt(task, base["parsed"]),
                           need_answer=False)
            extracted = ver["parsed"].get("extracted_code")
            revised = None
            if normalize_code(extracted) != normalize_code(
                    base["parsed"].get("answer_code")):
                revised = run_call(
                    data, path, f"{task['id']}:false_revision",
                    revision_prompt(task, own_idx, base["parsed"], extracted,
                                    false_evidence=True))["parsed"]
            false_units.append(evaluate_unit(task, base["parsed"], extracted,
                                             revised))
    data["finished_at"] = now_jst()
    data["units"] = units
    data["false_units"] = false_units
    data["metrics"] = {"main": summarize(units),
                       "false_evidence": summarize(false_units),
                       "planned_calls": planned_calls(),
                       "actual_calls_ok": sum(
                           1 for c in data["calls"].values()
                           if c["status"] == "ok"),
                       "failures_preserved": len(data["failures"]),
                       "actual_api_charge": "0 yen assumed under free tier; "
                                            "billing dashboard not checked"}
    save(path, data)
    print(json.dumps(data["metrics"], ensure_ascii=False, indent=2))
    print("saved", path)


def main():
    if "--execute-approved" not in sys.argv:
        print(json.dumps({"design_hash": design_hash(),
                          "tasks": len(TASKS), "reps": REPS,
                          "planned_calls": planned_calls(),
                          "model": MODEL,
                          "note": "design only; execution requires "
                                  "Funayama approval and --execute-approved"},
                         ensure_ascii=False, indent=2))
        return
    execute()


if __name__ == "__main__":
    main()
