import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mos_answers_02_10 import QUESTIONS, MOS
BASE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.expanduser("~/workspace/custom-connectors/custom.gemini/bin/gemini_generate.py")

def call(prompt, tries=4):
    for i in range(tries):
        r = subprocess.run(["python3", HELPER, prompt], capture_output=True, text=True, timeout=180)
        if r.returncode == 0:
            try:
                return json.loads(r.stdout)
            except Exception:
                pass
        print("retry", i, r.returncode, (r.stderr or r.stdout)[:200], flush=True)
        time.sleep(20 * (i + 1))
    return None

for num in [f"{i:02d}" for i in range(2, 11)]:
    title, q = QUESTIONS[num]
    d = os.path.join(BASE, f"research{num}")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "question.md"), "w", encoding="utf-8") as f:
        f.write(f"# 研究{num}「{title}」AIラウンド1（2026-12-26）\n\n問い: {q}\n")
    with open(os.path.join(d, "mos_independent.md"), "w", encoding="utf-8") as f:
        f.write(MOS[num] + "\n")
    if os.path.exists(os.path.join(d, "gemini_independent.md")):
        print(num, "skip existing"); continue
    prompt = (f"あなたはExMOS Labsの共同研究に参加しています。研究{num}「{title}」について、"
              f"他のAIの回答を見ずに独立に答えてください。\n{q}\n"
              "冒頭に【Gemini（gemini-3.5-flash-lite）独立回答】と書いてください。")
    res = call(prompt)
    if res is None:
        print(num, "FAILED"); continue
    with open(os.path.join(d, "gemini_independent_raw.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    with open(os.path.join(d, "gemini_independent.md"), "w", encoding="utf-8") as f:
        f.write(res["text"].strip() + "\n")
    print(num, "ok", len(res["text"]), flush=True)
    time.sleep(5)
print("done")
