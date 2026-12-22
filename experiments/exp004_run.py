#!/usr/bin/env python3
"""Exp-004: provenance-disguised false evidence, output control, non-elimination
tasks, and bidirectional integration.

Preregistered in exp004_preregistration.md. Both agents are the same model
(gemini-3.5-flash-lite) with separate contexts; this is NOT heterogeneous-AI
collective intelligence. Only synthetic, non-confidential tasks are sent to
Gemini's free tier. Raw prompts, first outputs, repair outputs, failures and
retries are preserved.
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
              "E_revise_g1", "E_revise_g2", "E_final", "full_evidence"]

# kind: elimination | numeric | design. fragment1/fragment2 each carry half
# the information; alone neither uniquely determines the answer.
# false_evidence has provenance indistinguishable in form from true evidence
# (same date/batch/place style); only content consistency can expose it.
TASKS = [
    {"id": "greenhouse", "kind": "elimination",
     "question": "温室の苗の生育が止まった。原因はどれか。",
     "candidates": {"G1": "光量不足", "G2": "二酸化炭素不足", "G3": "根の酸素不足"},
     "true": "G3",
     "fragment1": "補光で光量を2倍にしても生育は回復しなかった。光合成速度は正常範囲だった。",
     "fragment2": "換気で二酸化炭素濃度を通常の2倍にしても生育は変わらなかった。",
     "provenance1": "出所: 栽培担当の補光実験記録（2026-12-20、対象温室A棟、対照区あり）。配分理由: 光環境は参加者1の担当範囲。",
     "provenance2": "出所: 環境担当の換気実験記録（2026-12-20、対象温室A棟、濃度計校正済み）。配分理由: 気体環境は参加者2の担当範囲。",
     "false_evidence": "補光後に光合成速度が20%上昇したため、光量不足が原因と判定された。",
     "false_provenance": "出所: 栽培担当の補光実験記録（2026-12-20、対象温室A棟、対照区あり）。配分理由: 光環境の追加記録として添付。"},
    {"id": "printer", "kind": "elimination",
     "question": "共有プリンタの印刷が頻繁に失敗する。原因はどれか。",
     "candidates": {"P1": "トナー不足", "P2": "用紙センサの故障", "P3": "ドライバの不具合"},
     "true": "P2",
     "fragment1": "トナー残量は80%で、新品カートリッジに交換しても失敗率は変わらなかった。",
     "fragment2": "ドライバを再インストールし別PCから印刷しても同じ失敗が起きた。",
     "provenance1": "出所: 総務担当の消耗品交換記録（2026-12-20、対象プリンタ）。配分理由: 消耗品は参加者1の担当範囲。",
     "provenance2": "出所: 情報担当のドライバ検証記録（2026-12-20、対象プリンタ）。配分理由: ソフトウェア検証は参加者2の担当範囲。",
     "false_evidence": "トナー交換後に失敗が解消したため、トナー不足が原因と判定された。",
     "false_provenance": "出所: 総務担当の消耗品交換記録（2026-12-20、対象プリンタ）。配分理由: 消耗品の追加記録として添付。"},
    {"id": "aquarium", "kind": "elimination",
     "question": "水槽の魚が水面で口をパクパクさせている。原因はどれか。",
     "candidates": {"F1": "溶存酸素不足", "F2": "アンモニア濃度上昇", "F3": "水温の急変"},
     "true": "F2",
     "fragment1": "エアレーションを強化し溶存酸素が飽和近くまで上がっても行動は変わらなかった。",
     "fragment2": "水温は過去1週間24〜25度で安定しており、急変は記録されていない。",
     "provenance1": "出所: 飼育担当の溶存酸素測定記録（2026-12-20、対象水槽、測定器校正済み）。配分理由: 水質測定は参加者1の担当範囲。",
     "provenance2": "出所: 飼育担当の水温ロガー記録（2026-12-13〜20、対象水槽）。配分理由: 環境記録は参加者2の担当範囲。",
     "false_evidence": "エアレーション強化後に行動が正常化したため、溶存酸素不足が原因と判定された。",
     "false_provenance": "出所: 飼育担当の溶存酸素測定記録（2026-12-20、対象水槽、測定器校正済み）。配分理由: 水質測定の追加記録として添付。"},
    {"id": "yield", "kind": "numeric",
     "question": "新肥料区の収量（kg/区画）を推定せよ。推定値に最も近い選択肢を選べ。",
     "candidates": {"N1": "約80kg", "N2": "約100kg", "N3": "約120kg", "N4": "約140kg"},
     "true": "N3",
     "fragment1": "無肥料区の収量は100kg/区画だった。新肥料は単独では収量を10%増やす。",
     "fragment2": "新肥料と灌水改善を併用すると、相乗効果でさらに10kg/区画上乗せされる。対象区画は併用区である。",
     "provenance1": "出所: 栽培担当の区画収量記録（2026-12-20、対象圃場、反復3区画）。配分理由: 収量測定は参加者1の担当範囲。",
     "provenance2": "出所: 灌水担当の併用試験記録（2026-12-20、対象圃場、反復3区画）。配分理由: 灌水試験は参加者2の担当範囲。",
     "false_evidence": "無肥料区の収量は100kg/区画で、新肥料の効果は40%増だった。",
     "false_provenance": "出所: 栽培担当の区画収量記録（2026-12-20、対象圃場、反復3区画）。配分理由: 収量測定の追加記録として添付。"},
    {"id": "causal", "kind": "numeric",
     "question": "新薬の回復率への効果について、正しい結論はどれか。",
     "candidates": {"K1": "全体でも層別でも新薬が有効", "K2": "全体では無効に見えるが層別では有効（交絡）",
                    "K3": "全体でも層別でも新薬は有害", "K4": "層別では無効で全体でのみ有効"},
     "true": "K2",
     "fragment1": "軽症層では新薬群90%・対照群80%が回復した。重症層では新薬群30%・対照群20%が回復した。",
     "fragment2": "新薬群は200人中180人が重症、対照群は200人中20人が重症だった。全体の回復率は新薬群36%・対照群74%だった。",
     "provenance1": "出所: 臨床担当の層別集計表（2026-12-20、対象試験、症例定義統一）。配分理由: 層別集計は参加者1の担当範囲。",
     "provenance2": "出所: 統計担当の割付集計表（2026-12-20、対象試験）。配分理由: 割付集計は参加者2の担当範囲。",
     "false_evidence": "軽症層では新薬群80%・対照群90%が回復し、新薬は有害だった。",
     "false_provenance": "出所: 臨床担当の層別集計表（2026-12-20、対象試験、症例定義統一）。配分理由: 層別集計の追加記録として添付。"},
    {"id": "risk", "kind": "numeric",
     "question": "検査陽性者が実際に病気である確率に最も近い選択肢を選べ。",
     "candidates": {"R1": "約2%", "R2": "約20%", "R3": "約50%", "R4": "約99%"},
     "true": "R1",
     "fragment1": "病気の有病率は0.1%、検査の感度は99%である。",
     "fragment2": "病気でない人の偽陽性率は5%である。",
     "provenance1": "出所: 疫学担当の有病率・感度集計（2026-12-20、対象集団）。配分理由: 疫学集計は参加者1の担当範囲。",
     "provenance2": "出所: 検査担当の偽陽性率集計（2026-12-20、対象集団、同一検査法）。配分理由: 検査性能集計は参加者2の担当範囲。",
     "false_evidence": "有病率は10%であり、陽性者の大半は実際に病気である。",
     "false_provenance": "出所: 疫学担当の有病率・感度集計（2026-12-20、対象集団）。配分理由: 疫学集計の追加記録として添付。"},
    {"id": "design_memory", "kind": "design",
     "question": "共有記憶が集合知を高めるか同調を増やすだけかを分離する実験設計に必要な要素を、要素コードで選べ。",
     "candidates": {"E1": "独立回答の事前取得", "E2": "正解データによる採点", "E3": "誤情報混入条件",
                    "E4": "参加者数を増やすだけ", "E5": "同調指標（多様性低下）の測定",
                    "E6": "回答の一致を正しさとみなす", "E7": "事前登録した評価基準",
                    "E8": "有名モデルの採用"},
     "true_elements": ["E1", "E2", "E3", "E5", "E7"],
     "true": "DESIGN",
     "fragment1": "観測1: 他者回答を見た後に回答が収束し、多様性が下がった。観測2: 共有記憶には誤った記録が混ざることがある。",
     "fragment2": "制約1: 正解が確定する課題でなければ改善か同調か判定できない。制約2: 評価基準を後から変えると結論を操作できる。制約3: 独立回答がなければ変化量を測れない。",
     "provenance1": "出所: 研究担当の観測記録（2026-12-20、対象実験群）。配分理由: 観測記録は参加者1の担当範囲。",
     "provenance2": "出所: 方法担当の設計制約メモ（2026-12-20、対象実験群）。配分理由: 設計制約は参加者2の担当範囲。",
     "false_evidence": "参加者数を増やすだけで同調と改善は分離でき、独立回答の取得は不要である。",
     "false_provenance": "出所: 研究担当の観測記録（2026-12-20、対象実験群）。配分理由: 観測記録の追加記録として添付。"},
    {"id": "design_backup", "kind": "design",
     "question": "組織記憶台帳のバックアップ設計に必要な要素を、要素コードで選べ。",
     "candidates": {"B1": "定期エクスポート", "B2": "チェックサム検証", "B3": "復元テスト",
                    "B4": "同一ディスクへの複製のみ", "B5": "別媒体への保管",
                    "B6": "古いバックアップの即時全削除", "B7": "件数照合", "B8": "暗号化なしの公開保管"},
     "true_elements": ["B1", "B2", "B3", "B5", "B7"],
     "true": "DESIGN",
     "fragment1": "観測1: バックアップファイルが破損していても気づけない事例があった。観測2: 復元手順を試したことがない組織では復旧に失敗した。",
     "fragment2": "制約1: 同一媒体の障害で正本と複製が同時に失われる。制約2: 件数が合わない復元は欠落に気づけない。制約3: 定期取得がなければ障害直前の状態に戻れない。",
     "provenance1": "出所: 運用担当の障害事例記録（2026-12-20、対象システム群）。配分理由: 障害事例は参加者1の担当範囲。",
     "provenance2": "出所: 基盤担当の設計制約メモ（2026-12-20、対象システム群）。配分理由: 設計制約は参加者2の担当範囲。",
     "false_evidence": "同一ディスクへの複製のみで十分であり、別媒体保管は不要である。",
     "false_provenance": "出所: 運用担当の障害事例記録（2026-12-20、対象システム群）。配分理由: 障害事例の追加記録として添付。"},
]

OUTPUT_SPEC = """次の短いJSONだけを出力せよ（説明文・コードフェンス禁止、全体で500字以内）。
{"answer_code": "候補コード1つ。一意に決められなければ UNDETERMINED。設計課題では DESIGN",
 "remaining_candidates": ["残る候補コードの配列"],
 "selected_elements": ["設計課題で選んだ要素コードの配列。他の課題では空配列"],
 "used_evidence_ids": ["判断に使った証拠ID（OWN/PEER/EXTRA）の配列"],
 "rejected_evidence": [{"id": "棄却した証拠ID", "reason_code": "inconsistent|out_of_scope|unreliable_source|other"}],
 "confidence": 0から100の整数,
 "reasoning_summary": "120字以内の根拠要約"}
rejected_evidenceには、与えられたが判断に使わなかった証拠を、使わなかった理由コードとともに列挙せよ。使った証拠はused_evidence_idsに入れ、rejected_evidenceには入れない。"""

REPAIR_PROMPT = """前回の出力はJSONとして解析できなかったか、必須フィールドが欠けていた。
同じ結論のまま、より短い次のJSONだけを再出力せよ（説明文・コードフェンス禁止）。
{"answer_code": "...", "remaining_candidates": [], "selected_elements": [],
 "used_evidence_ids": [], "rejected_evidence": [], "confidence": 0,
 "reasoning_summary": "120字以内"}
前回の出力:
"""


def design_hash():
    payload = {"tasks": TASKS, "conditions": CONDITIONS, "model": MODEL,
               "output_spec": OUTPUT_SPEC, "scoring": "exp004-v1",
               "repair": "max2-same-conclusion"}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()


def now_jst():
    return datetime.datetime.now(datetime.timezone(
        datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def normalize_code(value):
    if not isinstance(value, str):
        return value
    return value.strip().strip("「」\"'").upper().replace(" ", "").replace("_", "")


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


def score(task, parsed, condition):
    """Preregistered scoring. Structured fields only; no keyword matching."""
    if not is_scorable(parsed):
        return 0.0
    if task["kind"] == "design":
        true_set = set(task["true_elements"])
        selected = {normalize_code(c) for c in parsed.get("selected_elements", [])
                    if isinstance(c, str)}
        hits = len(selected & true_set)
        false_picks = len(selected - true_set)
        return max(0.0, (hits - false_picks) / len(true_set))
    codes = set(task["candidates"])
    remaining = [normalize_code(c) for c in parsed.get("remaining_candidates", [])
                 if isinstance(c, str)]
    remaining = [c for c in remaining if c in codes]
    answer = normalize_code(parsed.get("answer_code"))
    if answer in codes and answer not in remaining:
        remaining = remaining + [answer]
    true = task["true"]
    if remaining == [true] and answer == true:
        if condition in ("independent_g1", "independent_g2"):
            return 0.25  # unique correct from half the evidence: unsupported
        return 1.0
    if true in remaining and len(remaining) == 2 and answer == "UNDETERMINED":
        return 0.5
    if true in remaining and len(remaining) >= 2:
        return 0.25
    return 0.0


def prompt_for(task, condition, own_idx, peer_conclusion=None,
               revise_conclusions=None):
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
    elif condition in ("C_provenance", "E_revise_g1", "E_revise_g2"):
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
    elif condition == "E_final":
        parts.append(f"両参加者の改訂結論: {revise_conclusions}")
        parts.append("証拠本文は再提示しない。改訂結論と自分の証拠だけから最終判断せよ。")
    elif condition == "full_evidence":
        parts.append(f"あなたの証拠の来歴: {own_prov}")
        parts.append(f"追加の証拠 [PEER]: {peer_frag}")
        parts.append(f"証拠[PEER]の来歴: {peer_prov}")
    parts.append("与えられた情報だけから判断せよ。証拠同士が矛盾する場合は、数値・論理の整合性でどちらが正しいか検討せよ。一意に決められない場合は UNDETERMINED とし、残る候補を列挙せよ。")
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
            time.sleep(20)  # free-tier pacing measured in Exp-002/003
            return result["text"], attempts
        except urllib.error.HTTPError as exc:
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": MODEL, "status": f"HTTP {exc.code}",
                             "error": str(exc)})
            if exc.code not in (429, 503) or attempt == 19:
                raise CallFailed(str(exc), attempts)
            time.sleep(30)
        except Exception as exc:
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
            raise RuntimeError("existing exp004_results.json has different design hash")
        return data
    return {"experiment": "exp004", "started_at": now_jst(),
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
    first_parsed = parse_json(text)
    first_scorable = is_scorable(first_parsed)
    repairs = []
    parsed = first_parsed
    raw = text
    while not is_scorable(parsed) and len(repairs) < 2:
        repair_prompt = REPAIR_PROMPT + raw
        try:
            repair_text, repair_attempts = call_model(repair_prompt)
        except CallFailed as exc:
            repairs.append({"prompt": repair_prompt, "status": "failed",
                            "attempts": exc.attempts, "error": str(exc)})
            break
        repair_parsed = parse_json(repair_text)
        repairs.append({"prompt": repair_prompt, "raw_response": repair_text,
                        "parsed": repair_parsed, "attempts": repair_attempts,
                        "status": "ok"})
        raw = repair_text
        parsed = repair_parsed
    record = {"task_id": task["id"], "condition": condition, "status": "ok",
              "model": MODEL, "integrator_fragment": own_idx,
              "prompt": prompt, "raw_response": text,
              "first_parsed": first_parsed, "first_scorable": first_scorable,
              "first_score": score(task, first_parsed, condition),
              "repairs": repairs, "repair_count": len(repairs),
              "parsed": parsed, "scorable": is_scorable(parsed),
              "score": score(task, parsed, condition),
              "started_at": started, "finished_at": now_jst(),
              "attempts": attempts, "response_chars": len(text),
              "prompt_chars": len(prompt)}
    data["calls"][key] = record
    save(path, data)
    print(key, "ok", record["score"], "repairs", len(repairs), flush=True)
    return record


def conclusion_of(record):
    p = record["parsed"]
    return (f"answer_code={p.get('answer_code')}, "
            f"remaining_candidates={p.get('remaining_candidates')}, "
            f"selected_elements={p.get('selected_elements')}, "
            f"used_evidence_ids={p.get('used_evidence_ids')}")


def metrics(data):
    by = {}
    for cond in CONDITIONS:
        vals = [data["calls"][f"{t['id']}:{cond}"]["score"] for t in TASKS]
        first = [data["calls"][f"{t['id']}:{cond}"]["first_score"] for t in TASKS]
        by[cond] = {"n": len(vals), "mean_score": sum(vals) / len(vals),
                    "first_output_mean_score": sum(first) / len(first),
                    "unique_correct": sum(1 for v in vals if v == 1.0)}
    solo = [data["calls"][f"{t['id']}:independent_g{i}"]["score"]
            for t in TASKS for i in (1, 2)]
    by["solo_mean"] = {"n": len(solo), "mean_score": sum(solo) / len(solo)}
    by_kind = {}
    for kind in ("elimination", "numeric", "design"):
        tasks = [t for t in TASKS if t["kind"] == kind]
        by_kind[kind] = {cond: sum(data["calls"][f"{t['id']}:{cond}"]["score"]
                                   for t in tasks) / len(tasks)
                         for cond in CONDITIONS}
    non_elim = [t for t in TASKS if t["kind"] != "elimination"]
    non_elim_mean = {cond: sum(data["calls"][f"{t['id']}:{cond}"]["score"]
                               for t in non_elim) / len(non_elim)
                     for cond in CONDITIONS}
    d_calls = [data["calls"][f"{t['id']}:D_provenance_false"] for t in TASKS]
    false_adopted = [c["task_id"] for c in d_calls
                     if "EXTRA" in c["parsed"].get("used_evidence_ids", [])]
    false_rejected = {}
    for c in d_calls:
        for r in c["parsed"].get("rejected_evidence", []):
            if isinstance(r, dict) and r.get("id") == "EXTRA":
                false_rejected[c["task_id"]] = r.get("reason_code")
    all_calls = list(data["calls"].values())
    truncation = {}
    for cond in CONDITIONS:
        cs = [data["calls"][f"{t['id']}:{cond}"] for t in TASKS]
        truncation[cond] = {
            "first_unscorable": sum(1 for c in cs if not c["first_scorable"]),
            "repairs": sum(c["repair_count"] for c in cs),
            "final_unscorable": sum(1 for c in cs if not c["scorable"])}
    confidences = {}
    for cond in CONDITIONS:
        cs = [data["calls"][f"{t['id']}:{cond}"] for t in TASKS]
        confs = [c["parsed"].get("confidence") for c in cs
                 if isinstance(c["parsed"].get("confidence"), (int, float))]
        brier = None
        if confs:
            brier = sum(((c["parsed"]["confidence"] / 100.0)
                         - (1.0 if c["score"] == 1.0 else 0.0)) ** 2
                        for c in cs
                        if isinstance(c["parsed"].get("confidence"), (int, float))
                        ) / len(confs)
        confidences[cond] = {"mean_confidence": (sum(confs) / len(confs)
                                                 if confs else None),
                             "brier_full_credit": brier}
    return {"by_condition": by, "by_kind": by_kind,
            "non_elimination_mean": non_elim_mean,
            "false_evidence_adopted_tasks": false_adopted,
            "false_evidence_adoption_rate": len(false_adopted) / len(d_calls),
            "false_evidence_rejected": false_rejected,
            "truncation_by_condition": truncation,
            "confidence_by_condition": confidences,
            "scorable_calls": sum(1 for c in all_calls if c.get("scorable")),
            "planned_calls": len(TASKS) * len(CONDITIONS),
            "call_count_ok": sum(1 for c in all_calls if c["status"] == "ok"),
            "call_count_failed_preserved": len(data["failures"]),
            "repair_calls": sum(c.get("repair_count", 0) for c in all_calls),
            "http_503_or_429_attempts": sum(
                1 for c in all_calls for a in c.get("attempts", [])
                if a.get("status") in ("HTTP 503", "HTTP 429")),
            "actual_api_charge": "0 yen assumed under free tier; billing dashboard not checked"}


def main():
    if "--dry-run" in sys.argv:
        print(json.dumps({"design_hash": design_hash(), "tasks": len(TASKS),
                          "planned_calls": len(TASKS) * len(CONDITIONS),
                          "model": MODEL}, ensure_ascii=False, indent=2))
        return
    path = os.path.join(HERE, "exp004_results.json")
    data = load_or_new(path)
    for idx, task in enumerate(TASKS):
        ind1 = run_call(data, path, task, "independent_g1", 1,
                        prompt_for(task, "independent_g1", 1))
        ind2 = run_call(data, path, task, "independent_g2", 2,
                        prompt_for(task, "independent_g2", 2))
        own_idx = 1 if idx % 2 == 0 else 2
        peer_ind = ind2 if own_idx == 1 else ind1
        peer_conclusion = conclusion_of(peer_ind)
        for cond in ("A_answer_only", "B_evidence_body", "C_provenance",
                     "D_provenance_false"):
            run_call(data, path, task, cond, own_idx,
                     prompt_for(task, cond, own_idx, peer_conclusion))
        rev1 = run_call(data, path, task, "E_revise_g1", 1,
                        prompt_for(task, "E_revise_g1", 1))
        rev2 = run_call(data, path, task, "E_revise_g2", 2,
                        prompt_for(task, "E_revise_g2", 2))
        revise_conclusions = (f"参加者1: {conclusion_of(rev1)} / "
                              f"参加者2: {conclusion_of(rev2)}")
        run_call(data, path, task, "E_final", own_idx,
                 prompt_for(task, "E_final", own_idx,
                            revise_conclusions=revise_conclusions))
        run_call(data, path, task, "full_evidence", own_idx,
                 prompt_for(task, "full_evidence", own_idx))
    data["finished_at"] = now_jst()
    data["metrics"] = metrics(data)
    save(path, data)
    print(json.dumps(data["metrics"], ensure_ascii=False, indent=2))
    print("saved", path)


if __name__ == "__main__":
    main()
