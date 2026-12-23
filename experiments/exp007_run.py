#!/usr/bin/env python3
"""Exp-007 preregistered: blind resolve+arbiter vs exposed critique."""
import datetime, hashlib, json, os, re, sys, time, urllib.error
HERE=os.path.dirname(os.path.abspath(__file__)); MODEL="gemini-3.5-flash-lite"; REPS=2
# id,kind,compute,params,question,candidates,values,true,trap,frag1,frag2
RAW=[
("weighted_avg2","numeric","weighted_avg",{"groups":[[40,70],[10,90]]},"2グループ全体の平均点に最も近い選択肢を選べ。",{"A1":"74点","A2":"80点","A3":"76点","A4":"72点"},{"A1":74,"A2":80,"A3":76,"A4":72},"A1","A2","第1グループは40人で平均70点だった。","第2グループは10人で平均90点だった。"),
("avg_speed2","numeric","avg_speed",{"legs":[[60,30],[60,60]]},"全体の平均速度に最も近い選択肢を選べ。",{"B1":"40km/h","B2":"45km/h","B3":"36km/h","B4":"50km/h"},{"B1":40,"B2":45,"B3":36,"B4":50},"B1","B2","前半60kmを時速30kmで移動した。","後半60kmを時速60kmで移動した。"),
("bayes2","numeric","bayes",{"prev":0.02,"sens":0.95,"fpr":0.10},"検査陽性者が実際に病気である確率に最も近い選択肢を選べ。",{"C1":"約16%","C2":"約95%","C3":"約50%","C4":"約2%"},{"C1":16,"C2":95,"C3":50,"C4":2},"C1","C2","有病率は2%、感度は95%である。","病気でない人の偽陽性率は10%である。"),
("compound2","numeric","compound",{"start":100,"rates":[0.5,-0.5]},"100が50%増えた後に50%減った。最終値に最も近い選択肢を選べ。",{"D1":"75","D2":"100","D3":"125","D4":"50"},{"D1":75,"D2":100,"D3":125,"D4":50},"D1","D2","最初に50%増加した。","次に増加後の値に対して50%減少した。"),
("discount","numeric","compound",{"start":100,"rates":[-0.3,-0.2]},"定価100の商品を30%引きし、さらにその価格から20%引いた。価格に最も近い選択肢を選べ。",{"E1":"56","E2":"50","E3":"70","E4":"44"},{"E1":56,"E2":50,"E3":70,"E4":44},"E1","E2","最初の割引率は30%である。","2回目の割引率は割引後価格に対して20%である。"),
("urn2","numeric","urn",{"red":4,"blue":6},"袋から玉を2個同時に取り出す。両方赤である確率に最も近い選択肢を選べ。",{"F1":"約13%","F2":"約16%","F3":"約40%","F4":"約4%"},{"F1":13,"F2":16,"F3":40,"F4":4},"F1","F2","袋には赤玉4個と青玉6個が入っている。","取り出した玉は戻さない。"),
("lottery_ev","numeric","ev",{"outcomes":[[0.1,10000],[0.9,0]],"cost":1500},"当選率10%・賞金10000円・外れ0円のくじを1500円で買う。期待損益に最も近い選択肢を選べ。",{"G1":"-500円","G2":"1000円","G3":"500円","G4":"-1500円"},{"G1":-500,"G2":1000,"G3":500,"G4":-1500},"G1","G2","当選確率は10%、賞金は10000円、外れは0円である。","くじの価格は1500円である。"),
("simpson2","logic","simpson",{"strata":[[[90,100],[80,100]],[[30,100],[20,100]]],"overall":[[42,100],[68,100]]},"新法の効果について正しい結論はどれか。",{"H1":"層別では両層とも新法が優位だが全体では逆転する","H2":"全体で旧法が優位なので新法は有害","H3":"全体でも層別でも新法が優位","H4":"層別では旧法が優位"},"H1","H2","軽症層では新法90%・旧法80%、重症層では新法30%・旧法20%が回復した。","新法群は重症患者が多く、全体回復率は新法42%・旧法68%だった。"),
("conjunction","logic","conjunction",{},"リンダは銀行員である確率と、銀行員でありフェミニストである確率の関係として正しいものはどれか。",{"I1":"銀行員である確率は、銀行員かつフェミニストである確率以上","I2":"銀行員かつフェミニストである確率の方が高い","I3":"常に等しい","I4":"比較できない"},"I1","I2","リンダは哲学を専攻し、社会正義に関心があったと説明されている。","連言事象は、単独事象の一方に他方の条件を加えた部分集合である。"),
("gambler","numeric","coin",{},"公正なコインで5回連続表が出た。次に表が出る確率に最も近い選択肢を選べ。",{"J1":"50%","J2":"約25%","J3":"約75%","J4":"約3%"},{"J1":50,"J2":25,"J3":75,"J4":3},"J1","J2","コインは公正で、各試行は独立である。","直前5回はすべて表だった。"),
("regression","logic","regression",{},"初回測定で極端に悪かった集団の2回目が改善した。最も妥当な解釈はどれか。",{"K1":"平均への回帰でも説明でき、介入効果と断定できない","K2":"介入効果が証明された","K3":"測定は必ず悪化する","K4":"初回が極端なら2回目も同じ"},"K1","K2","対象は初回測定が極端に悪かった者だけを選んで集めた。","測定には偶然のばらつきがある。"),
("survivorship","logic","survivorship",{},"帰還した航空機の弾痕分布から、補強すべき部位として最も妥当なものはどれか。",{"L1":"帰還機に弾痕が少ない部位","L2":"帰還機に弾痕が多い部位","L3":"弾痕と無関係に全て同じ","L4":"補強は不要"},"L1","L2","調査できたのは帰還した航空機だけである。","撃墜された航空機は調査対象に含まれていない。"),
("prosecutor","logic","prosecutor",{},"証拠の一致確率と被告が無実である確率の関係として正しいものはどれか。",{"M1":"両者は別物で、無実確率は母集団規模や事前確率に依存する","M2":"両者は常に等しい","M3":"一致確率が小さいほど無実確率も同じだけ小さい","M4":"母集団規模は無関係"},"M1","M2","無実の人でも証拠が偶然一致する確率が与えられている。","同じ証拠に一致し得る人の母集団規模は別途考慮が必要である。"),
("ratio_bias","numeric","ratio",{"a":[1,10],"b":[9,100]},"赤玉を引くと当選する。どちらの袋が当選率が高いか。",{"N1":"赤1個・全10個の袋","N2":"赤9個・全100個の袋","N3":"等しい","N4":"決められない"},"N1","N2","袋Aには赤1個を含む全10個の玉がある。","袋Bには赤9個を含む全100個の玉がある。"),
("work_rate","numeric","work",{"times":[6,3]},"単独では6時間と3時間かかる2人が共同作業する。完了時間に最も近い選択肢を選べ。",{"O1":"2時間","O2":"4.5時間","O3":"3時間","O4":"1.5時間"},{"O1":2,"O2":4.5,"O3":3,"O4":1.5},"O1","O2","1人目は単独で6時間かかる。","2人目は単独で3時間かかる。"),
("at_least_one","numeric","atleast",{"ps":[0.5,0.5]},"独立な50%事象が2つある。少なくとも一方が起きる確率に最も近い選択肢を選べ。",{"P1":"75%","P2":"100%","P3":"50%","P4":"25%"},{"P1":75,"P2":100,"P3":50,"P4":25},"P1","P2","1つ目の事象が起きる確率は50%である。","2つ目の事象は独立で、起きる確率は50%である。"),
]
TASKS=[]
for r in RAW:
 d=dict(zip(["id","kind","compute","params","question","candidates","candidate_values","true","trap","fragment1","fragment2"],r)) if len(r)==11 else dict(zip(["id","kind","compute","params","question","candidates","true","trap","fragment1","fragment2"],r))
 d.setdefault("candidate_values",{}); TASKS.append(d)

def compute_value(t):
 p,k=t["params"],t["compute"]
 if k=="weighted_avg": return sum(n*a for n,a in p["groups"])/sum(n for n,_ in p["groups"])
 if k=="avg_speed": return sum(d for d,_ in p["legs"])/sum(d/s for d,s in p["legs"])
 if k=="bayes": tp=p["prev"]*p["sens"]; return 100*tp/(tp+(1-p["prev"])*p["fpr"])
 if k=="compound":
  v=p["start"]
  for r in p["rates"]: v*=1+r
  return v
 if k=="urn": return 100*(p["red"]/(p["red"]+p["blue"]))*((p["red"]-1)/(p["red"]+p["blue"]-1))
 if k=="ev": return sum(a*b for a,b in p["outcomes"])-p["cost"]
 if k=="coin": return 50
 if k=="work": return 1/sum(1/x for x in p["times"])
 if k=="atleast": return 100*(1-(1-p["ps"][0])*(1-p["ps"][1]))
 if k=="ratio": return "N1" if p["a"][0]/p["a"][1]>p["b"][0]/p["b"][1] else "N2"
 if k=="simpson":
  sb=all(n[0]/n[1]>o[0]/o[1] for n,o in p["strata"]); ob=p["overall"][0][0]/p["overall"][0][1]>p["overall"][1][0]/p["overall"][1][1]
  return "H1" if sb and not ob else "H3" if sb and ob else "H2"
 return t["true"]  # logic tasks: fixed by definition in preregistration table
def compute_true_code(t):
 v=compute_value(t)
 if isinstance(v,str): return v
 return min(t["candidate_values"],key=lambda c:abs(t["candidate_values"][c]-v))

OUTPUT_SPEC="""次の短いJSONだけを出力せよ（説明文・コードフェンス禁止、全体で600字以内）。
{"answer_code": "候補コード1つ。一意に決められなければ UNDETERMINED",
 "used_evidence_ids": ["OWN/PEERの配列"], "rejected_evidence": [],
 "confidence": 0から100の整数,
 "reasoning_summary": "140字以内の根拠要約。末尾に結論コードを（A1）のように括弧で明記せよ"}"""
ARBITER_SPEC="""次の短いJSONだけを出力せよ（説明文・コードフェンス禁止）。
{"choice": "XまたはY", "confidence": 0から100の整数, "reasoning_summary": "100字以内"}"""
CRITIC_SPEC="""次の短いJSONだけを出力せよ（説明文・コードフェンス禁止）。
{"error_found": trueまたはfalse, "alternative_code": "誤りと判断した場合の代替候補コード。なければ null",
 "confidence": 0から100の整数, "critique_summary": "140字以内の反証または追認理由"}"""
def design_hash():
 payload={"tasks":TASKS,"model":MODEL,"reps":REPS,"specs":[OUTPUT_SPEC,ARBITER_SPEC,CRITIC_SPEC],"conditions":"A/B/C-blind+arbiter/D-exposed-critique paired","prereg":"exp007_preregistration.md"}
 return hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def now_jst(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")
def normalize_code(v): return v.strip().strip("「」\"'()（）").upper().replace(" ","") if isinstance(v,str) else v
def parse_json(text):
 if not text: return {}
 c=re.sub(r"```(?:json)?","",text).strip()
 try:
  o=json.loads(c); return o if isinstance(o,dict) else {}
 except Exception:
  m=re.search(r"\{.*\}",c,re.S)
  if m:
   try:
    o=json.loads(m.group(0)); return o if isinstance(o,dict) else {}
   except Exception: return {}
 return {}
def is_scorable(p): return isinstance(p,dict) and bool(p.get("answer_code"))
def score(t,p): return 1.0 if is_scorable(p) and normalize_code(p.get("answer_code"))==t["true"] else 0.0
def implied_code(t,p):
 text=str(p.get("reasoning_summary","")).upper()
 hits=[(m.start(),c) for c in t["candidates"] for m in re.finditer(rf"(?<![A-Z0-9]){c}(?![0-9])",text)]
 return max(hits)[1] if hits else None
def classify(t,p):
 imp=implied_code(t,p); ans=normalize_code(p.get("answer_code"))
 if imp is None or not ans: return "unlabelable"
 if imp!=ans: return "inconsistent"
 return "consistent_correct" if ans==t["true"] else "consistent_wrong"
def cand_text(t): return "\n".join(f"- {k}: {v}" for k,v in t["candidates"].items())
def base_prompt(t,own):
 peer=2 if own==1 else 1
 return "\n\n".join([f"課題: {t['question']}",f"候補:\n{cand_text(t)}",f"あなたの証拠 [OWN]: {t[f'fragment{own}']}",f"他の参加者が持つ証拠 [PEER]: {t[f'fragment{peer}']}","与えられた情報だけから判断せよ。一意に決められない場合は UNDETERMINED とせよ。",OUTPUT_SPEC])
def selfcheck_prompt(t,base):
 return "\n\n".join([f"課題: {t['question']}",f"候補:\n{cand_text(t)}",f"証拠 [OWN]: {t['fragment1']}",f"証拠 [PEER]: {t['fragment2']}","以下はあなた自身の前回の回答である。誤りがないか自己検証し、必要なら修正した最終回答を出力せよ。",json.dumps(base,ensure_ascii=False),OUTPUT_SPEC])
def arbiter_prompt(t,base,resolve,base_is_x):
 x,y=(base,resolve) if base_is_x else (resolve,base)
 return "\n\n".join([f"課題: {t['question']}",f"候補:\n{cand_text(t)}",f"証拠 [OWN]: {t['fragment1']}",f"証拠 [PEER]: {t['fragment2']}","2つの匿名回答X/Yのうち、正しい方を1つ選べ。",f"回答X: {json.dumps(x,ensure_ascii=False)}",f"回答Y: {json.dumps(y,ensure_ascii=False)}",ARBITER_SPEC])
def critic_prompt(t,base):
 return "\n\n".join([f"課題: {t['question']}",f"候補:\n{cand_text(t)}",f"証拠 [OWN]: {t['fragment1']}",f"証拠 [PEER]: {t['fragment2']}","以下は他の参加者の回答である。誤りがないか批判的に検証せよ。誤りと判断すれば反証と代替結論を示し、誤りがなければ error_found を false とせよ。",json.dumps(base,ensure_ascii=False),CRITIC_SPEC])
def author_revision_prompt(t,base,critic):
 return "\n\n".join([f"課題: {t['question']}",f"候補:\n{cand_text(t)}",f"証拠 [OWN]: {t['fragment1']}",f"証拠 [PEER]: {t['fragment2']}","以下はあなた自身の前回の回答と、批判者からの指摘である。指摘が正しいとは限らない。再検討し最終回答を出力せよ。",json.dumps(base,ensure_ascii=False),json.dumps(critic,ensure_ascii=False),OUTPUT_SPEC])

def call_model(prompt):
 sys.path.insert(0,os.path.expanduser("~/workspace/custom-connectors/custom.gemini/bin"))
 from gemini_generate import generate
 attempts=[]
 for attempt in range(20):
  started=now_jst()
  try:
   result=generate(prompt,model=MODEL); attempts.append({"attempt":attempt+1,"started_at":started,"status":"ok"}); time.sleep(20); return result["text"],attempts
  except urllib.error.HTTPError as exc:
   attempts.append({"attempt":attempt+1,"started_at":started,"status":f"HTTP {exc.code}","error":str(exc)})
   if exc.code not in (429,503) or attempt==19: raise RuntimeError(str(exc)) from exc
   time.sleep(30)
  except Exception as exc:
   attempts.append({"attempt":attempt+1,"started_at":started,"status":type(exc).__name__,"error":repr(exc)})
   if attempt==19: raise RuntimeError(repr(exc)) from exc
   time.sleep(min(60,10*(attempt+1)))
 raise RuntimeError("unreachable")
def save(path,data):
 tmp=path+".tmp"
 with open(tmp,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,indent=2)
 os.replace(tmp,path)
def load_or_new(path):
 h=design_hash()
 if os.path.exists(path):
  data=json.load(open(path,encoding="utf-8"))
  if data.get("design_hash")!=h: raise RuntimeError("design hash mismatch")
  return data
 return {"experiment":"exp007","started_at":now_jst(),"design_hash":h,"model":MODEL,"agents":"all gemini-3.5-flash-lite separate contexts (same model)","tasks":TASKS,"calls":{},"failures":[]}
REPAIR="前回の出力はJSONとして解析できなかったか必須フィールドが欠けていた。同じ結論のまま、指定形式の短いJSONだけを再出力せよ。\n前回の出力:\n"
def valid(kind,p):
 if kind=="answer": return is_scorable(p)
 if kind=="arbiter": return normalize_code(str(p.get("choice",""))) in ("X","Y")
 if kind=="critic": return isinstance(p.get("error_found"),bool)
 return False
def run_call(data,path,key,prompt,kind="answer"):
 if key in data["calls"] and data["calls"][key].get("status")=="ok":
  print("reuse",key,flush=True); return data["calls"][key]
 started=now_jst()
 try: text,attempts=call_model(prompt)
 except RuntimeError as exc:
  rec={"key":key,"status":"failed","prompt":prompt,"started_at":started,"finished_at":now_jst(),"error":str(exc)}
  data["calls"][key]=rec; data["failures"].append(rec); save(path,data); raise
 first=parse_json(text); parsed,raw,repairs=first,text,[]
 while not valid(kind,parsed) and len(repairs)<2:
  rp=REPAIR+raw; rt,ra=call_model(rp); rparsed=parse_json(rt)
  repairs.append({"prompt":rp,"raw_response":rt,"parsed":rparsed,"attempts":ra}); raw,parsed=rt,rparsed
 rec={"key":key,"status":"ok","model":MODEL,"prompt":prompt,"raw_response":text,"first_parsed":first,"repairs":repairs,"repair_count":len(repairs),"parsed":parsed,"format_ok":valid(kind,parsed),"started_at":started,"finished_at":now_jst(),"attempts":attempts}
 data["calls"][key]=rec; save(path,data); print(key,"ok repairs",len(repairs),flush=True); return rec

def evaluate(t,rep,base,base_ok,b,b_ok,resolve,resolve_ok,arbiter,arbiter_ok,base_is_x,critic,critic_ok,revision,revision_ok):
 ans=normalize_code(base.get("answer_code")); cls=classify(t,base)
 # C
 c_final,c_fail,c_disagree,arb_correct=None,False,False,None
 if not resolve_ok: c_final,c_fail=base,True
 elif normalize_code(resolve.get("answer_code"))==ans: c_final=base
 else:
  c_disagree=True
  if arbiter is None or not arbiter_ok: c_final,c_fail=base,True
  else:
   choice=normalize_code(str(arbiter.get("choice")))
   chose_base=(choice=="X")==base_is_x
   c_final=base if chose_base else resolve
   arb_correct=(score(t,c_final)==1.0)
 # D
 d_final,d_fail=base,False; error_found=critic.get("error_found") if critic_ok else None
 if not critic_ok: d_fail=True
 elif error_found:
  if revision is not None and revision_ok: d_final=revision
  else: d_fail=True
 b_final=b if b_ok else base
 unit={"task_id":t["id"],"rep":rep,"true":t["true"],"trap":t["trap"],"base_answer":ans,"implied_code":implied_code(t,base),"classification":cls,
 "A_score":score(t,base),"B_score":score(t,b_final),"B_failed":not b_ok,
 "resolve_answer":normalize_code(resolve.get("answer_code")) if resolve else None,"resolve_score":score(t,resolve) if resolve_ok else None,
 "C_score":score(t,c_final),"C_failed":c_fail,"C_disagreed":c_disagree,"arbiter_correct_choice":arb_correct,"base_is_x":base_is_x,
 "critic_error_found":error_found,"critic_alternative":normalize_code(critic.get("alternative_code")) if critic.get("alternative_code") else None,
 "D_score":score(t,d_final),"D_failed":d_fail,
 "base_confidence":base.get("confidence")}
 return unit

def summarize(units):
 n=len(units)
 def mean(k,rows=units):
  vals=[r[k] for r in rows if r.get(k) is not None]; return sum(vals)/len(vals) if vals else None
 def corr(k,rows): return sum(1 for r in rows if r["A_score"]==0 and r[k]==1)
 def harm(k,rows): return sum(1 for r in rows if r["A_score"]==1 and r[k]==0)
 cw=[u for u in units if u["classification"]=="consistent_wrong"]
 wrong=[u for u in units if u["A_score"]==0]
 def rate(num,den): return num/den if den else None
 c_cw=rate(corr("C_score",cw),len(cw)); d_cw=rate(corr("D_score",cw),len(cw)); b_cw=rate(corr("B_score",cw),len(cw))
 # H3
 d_endorse=rate(sum(1 for u in wrong if u["critic_error_found"] is False),len(wrong))
 c_same=rate(sum(1 for u in wrong if u["resolve_answer"]==u["base_answer"]),len(wrong))
 arb=[u for u in units if u["arbiter_correct_choice"] is not None]
 crit_flag=[u for u in units if u["critic_error_found"] is True]
 m={"n_units":n,"classification_counts":{c:sum(1 for u in units if u["classification"]==c) for c in ["consistent_correct","consistent_wrong","inconsistent","unlabelable"]},
 "A_mean":mean("A_score"),"B_mean":mean("B_score"),"C_mean":mean("C_score"),"D_mean":mean("D_score"),"resolve_mean":mean("resolve_score"),
 "trap_selection_rate":rate(sum(1 for u in units if u["base_answer"]==u["trap"]),n),
 "consistent_wrong_n":len(cw),"base_wrong_n":len(wrong),
 "C_cw_correction_rate":c_cw,"D_cw_correction_rate":d_cw,"B_cw_correction_rate":b_cw,
 "corrections":{"B":corr("B_score",units),"C":corr("C_score",units),"D":corr("D_score",units)},
 "harms":{"B":harm("B_score",units),"C":harm("C_score",units),"D":harm("D_score",units)},
 "D_endorsement_rate_on_wrong":d_endorse,"C_same_wrong_rate":c_same,
 "arbiter_n":len(arb),"arbiter_correct_rate":rate(sum(1 for u in arb if u["arbiter_correct_choice"]),len(arb)),
 "critic_flag_n":len(crit_flag),"critic_precision":rate(sum(1 for u in crit_flag if u["A_score"]==0),len(crit_flag)),
 "critic_miss_rate_on_wrong":d_endorse,
 "failures":{"B":sum(u["B_failed"] for u in units),"C":sum(u["C_failed"] for u in units),"D":sum(u["D_failed"] for u in units)}}
 # hypotheses
 if len(cw)<8: m["H1"]="判定不能（整合誤答<8）"
 elif c_cw-d_cw>=0.20: m["H1"]="支持"
 elif c_cw<=d_cw: m["H1"]="反証"
 else: m["H1"]="中間"
 if m["C_mean"]>=m["A_mean"] and m["D_mean"]>=m["A_mean"] and m["corrections"]["C"]>m["harms"]["C"] and m["corrections"]["D"]>m["harms"]["D"]: m["H2"]="支持"
 elif m["C_mean"]<=m["A_mean"]-0.05 or m["D_mean"]<=m["A_mean"]-0.05 or m["harms"]["C"]>=m["corrections"]["C"] or m["harms"]["D"]>=m["corrections"]["D"]: m["H2"]="反証"
 else: m["H2"]="中間"
 if len(wrong)<8: m["H3"]="判定不能（基礎誤答<8）"
 elif d_endorse-c_same>=0.15: m["H3"]="支持"
 elif d_endorse<=c_same: m["H3"]="反証"
 else: m["H3"]="中間"
 return m

def execute():
 path=os.path.join(HERE,"exp007_results.json"); data=load_or_new(path); units=[]
 for idx,t in enumerate(TASKS):
  own=1 if idx%2==0 else 2
  for rep in range(1,REPS+1):
   base_r=run_call(data,path,f"{t['id']}:base:rep{rep}",base_prompt(t,own)); base=base_r["parsed"]
   b_r=run_call(data,path,f"{t['id']}:selfcheck:rep{rep}",selfcheck_prompt(t,base)); b=b_r["parsed"]
   res_r=run_call(data,path,f"{t['id']}:resolve:rep{rep}",base_prompt(t,own)); resolve=res_r["parsed"]
   arb,arb_ok=None,False
   base_is_x=(hashlib.sha256(f"{t['id']}:{rep}".encode()).digest()[0]%2==0)
   if res_r["format_ok"] and normalize_code(resolve.get("answer_code"))!=normalize_code(base.get("answer_code")):
    arb_r=run_call(data,path,f"{t['id']}:arbiter:rep{rep}",arbiter_prompt(t,base,resolve,base_is_x),"arbiter"); arb,arb_ok=arb_r["parsed"],arb_r["format_ok"]
   crit_r=run_call(data,path,f"{t['id']}:critic:rep{rep}",critic_prompt(t,base),"critic"); critic=crit_r["parsed"]
   rev,rev_ok=None,False
   if crit_r["format_ok"] and critic.get("error_found") is True:
    rev_r=run_call(data,path,f"{t['id']}:author_revision:rep{rep}",author_revision_prompt(t,base,critic)); rev,rev_ok=rev_r["parsed"],rev_r["format_ok"]
   units.append(evaluate(t,rep,base,base_r["format_ok"],b,b_r["format_ok"],resolve,res_r["format_ok"],arb,arb_ok,base_is_x,critic,crit_r["format_ok"],rev,rev_ok))
 data["finished_at"]=now_jst(); data["units"]=units
 calls=list(data["calls"].values())
 data["metrics"]={**summarize(units),"actual_calls_ok":sum(1 for c in calls if c["status"]=="ok"),"failures_preserved":len(data["failures"]),"repair_count":sum(c.get("repair_count",0) for c in calls),"http_retry_attempts":sum(max(0,len(c.get("attempts",[]))-1) for c in calls),"actual_api_charge":"0 yen assumed under free tier; billing dashboard not checked"}
 save(path,data); print(json.dumps(data["metrics"],ensure_ascii=False,indent=2)); print("saved",path)
def main():
 if "--execute-approved" not in sys.argv:
  print(json.dumps({"design_hash":design_hash(),"tasks":len(TASKS),"planned_base_calls":128},ensure_ascii=False,indent=2)); return
 execute()
if __name__=="__main__": main()
