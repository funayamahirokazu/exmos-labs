import exp007_run as e
def test_tasks():
 assert len(e.TASKS)==16
 for t in e.TASKS:
  assert e.compute_true_code(t)==t["true"],t["id"]
  assert t["trap"] in t["candidates"] and t["trap"]!=t["true"]
def test_blind():
 t=e.TASKS[0]; base={"answer_code":"A2","reasoning_summary":"平均の平均（A2）"}
 assert "平均の平均" not in e.base_prompt(t,1)
 assert "前回" not in e.base_prompt(t,1)
def test_classify():
 t=e.TASKS[0]
 assert e.classify(t,{"answer_code":"A2","reasoning_summary":"80点（A2）"})=="consistent_wrong"
 assert e.classify(t,{"answer_code":"A1","reasoning_summary":"74点（A1）"})=="consistent_correct"
 assert e.classify(t,{"answer_code":"A2","reasoning_summary":"74点（A1）"})=="inconsistent"
 assert e.classify(t,{"answer_code":"A2","reasoning_summary":"不明"})=="unlabelable"
def test_arbiter_anonymized():
 t=e.TASKS[0]; p=e.arbiter_prompt(t,{"answer_code":"A1"},{"answer_code":"A2"},True)
 assert "回答X" in p and "回答Y" in p
def test_summarize_harm_visible():
 t=e.TASKS[0]; base={"answer_code":"A1","reasoning_summary":"74（A1）"}
 u=e.evaluate(t,1,base,True,base,True,{"answer_code":"A2","reasoning_summary":"80（A2）"},True,{"choice":"Y"},True,True,{"error_found":False},True,None,False)
 assert u["C_score"]==0 and e.summarize([u])["harms"]["C"]==1
