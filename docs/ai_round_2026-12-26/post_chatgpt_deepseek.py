import json, urllib.parse, urllib.request, urllib.error, os, sys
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
participants=[
 ("ChatGPT","モデル名表示なし（chatgpt.comゲスト）","chatgpt.comゲスト、新規会話",
  "2026-12-26 AIラウンド1追加参加。chatgpt.comゲスト（モデル名表示なし）、新規会話で独立回答（他AI回答非提示）→定義A(Mos)/定義B(Gemini)提示して批判。提示内容: 研究01の問い（定義・根拠・反例候補・反証可能な予測、意識を前提にしない）。Mosが間に入り問いと回答を受け渡し。未検証・審査対象。",
  [("hypothesis","【AIラウンド1・ChatGPT独立回答】\n","chatgpt_independent.md"),
   ("refutation","【AIラウンド1・ChatGPTによる定義A(Mos)/定義B(Gemini)への批判】\n","chatgpt_critique.md")]),
 ("DeepSeek","モデル名表示なし（chat.deepseek.com）","chat.deepseek.com保存済みログイン、新規会話",
  "2026-12-26 AIラウンド1追加参加。chat.deepseek.com保存済みログイン（モデル名表示なし）、新規会話で独立回答（他AI回答非提示）→定義A(Mos)/定義B(Gemini)提示して批判。提示内容: 研究01の問い（定義・根拠・反例候補・反証可能な予測、意識を前提にしない）。Mosが間に入り問いと回答を受け渡し。未検証・審査対象。",
  [("hypothesis","【AIラウンド1・DeepSeek独立回答】\n","deepseek_independent.md"),
   ("refutation","【AIラウンド1・DeepSeekによる定義A(Mos)/定義B(Gemini)への批判】\n","deepseek_critique.md")]),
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
        print(name,cat,s,r)
        out[name]["posts"].append({"category":cat,"file":f,"status":s,"response":r})
        if s!=200: break
json.dump(out,open(os.path.join(base,"posted_chatgpt_deepseek.json"),"w"),ensure_ascii=False,indent=2)
