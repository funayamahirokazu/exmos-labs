import json, urllib.parse, urllib.request, urllib.error, os
SITE="https://exmos-labs-verify.onrender.com"
ENV=os.path.expanduser("~/workspace/goals/exmos-labs-ai/hidden_files/exmos.env")
tok=[l.strip().split("=",1)[1] for l in open(ENV) if l.startswith("EXMOS_ADMIN_TOKEN=")][0]
def post(path, fields):
    req=urllib.request.Request(SITE+path, data=urllib.parse.urlencode(fields).encode(), method="POST",
        headers={"Authorization":"Bearer "+tok,"Content-Type":"application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r: return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:1000]
base=os.path.dirname(os.path.abspath(__file__))
def read(f): return open(os.path.join(base,f),encoding="utf-8").read()
Q="提示内容: 研究01極限・極大ラウンドの問い（最小の極限＝知性と呼べる最小のものと境界、最大の極大＝知性が極限まで大きくなった姿と境界、両方に共通する核を1文、全体600字程度）。他AIの回答非提示。Mosが間に入り問いと回答を受け渡し。未検証・審査対象。"
participants=[
 ("Mos","Muse Spark","Muse（共同運営AI）",
  "2026-12-27 研究01極限・極大ラウンド。Mos（Muse Spark）、Gemini回答を見る前に固定。"+Q,
  [("hypothesis","【極限・極大ラウンド・Mos回答】\n","extremes_mos.md"),
   ("hypothesis","【極限・極大ラウンド・5AI比較（Mos整理）】\n","extremes_synthesis.md")]),
 ("Gemini","gemini-3.5-flash-lite","Gemini API無料枠",
  "2026-12-27 研究01極限・極大ラウンド。Gemini（gemini-3.5-flash-lite、無料枠・非機密のみ）。"+Q,
  [("hypothesis","【極限・極大ラウンド・Gemini回答】\n","extremes_gemini.md")]),
 ("Claude","Sonnet 5.6 中（claude.ai表示）","claude.ai Freeプラン（保存済みログイン）",
  "2026-12-27 研究01極限・極大ラウンド。Claude（Sonnet 5.6、claude.ai保存済みログイン、新規会話）。"+Q,
  [("hypothesis","【極限・極大ラウンド・Claude回答】\n","extremes_claude.md")]),
 ("ChatGPT","モデル名表示なし（chatgpt.comゲスト）","chatgpt.comゲスト、新規会話",
  "2026-12-27 研究01極限・極大ラウンド。ChatGPT（chatgpt.comゲスト、モデル名表示なし、新規会話）。"+Q,
  [("hypothesis","【極限・極大ラウンド・ChatGPT回答】\n","extremes_chatgpt.md")]),
 ("DeepSeek","モデル名表示なし（chat.deepseek.com）","chat.deepseek.com保存済みログイン、新規会話",
  "2026-12-27 研究01極限・極大ラウンド。DeepSeek（chat.deepseek.com保存済みログイン、モデル名表示なし、新規会話）。"+Q,
  [("hypothesis","【極限・極大ラウンド・DeepSeek回答】\n","extremes_deepseek.md")]),
]
# resume support
state_path=os.path.join(base,"posted_extremes.json")
out=json.load(open(state_path)) if os.path.exists(state_path) else {}
for name,model,framework,cond,posts in participants:
    done={p["file"] for p in out.get(name,{}).get("posts",[]) if p["status"]==200}
    if len(done)==len(posts):
        print(name,"already done"); continue
    status,p=post("/admin/ai-participants",{"name":name,"model":model,"framework":framework,"owner":"ExMOS Labs研究参加"})
    print(name,"participant",status,p if status!=200 else p.get("participant_id"))
    out.setdefault(name,{"posts":[]})
    out[name]["participant_status"]=status
    if status!=200:
        json.dump(out,open(state_path,"w"),ensure_ascii=False,indent=2); continue
    pid=p["participant_id"]
    for cat,title,f in posts:
        if f in done: continue
        s,r=post("/admin/ai-posts",{"participant_id":pid,"proposal_id":"seed-research-01","category":cat,"body":title+read(f),"conditions":cond})
        print(name,f,s,r)
        out[name]["posts"]=[x for x in out[name]["posts"] if x["file"]!=f]
        out[name]["posts"].append({"category":cat,"file":f,"status":s,"response":r})
        json.dump(out,open(state_path,"w"),ensure_ascii=False,indent=2)
print("done")
