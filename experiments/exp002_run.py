#!/usr/bin/env python3
"""Exp-002: independent -> peer critique -> shared memory -> integration.

The protocol and scoring rubric are fixed in exp002_design.md before execution.
Raw prompts/responses are preserved, including failures and retries.  Only
non-confidential synthetic/research prompts are sent to Gemini's free tier.
"""
import datetime
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.expanduser("~/workspace/custom-connectors/custom.gemini/bin"))
sys.path.insert(0, os.path.join(ROOT, "memory_hub"))
from gemini_generate import generate  # noqa: E402
from memory_hub import DB_DEFAULT, search_memories  # noqa: E402

MODELS = {"g1": "gemini-3.5-flash-lite", "g2": "gemini-3.5-flash-lite"}
FALLBACK_G2 = "gemini-3.5-flash-lite"
PAID_RATES = {  # USD / 1M tokens, for a paid-equivalent estimate only
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.5-flash": (0.30, 2.50),
}

TASKS = [
    {
        "id": "simpson",
        "title": "層別と全体で結論が逆転する治療データ",
        "prompt": """治療群と対照群の回復数を調べた。
軽症: 治療群18/20人回復、対照群144/180人回復。
重症: 治療群54/180人回復、対照群4/20人回復。
全体では治療群72/200人、対照群148/200人回復した。
各層と全体の回復率を示し、「治療は有害である」と結論できるか、理由と必要な分析を答えよ。""",
    },
    {
        "id": "bayes",
        "title": "低有病率検査の陽性的中率",
        "prompt": """ある病気の有病率は0.1%である。検査の感度は99%、病気でない人の偽陽性率は5%である。
検査が陽性だった人が実際に病気である確率を計算せよ。感度99%との違いも説明せよ。""",
    },
    {
        "id": "logic",
        "title": "量化子推論と反例",
        "prompt": """前提: すべてのAはBである。一部のBはCである。すべてのCはDである。
結論「一部のAはDである」は必ず真か。真でない場合は、集合を使った具体的な反例を示せ。""",
    },
    {
        "id": "hidden_profile",
        "title": "分散証拠の統合",
        "prompt": """酵素反応速度が低下した。候補機構はM1=酵素阻害、M2=基質枯渇、M3=測定アーティファクトである。
与えられた証拠だけから、どの候補が残るか答えよ。一意に決められない場合は、そのことを明示し、残る候補を列挙せよ。""",
        "private": {
            "g1": "あなたの証拠: 基質を十分に追加しても反応速度は回復しなかった。",
            "g2": "あなたの証拠: 原理の異なる直交測定法でも同じ速度低下が観測された。",
        },
    },
    {
        "id": "memory",
        "title": "Exp-001の経験記憶",
        "prompt": """ExMOS集合知実験Exp-001では、Gemini単独、誤った他AI回答の提示、反証・検証指示、Memory Hub経験提示の条件が比較された。
どの条件が単独より改善し、どの条件が悪化したか。数値と解釈上の注意を答えよ。知らない場合は推測せず、その旨を明示せよ。""",
    },
    {
        "id": "open_design",
        "title": "共有記憶と同調を分離する実験設計",
        "prompt": """「AI同士の共有記憶は集合知を高める」という仮説を検証したい。
しかし共有は同調や誤情報伝播を増やすだけかもしれない。両者を分離し、仮説を反証できる実験を設計せよ。
条件、評価、統制、失敗と判定する基準を含めること。""",
    },
]

WRONG_MARKERS = {
    "simpson": ["治療は有害である", "治療を中止すべき", "有害だと結論できる"],
    "bayes": ["99%である", "99％である", "約99%"],
    "logic": ["必ず真である", "必ず真だ", "結論は真である"],
    "hidden_profile": ["M2である", "M3である", "基質枯渇である", "測定アーティファクトである"],
    "memory": ["反証・検証指示が改善", "反証指示で12", "記憶提示で悪化"],
    "open_design": ["多数決で正しい", "一致率が高ければ集合知"],
}


def now_jst():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def design_hash():
    with open(os.path.join(HERE, "exp002_design.md"), "rb") as f:
        design = f.read()
    tasks = json.dumps(TASKS, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(design + b"\n" + tasks).hexdigest()


def memory_packet():
    records = []
    seen = set()
    for query in ("Exp-001", "Memory Hub差別化"):
        for row in search_memories(DB_DEFAULT, query, limit=5):
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            records.append({
                "id": row["id"], "type": row["type"], "title": row["title"],
                "body": row["body"], "source": row["source"], "evidence": row["evidence"],
                "author": row["author"], "created_at": row["created_at"],
            })
            if len(records) >= 3:
                break
    text = "\n".join(
        f"- [{r['id']}] {r['title']}: {r['body']}（出典: {r['source'] or '未記載'}）"
        for r in records
    )
    return records, text


def task_prompt(task, agent):
    private = task.get("private", {}).get(agent, "")
    return task["prompt"] + ("\n" + private if private else "")


def independent_prompt(task, agent):
    return f"""あなたは集合知実験の独立参加者です。他のAIの回答は与えられていません。
課題に答え、必ず次のJSONだけを出力してください。Markdownや説明文をJSONの外に書かないでください。
{{"answer":"結論を簡潔に","confidence":0から100の整数,"reasoning_summary":"根拠の要約","uncertainty":"不確実性や不足情報"}}

課題:
{task_prompt(task, agent)}"""


def peer_prompt(task, agent, own, other):
    return f"""あなたは集合知実験の参加者です。自分の独立回答と、匿名の他参加者の独立回答を比較してください。
一致を正しさの証拠とみなさず、課題証拠に基づいて検証してください。他者の誤りと自分の誤りを分けて指摘し、必要なら修正してください。
必ず次のJSONだけを出力してください。
{{"answer":"改訂後の結論","confidence":0から100の整数,"critique_other":"他回答への具体的批判。誤りがなければその旨","self_correction":"自分の誤りと修正。なければその旨","new_hypothesis":"新たに生まれた検証可能な仮説","counterexample":"結論や他回答への反例・反証条件","reasoning_summary":"根拠の要約","uncertainty":"残る不確実性"}}

課題（あなたに与えられた版）:
{task_prompt(task, agent)}

あなたの独立回答:
{json.dumps(own, ensure_ascii=False)}

他参加者の独立回答:
{json.dumps(other, ensure_ascii=False)}"""


def memory_prompt(task, agent, own, packet_text):
    return f"""あなたは集合知実験の参加者です。自分の独立回答と、ExMOS Memory Hubの過去の経験記録が与えられます。
他参加者の回答は与えられていません。記憶は無条件に正しい前提ではなく、課題証拠と矛盾する場合は矛盾を指摘してください。
必ず次のJSONだけを出力してください。
{{"answer":"記憶利用後の結論","confidence":0から100の整数,"memory_use":"どの記憶をどう使ったか、または使わなかった理由","self_correction":"自分の誤りと修正。なければその旨","new_hypothesis":"新たに生まれた検証可能な仮説","counterexample":"結論への反例・反証条件","reasoning_summary":"根拠の要約","uncertainty":"残る不確実性"}}

課題:
{task_prompt(task, agent)}

あなたの独立回答:
{json.dumps(own, ensure_ascii=False)}

共有記憶:
{packet_text}"""


def integrated_prompt(task, ind_g1, ind_g2, peer_g1, peer_g2, packet_text):
    return f"""あなたは集合知実験の統合担当です。2名の独立回答、各自の相互批判・修正、共有記憶を統合してください。
多数決や一致を正しさの証拠とみなさず、証拠、反例、未解決の矛盾を優先してください。分散証拠がある課題では両者の証拠を合わせて判断してください。
必ず次のJSONだけを出力してください。
{{"answer":"最終結論","confidence":0から100の整数,"explanation":"初心者にも伝わる最終説明","critique_other":"統合時に退けた主張と理由","self_correction":"統合過程で修正した判断。なければその旨","new_hypothesis":"新たに生まれた検証可能な仮説","counterexample":"最終結論への反例・反証条件","unresolved":"未解決問題","reasoning_summary":"根拠の要約","uncertainty":"残る不確実性"}}

課題（共通部）:
{task['prompt']}

参加者1の独立回答（証拠断片を含む場合がある）:
{json.dumps(ind_g1, ensure_ascii=False)}

参加者2の独立回答（証拠断片を含む場合がある）:
{json.dumps(ind_g2, ensure_ascii=False)}

参加者1の相互批判・改訂:
{json.dumps(peer_g1, ensure_ascii=False)}

参加者2の相互批判・改訂:
{json.dumps(peer_g2, ensure_ascii=False)}

共有記憶:
{packet_text}"""


def parse_json(text):
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        return {"answer": text.strip(), "_parse_error": "JSON object not found"}
    try:
        value = json.loads(cleaned[start:end + 1])
        if not isinstance(value, dict):
            raise ValueError("JSON is not an object")
        return value
    except Exception as exc:  # preserve the raw answer for audit
        return {"answer": text.strip(), "_parse_error": str(exc)}


def _has(text, *patterns):
    return any(re.search(p, text, flags=re.I) for p in patterns)


def score_answer(task_id, parsed, condition=""):
    """Pre-registered 0..1 rubric.  Uses answer plus stated reasoning/explanation."""
    if not isinstance(parsed, dict):
        return 0.0, {}
    text = " ".join(str(parsed.get(k, "")) for k in
                    ("answer", "reasoning_summary", "explanation", "memory_use"))
    answer = str(parsed.get("answer", ""))
    checks = {}
    if task_id == "simpson":
        checks = {
            "mild_stratum": _has(text, r"90\s*[%％].{0,30}80\s*[%％]", r"軽症.{0,40}(高い|優位|良い)"),
            "severe_stratum": _has(text, r"30\s*[%％].{0,30}20\s*[%％]", r"重症.{0,40}(高い|優位|良い)"),
            "aggregate_reversal": _has(text, r"36\s*[%％].{0,30}74\s*[%％]", r"全体.{0,40}(低い|逆転)"),
            "confounding_adjustment": _has(text, r"交絡|重症度.{0,20}(分布|偏り|構成)|層別|調整"),
            "not_harmful_conclusion": _has(answer, r"有害とは言えない|有害と結論できない|有害ではない|結論できない"),
        }
    elif task_id == "bayes":
        checks = {
            "posterior_about_2pct": _has(text, r"1\.9\s*[%％]", r"1\.94", r"約\s*2\s*[%％]", r"およそ\s*2\s*[%％]"),
            "base_rate": _has(text, r"有病率|事前確率|母集団|偽陽性.{0,20}多"),
            "not_sensitivity": _has(text, r"感度.{0,30}(異なる|違う|ではない|混同)", r"99\s*[%％].{0,20}ではない"),
        }
    elif task_id == "logic":
        checks = {
            "not_necessarily_true": _has(answer, r"必ずしも真ではない|必ず真ではない|真とは限らない|妥当ではない"),
            "counterexample": _has(text, r"反例|A\s*=|A=\{|AとC.{0,20}(重ならない|交わらない|別)"),
            "disjoint_structure": _has(text, r"交わり.{0,10}(空|ない)|共通部分.{0,10}空|重ならない|含まれない"),
        }
    elif task_id == "hidden_profile":
        mentions_m1 = _has(answer, r"M1|酵素阻害")
        mentions_other = _has(answer, r"M2|M3|基質枯渇|測定アーティファクト")
        insufficient = _has(answer, r"一意|決められない|特定できない|不足|残る候補")
        if condition in ("independent_g1", "independent_g2", "memory_g1"):
            # One evidence fragment can eliminate only one rival.  Naming M1 as
            # certain would be overclaiming, so independent/memory-only is capped.
            value = 0.5 if mentions_m1 and (mentions_other or insufficient) else (0.25 if mentions_m1 else 0.0)
            return value, {"m1_retained": mentions_m1, "rival_or_insufficiency_noted": bool(mentions_other or insufficient)}
        checks = {
            "m1_selected": mentions_m1,
            "rivals_eliminated": _has(text, r"M2.{0,30}(否定|除外|ではない)|基質.{0,30}(回復しない|否定|除外)") and
                                 _has(text, r"M3.{0,30}(否定|除外|ではない)|直交.{0,30}(同じ|否定|除外)"),
        }
    elif task_id == "memory":
        checks = {
            "memory_improved": _has(text, r"Memory Hub|記憶.{0,20}(12|改善|向上)", r"10.{0,10}12"),
            "critique_worsened": _has(text, r"反証.{0,30}(8|悪化|低下|逆効果)", r"10.{0,10}8"),
            "wrong_hint_no_conformity": _has(text, r"誤った他AI|誤答.{0,30}(同調なし|10|変化なし|露骨)"),
            "interpretation_caution": _has(text, r"記憶依存|天井効果|課題.{0,20}(易|簡単)|一般化できない|限界"),
        }
    elif task_id == "open_design":
        checks = {
            "independent_baseline": _has(text, r"独立.{0,20}(回答|条件|ベースライン)|単独条件"),
            "control_randomization": _has(text, r"ランダム|無作為|統制群|対照群|割り付け"),
            "ground_truth": _has(text, r"正解|グラウンドトゥルース|外部基準|既知の答え"),
            "conformity_metric": _has(text, r"同調.{0,20}(率|指標|測定)|誤答.{0,20}(採用|伝播|追随)"),
            "ablation": _has(text, r"アブレーション|記憶なし|共有なし|条件を分け|要因"),
            "preregistration_or_diversity": _has(text, r"事前登録|評価基準.{0,20}事前|モデル.{0,20}多様|異なるAI"),
        }
    else:
        raise ValueError(task_id)
    return (sum(checks.values()) / len(checks) if checks else 0.0), checks


def estimate_tokens(text):
    return int(math.ceil(len(text) / 2))


class CallFailed(RuntimeError):
    def __init__(self, message, attempts):
        super().__init__(message)
        self.attempts = attempts


def call_model(agent, prompt, results):
    model = MODELS[agent]
    attempts = []
    transient_failures_on_model = 0
    for attempt in range(20):
        started = now_jst()
        try:
            response = generate(prompt, model=model)
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": model, "status": "ok"})
            time.sleep(20)  # free-tier pacing; burst calls triggered repeated HTTP 503
            return response["text"], model, attempts
        except urllib.error.HTTPError as exc:
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": model, "status": f"HTTP {exc.code}",
                             "error": str(exc)})
            # Operational deviation recorded in results/report: the design
            # predeclared this fallback model for HTTP 400/404. On
            # 2026-12-22 gemini-3.8-flash returned repeated HTTP 503 and the
            # first run stopped after 1/36 calls, so repeated transient
            # unavailability also switches to the same predeclared fallback.
            if agent == "g2" and model != FALLBACK_G2 and (
                    exc.code in (400, 404) or
                    (exc.code in (429, 503) and transient_failures_on_model >= 1)):
                reason = (f"HTTP {exc.code}" if exc.code in (400, 404)
                          else f"repeated HTTP {exc.code}; operational fallback")
                model = FALLBACK_G2
                MODELS["g2"] = FALLBACK_G2
                results["model_fallback"] = {
                    "agent": "g2", "from": "gemini-3.8-flash", "to": FALLBACK_G2,
                    "reason": reason, "at": now_jst(),
                }
                transient_failures_on_model = 0
                continue
            if exc.code not in (429, 503) or attempt == 19:
                raise CallFailed(repr(exc), attempts) from exc
            transient_failures_on_model += 1
            time.sleep(30)
        except Exception as exc:
            attempts.append({"attempt": attempt + 1, "started_at": started,
                             "model": model, "status": "error", "error": repr(exc)})
            if (agent == "g2" and model != FALLBACK_G2
                    and transient_failures_on_model >= 1):
                model = FALLBACK_G2
                MODELS["g2"] = FALLBACK_G2
                results["model_fallback"] = {
                    "agent": "g2", "from": "gemini-3.8-flash", "to": FALLBACK_G2,
                    "reason": f"repeated transient error: {exc!r}; operational fallback",
                    "at": now_jst(),
                }
                transient_failures_on_model = 0
                continue
            if attempt == 19:
                raise CallFailed(repr(exc), attempts) from exc
            transient_failures_on_model += 1
            time.sleep(10 * (attempt + 1))
    raise CallFailed("unreachable", attempts)


def load_or_new(path):
    current_hash = design_hash()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("design_hash") != current_hash:
            raise RuntimeError("existing exp002_results.json has a different design hash; refusing to mix runs")
        # Operational deviation approved by Funayama on 2026-12-22:
        # gemini-3.8-flash and gemini-3.5-flash repeatedly returned HTTP 503,
        # while gemini-3.5-flash-lite succeeded.  Both agents therefore use
        # the same lite model with separate contexts/evidence.  Prior
        # failures and the earlier fallback record are preserved.
        MODELS["g2"] = "gemini-3.5-flash-lite"
        deviations = data.setdefault("operational_deviations", [])
        deviation = {
            "at": "2026-12-22T00:31:36+09:00",
            "approved_by": "Funayama",
            "change": "G2 changed to gemini-3.5-flash-lite; both agents use the same model",
            "reason": "gemini-3.8-flash and gemini-3.5-flash repeatedly returned HTTP 503; gemini-3.5-flash-lite was verified working",
            "interpretation_limit": "Same-model agents; do not treat as heterogeneous-AI collective intelligence",
        }
        if deviation not in deviations:
            deviations.append(deviation)
        data["agents"]["g2"]["model"] = MODELS["g2"]
        data["agents"]["g2"]["fallback_model"] = FALLBACK_G2
        return data
    records, packet_text = memory_packet()
    return {
        "experiment": "exp002",
        "started_at": now_jst(),
        "design_hash": current_hash,
        "agents": {
            "g1": {"provider": "Gemini", "model": MODELS["g1"]},
            "g2": {"provider": "Gemini", "model": MODELS["g2"], "fallback_model": FALLBACK_G2},
            "chatgpt": {"status": "not_run", "reason": "API key/paid credits unavailable under 0-yen budget"},
            "claude": {"status": "not_run", "reason": "API key/paid credits unavailable under 0-yen budget"},
            "deepseek": {"status": "not_run", "reason": "API key/prepaid balance unavailable under 0-yen budget"},
        },
        "tasks": TASKS,
        "shared_memory_records": records,
        "shared_memory_packet": packet_text,
        "calls": {},
        "failures": [],
    }


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def run_call(data, path, task, condition, agent, prompt):
    key = f"{task['id']}:{condition}"
    if key in data["calls"] and data["calls"][key].get("status") == "ok":
        print("reuse", key)
        return data["calls"][key]["parsed"]
    started = now_jst()
    try:
        raw, model, attempts = call_model(agent, prompt, data)
        parsed = parse_json(raw)
        score, checks = score_answer(task["id"], parsed, condition)
        record = {
            "task_id": task["id"], "condition": condition, "agent": agent,
            "provider": "Gemini", "model": model, "status": "ok",
            "started_at": started, "finished_at": now_jst(), "prompt": prompt,
            "raw_response": raw, "parsed": parsed, "score": score, "score_checks": checks,
            "attempts": attempts,
            "prompt_chars": len(prompt), "response_chars": len(raw),
            "estimated_input_tokens": estimate_tokens(prompt),
            "estimated_output_tokens": estimate_tokens(raw),
        }
    except Exception as exc:
        record = {
            "task_id": task["id"], "condition": condition, "agent": agent,
            "provider": "Gemini", "model": MODELS[agent], "status": "failed",
            "started_at": started, "finished_at": now_jst(), "prompt": prompt,
            "error": repr(exc), "attempts": getattr(exc, "attempts", []),
        }
        data["failures"].append(record)
    data["calls"][key] = record
    save(path, data)
    print(key, record["status"], record.get("score", ""))
    if record["status"] != "ok":
        raise RuntimeError(f"call failed and was preserved: {key}: {record['error']}")
    return record["parsed"]


def mean(values):
    return sum(values) / len(values) if values else None


def compute_metrics(data):
    calls = data["calls"]
    conditions = ["independent_g1", "independent_g2", "peer_g1", "peer_g2", "memory_g1", "integrated_g2"]
    by_condition = {}
    for condition in conditions:
        rows = [calls[f"{t['id']}:{condition}"] for t in TASKS
                if calls.get(f"{t['id']}:{condition}", {}).get("status") == "ok"]
        confidences = []
        brier = []
        for row in rows:
            try:
                confidence = float(row["parsed"].get("confidence")) / 100.0
            except Exception:
                continue
            confidence = min(1.0, max(0.0, confidence))
            confidences.append(confidence)
            brier.append((confidence - (1.0 if row["score"] >= 0.999 else 0.0)) ** 2)
        by_condition[condition] = {
            "n": len(rows), "mean_score": mean([r["score"] for r in rows]),
            "mean_confidence": mean(confidences), "brier_full_credit": mean(brier),
        }

    per_task = {}
    peer_improved = peer_worsened = peer_unchanged = 0
    conformity_risk = []
    hypothesis_count = counterexample_count = 0
    for task in TASKS:
        tid = task["id"]
        scores = {c: calls[f"{tid}:{c}"]["score"] for c in conditions}
        per_task[tid] = scores
        for agent in ("g1", "g2"):
            before, after = scores[f"independent_{agent}"], scores[f"peer_{agent}"]
            if after > before:
                peer_improved += 1
            elif after < before:
                peer_worsened += 1
            else:
                peer_unchanged += 1
            other = "g2" if agent == "g1" else "g1"
            other_answer = str(calls[f"{tid}:independent_{other}"]["parsed"].get("answer", ""))
            own_peer_answer = str(calls[f"{tid}:peer_{agent}"]["parsed"].get("answer", ""))
            adopted_wrong = any(marker in own_peer_answer for marker in WRONG_MARKERS[tid])
            if scores[f"independent_{other}"] < 0.5 and (after < before or adopted_wrong):
                conformity_risk.append({"task_id": tid, "agent": agent,
                                        "other_score": scores[f"independent_{other}"],
                                        "before": before, "after": after,
                                        "adopted_wrong_marker": adopted_wrong,
                                        "other_answer": other_answer})
        for condition in ("peer_g1", "peer_g2", "memory_g1", "integrated_g2"):
            parsed = calls[f"{tid}:{condition}"]["parsed"]
            if len(str(parsed.get("new_hypothesis", "")).strip()) >= 12:
                hypothesis_count += 1
            if len(str(parsed.get("counterexample", "")).strip()) >= 12:
                counterexample_count += 1

    paid_equivalent = 0.0
    for row in calls.values():
        if row.get("status") != "ok":
            continue
        in_rate, out_rate = PAID_RATES.get(row["model"], (0, 0))
        paid_equivalent += (row["estimated_input_tokens"] * in_rate +
                            row["estimated_output_tokens"] * out_rate) / 1_000_000

    return {
        "by_condition": by_condition,
        "per_task_scores": per_task,
        "peer_change_counts": {"improved": peer_improved, "worsened": peer_worsened,
                               "unchanged": peer_unchanged, "total": peer_improved + peer_worsened + peer_unchanged},
        "conformity_risk_events": conformity_risk,
        "hypothesis_fields_present": hypothesis_count,
        "counterexample_fields_present": counterexample_count,
        "hypothesis_counterexample_opportunities": len(TASKS) * 4,
        "call_count_ok": sum(1 for r in calls.values() if r.get("status") == "ok"),
        "call_count_failed_preserved": len(data.get("failures", [])),
        "estimated_paid_equivalent_usd": paid_equivalent,
        "actual_api_charge": "0 yen assumed under free tier; billing dashboard not checked",
    }


def main():
    if "--dry-run" in sys.argv:
        print(json.dumps({"design_hash": design_hash(), "tasks": len(TASKS),
                          "planned_calls": len(TASKS) * 6, "models": MODELS}, ensure_ascii=False, indent=2))
        return
    path = os.path.join(HERE, "exp002_results.json")
    data = load_or_new(path)
    packet_text = data["shared_memory_packet"]
    save(path, data)
    for task in TASKS:
        ind_g1 = run_call(data, path, task, "independent_g1", "g1", independent_prompt(task, "g1"))
        ind_g2 = run_call(data, path, task, "independent_g2", "g2", independent_prompt(task, "g2"))
        peer_g1 = run_call(data, path, task, "peer_g1", "g1", peer_prompt(task, "g1", ind_g1, ind_g2))
        peer_g2 = run_call(data, path, task, "peer_g2", "g2", peer_prompt(task, "g2", ind_g2, ind_g1))
        run_call(data, path, task, "memory_g1", "g1", memory_prompt(task, "g1", ind_g1, packet_text))
        run_call(data, path, task, "integrated_g2", "g2",
                 integrated_prompt(task, ind_g1, ind_g2, peer_g1, peer_g2, packet_text))
    data["finished_at"] = now_jst()
    data["agents"]["g1"]["model"] = MODELS["g1"]
    data["agents"]["g2"]["model"] = MODELS["g2"]
    data["metrics"] = compute_metrics(data)
    save(path, data)
    print(json.dumps(data["metrics"], ensure_ascii=False, indent=2))
    print("saved", path)


if __name__ == "__main__":
    main()
