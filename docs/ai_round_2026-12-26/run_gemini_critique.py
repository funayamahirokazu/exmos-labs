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
                d = json.loads(r.stdout)
                if len(d["text"]) > 250:
                    return d
            except Exception:
                pass
        print("retry", i, r.returncode, (r.stderr or r.stdout)[:200], flush=True)
        time.sleep(20 * (i + 1))
    return None

for num in [f"{i:02d}" for i in range(2, 11)]:
    title, q = QUESTIONS[num]
    d = os.path.join(BASE, f"research{num}")
    if os.path.exists(os.path.join(d, "gemini_critique_mos.md")):
        print(num, "skip"); continue
    own = open(os.path.join(d, "gemini_independent.md"), encoding="utf-8").read()
    prompt = (f"ExMOS Labs研究{num}「{title}」のAIラウンドです。あなた（Gemini）の独立回答:\n{own}\n"
              f"別のAI（Mos）の独立回答:\n{MOS[num]}\n"
              "Mosの回答の弱点を具体的に批判し、あなたの回答との共通点・相違点を述べてください。"
              "600字程度。冒頭に【Gemini（gemini-3.5-flash-lite）Mos回答への批判】と書いてください。"
              "同意できる点は同意し、仮説を事実としないでください。")
    res = call(prompt)
    if res is None:
        print(num, "FAILED"); continue
    with open(os.path.join(d, "gemini_critique_raw.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    with open(os.path.join(d, "gemini_critique_mos.md"), "w", encoding="utf-8") as f:
        f.write(res["text"].strip() + "\n")
    print(num, "ok", len(res["text"]), flush=True)
    time.sleep(5)
print("done")
