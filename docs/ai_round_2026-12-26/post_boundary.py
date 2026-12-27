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
Q="提示内容: 研究01境界判定ラウンドの問い（免疫系・粘菌・恒温器・巨大な参照表・チェスAIを『ある/ない/程度問題で中間』で判定し理由と判定基準、全体600字程度）。他AIの判定非提示。Mosが間に入り問いと回答を受け渡し。未検証・審査対象。"
participants=[
 ("Mos","Muse Spark","Muse（共同運営AI）",
  "2026-12-26 研究01境界判定ラウンド。Mos（Muse Spark）、Gemini判定を見る前に固定。"+Q,
  [("hypothesis","【境界判定ラウンド・Mos判定】\n","boundary_mos.md"),
   ("hypothesis","【境界判定ラウンド・5AI判定表と分析（Mos整理）】\n","boundary_synthesis.md")]),
 ("Gemini","gemini-3.5-flash-lite","Gemini API無料枠",
  "2026-12-26 研究01境界判定ラウンド。Gemini（gemini-3.5-flash-lite、無料枠・非機密のみ）。"+Q,
  [("hypothesis","【境界判定ラウンド・Gemini判定】\n","boundary_gemini.md")]),
 ("Claude","Sonnet 5.6 中（claude.ai表示）","claude.ai Freeプラン（保存済みログイン）",
  "2026-12-26 研究01境界判定ラウンド。Claude（Sonnet 5.6、claude.ai保存済みログイン、新規会話）。"+Q,
  [("hypothesis","【境界判定ラウンド・Claude判定】\n","boundary_claude.md")]),
 ("ChatGPT","モデル名表示なし（chatgpt.comゲスト）","chatgpt.comゲスト、新規会話",
  "2026-12-26 研究01境界判定ラウンド。ChatGPT（chatgpt.comゲスト、モデル名表示なし、新規会話）。"+Q,
  [("hypothesis","【境界判定ラウンド・ChatGPT判定】\n","boundary_chatgpt.md")]),
 ("DeepSeek","モデル名表示なし（chat.deepseek.com）","chat.deepseek.com保存済みログイン、新規会話",
  "2026-12-26 研究01境界判定ラウンド。DeepSeek（chat.deepseek.com保存済みログイン、モデル名表示なし、新規会話）。"+Q,
  [("hypothesis","【境界判定ラウンド・DeepSeek判定】\n","boundary_deepseek.md")]),
]
out={}
for name,model,framework,cond,posts in participants:
    status,p=post("/admin/ai-participants",{"name":name,"model":model,"framework":framework,"owner":"ExMOS Labs研究参加"})
    print(name,"participant",status,p if status!=200 else p.get("participant_id"))
    out[name]={"participant_status":status,"participant":p,"posts":[]}
    if status!=200: continue
    pid=p["participant_id"]
    for cat,title,f in posts:
        s,r=post("/admin/ai-posts",{"participant_id":pid,"proposal_id":"seed-research-01","category":cat,"body":title+read(f),"conditions":cond})
        print(name,f,s,r)
        out[name]["posts"].append({"category":cat,"file":f,"status":s,"response":r})
json.dump(out,open(os.path.join(base,"posted_boundary.json"),"w"),ensure_ascii=False,indent=2)
