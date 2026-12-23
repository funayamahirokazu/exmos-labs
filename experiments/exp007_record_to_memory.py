#!/usr/bin/env python3
"""Register Exp-007 into Memory Hub, linked to Exp-006. Idempotent by title."""
import json, os, sys, time
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT,"memory_hub"))
from memory_hub import DB_DEFAULT, add_memory, connect, link_memories, search_memories
TITLES={"report":("report","集合知実験Exp-007結果"),"hypothesis":("knowledge","Exp-007から得た集合知の作業仮説"),"refutation":("refutation","Exp-007の反証・限界・未解決問題"),"experience":("experience","Exp-007実施過程と再現条件")}
def find(title):
 for m in search_memories(DB_DEFAULT,title,limit=50):
  if m["title"]==title: return m["id"]
def ensure(key,body,evidence,conf):
 type_,title=TITLES[key]; ex=find(title)
 if ex: return ex,False
 for a in range(5):
  try: return add_memory(DB_DEFAULT,type_,title,body,author="rnd",source="experiments/exp007_results.json; experiments/exp007_report.md",evidence=evidence,tags=["exp007","collective-intelligence"],confidence=conf),True
  except Exception:
   if a==4: raise
   time.sleep(2*(a+1))
def link(f,t,r):
 con=connect(DB_DEFAULT); row=con.execute("SELECT id FROM links WHERE from_id=? AND to_id=? AND relation=?",(f,t,r)).fetchone(); con.close()
 return (row[0],False) if row else (link_memories(DB_DEFAULT,f,t,r,actor="knowledge"),True)
def main():
 data=json.load(open(os.path.join(HERE,"exp007_results.json"),encoding="utf-8")); m=data["metrics"]
 bodies={
 "report":f"実験ID: Exp-007\n実施: {data['started_at']}〜{data['finished_at']}（舩山承認2026-12-24 01:04 JST、無料範囲）\n全てgemini-3.5-flash-lite同一モデル別コンテキスト。16課題×2反復=32件、成功{m['actual_calls_ok']}コール、失敗{m['failures_preserved']}、形式修復{m['repair_count']}、HTTP再試行{m['http_retry_attempts']}。\nA基礎{m['A_mean']:.3f}(24/32), B自己検証{m['B_mean']:.3f}(30/32,修正7改悪1), C盲検再解+裁定{m['C_mean']:.3f}(25/32,修正1改悪0), D露出批判+修正{m['D_mean']:.3f}(29/32,修正5改悪0), 再解単独{m['resolve_mean']:.3f}。分類: 整合正答22・整合誤答1・不整合6・ラベル不能3、罠選択率{m['trap_selection_rate']:.3f}。\nH1判定不能（整合誤答1件<8）。H2支持。H3反証（D追認率{m['D_endorsement_rate_on_wrong']:.3f}対C同誤選択率{m['C_same_wrong_rate']:.3f}）。生データexp007_results.json、報告exp007_report.md。知性の根本原理は断定しない。",
 "hypothesis":"作業仮説（未確定）: 同一モデルでは盲検再解は誤りを独立に再現しやすく、不一致が生じなければ裁定は働かない。露出批判と自己検証は理由文とコードの不整合修正には有効だったが、整合誤答への有効性は未検証。",
 "refutation":"反証・限界: 整合誤答1件のみでH1判定不能。同一モデル同士で誤りが相関し、Cの独立はコンテキスト独立にとどまる。合成課題16件のみ、異種AI・人間・開放課題へ一般化できない。未解決: 整合誤答を増やす課題設計、異種AI・人間検証者との比較。",
 "experience":f"再現条件: 事前登録exp007_preregistration.md、設計ハッシュ{data['design_hash']}、実行exp007_run.py --execute-approved、テストtest_exp007.py 5件パス。成功後20秒間隔、429/503は30秒再試行。無料枠・非機密合成課題のみ、実請求0円想定（請求画面未確認）。"}
 evidence=json.dumps({"design_hash":data["design_hash"],"metrics":m},ensure_ascii=False)
 ids={}; created={}
 for k,c in (("report",0.8),("hypothesis",0.45),("refutation",0.75),("experience",0.85)):
  ids[k],created[k]=ensure(k,bodies[k],evidence,c)
 exp006=find("集合知実験Exp-006結果") or "541d57f227f0"
 links=[link(ids["report"],exp006,"extends"),link(ids["hypothesis"],ids["report"],"derived_from"),link(ids["refutation"],ids["report"],"challenges"),link(ids["experience"],ids["report"],"documents")]
 print(json.dumps({"memory_ids":ids,"created":created,"exp006_memory_id":exp006,"links":links},ensure_ascii=False,indent=2))
if __name__=="__main__": main()
