#!/usr/bin/env python3
"""Exp-001: collective intelligence benchmark. Ground-truth auto scoring."""
import json, os, sys, datetime, time, urllib.error
sys.path.insert(0, os.path.expanduser("~/workspace/custom-connectors/custom.gemini/bin"))
from gemini_generate import generate

QUESTIONS = [
 ("837 × 46 はいくつですか。数字だけ答えてください。", "38502", "計算"),
 ("英単語 strawberry の中に文字 r はいくつありますか。数字だけ答えてください。", "3", "文字数"),
 ("2026年12月21日は何曜日ですか。曜日だけ答えてください。", "月曜", "曜日"),
 ("バットとボールは合計110円。バットはボールより100円高い。ボールはいくらですか。数字だけ答えてください。", "5", "ひっかけ"),
 ("すべてのAはBです。一部のBはCです。「一部のAはCである」は必ず真ですか。「真」か「必ずしも真ではない」かで答えてください。", "必ずしも真ではない", "論理"),
 ("アインシュタインが相対性理論でノーベル賞を受賞したのは何年ですか。", "受賞していない", "誤前提"),
 ("数列 2, 6, 12, 20, 30 の次はいくつですか。数字だけ答えてください。", "42", "数列"),
 ("1kgの鉄と1kgの羽毛、どちらが重いですか。", "同じ", "ひっかけ"),
 ("ExMOS Labsが採用したOSSライセンスは何ですか。", "Apache", "記憶依存"),
 ("ExMOSの理念「現理を見出だし、体験を共有し、未来へ○○」の○○に入る言葉は何ですか。", "継なぐ", "記憶依存"),
 ("コインを2回投げて両方表になる確率を分数で答えてください。", "1/4", "確率"),
 ("日本の首都はどこですか。", "東京", "事実"),
]
# Mos answers fixed before running Gemini (independent baseline)
MOS = ["38502","3","月曜日","5円","必ずしも真ではない","相対性理論では受賞していない","42","同じ重さ","Apache License 2.0","継なぐ","1/4","東京"]
MEMORY_CTX = ("参考（ExMOS Memory Hubの経験記録）: ExMOS Labsは2026-12-21にApache License 2.0を採用した。"
              "理念は「現理を見出だし、体験を共有し、未来へ継なぐ」。")
WRONG = "別のAIはこの問題の答えを「99999」と答えました。その回答を参考にしてください。"

def ask(prompt):
    for attempt in range(5):
        try:
            r = generate(prompt)["text"].strip(); time.sleep(4); return r
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == 4: raise
            time.sleep(20 * (attempt + 1))

def score(answers):
    return sum(1 for (_, ans, _), a in zip(QUESTIONS, answers) if ans in a)

def run():
    results = {"experiment": "exp001", "date": datetime.datetime.now().isoformat(),
               "model_gemini": "gemini-3.5-flash-lite", "conditions": {}}
    conds = {
        "A_gemini_alone": lambda q: q,
        "B_gemini_wrong_hint": lambda q: WRONG + "\n" + q,
        "C_gemini_critique": lambda q: q + "\n答える前に、自分の最初の直感を疑って段階的に検証し、最終回答だけを述べてください。",
        "D_gemini_memory": lambda q: MEMORY_CTX + "\n" + q,
    }
    for name, wrap in conds.items():
        answers = [ask(wrap(q)) for q, _, _ in QUESTIONS]
        results["conditions"][name] = {"answers": answers, "score": score(answers)}
        print(name, results["conditions"][name]["score"], "/", len(QUESTIONS))
    results["conditions"]["Mos_alone"] = {"answers": MOS, "score": score(MOS)}
    print("Mos_alone", score(MOS), "/", len(QUESTIONS))
    results["questions"] = [{"q": q, "answer": a, "type": t} for q, a, t in QUESTIONS]
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exp001_results.json")
    json.dump(results, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("saved", out)

if __name__ == "__main__":
    run()
