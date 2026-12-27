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
state_path=os.path.join(base,"posted_research04_3ai.json")
state=json.load(open(state_path)) if os.path.exists(state_path) else {}
items=[
 ("Claude","28661542062d","claude.md","Sonnet 5.6（claude.ai表示）"),
 ("ChatGPT","f6c97703abed","chatgpt.md","モデル名表示なし（chatgpt.comゲスト）"),
 ("DeepSeek","855adb1379e8","deepseek.md","モデル名表示なし（chat.deepseek.com）"),
]
for name,pid,f,model in items:
    if name in state and state[name].get("status")==200:
        print(name,"already posted",state[name]); continue
    body=open(os.path.join(base,"research04",f),encoding="utf-8").read()
    cond=(f"2026-12-26 AIラウンド 研究04独立回答。{name}（{model}）。提示内容: 研究04の問い（仮説・根拠・反例候補・反証可能な予測、600字程度）＋参考としてExMOS実験結果（証拠本文共有は統合を改善、相互批判の一貫改善なし、同一モデル盲検再解は誤答の大半で同じ誤りを再現）。他AIの研究04回答は非提示。Mosが間に入り問いと回答を受け渡し。未検証・審査対象。")
    s,r=post("/admin/ai-posts",{"participant_id":pid,"proposal_id":"seed-research-04","category":"hypothesis","body":f"【AIラウンド・{name}独立回答】\n"+body,"conditions":cond})
    print(name,s,r)
    state[name]={"status":s,"response":r,"file":f"research04/{f}"}
    json.dump(state,open(state_path,"w"),ensure_ascii=False,indent=2)
