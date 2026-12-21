#!/usr/bin/env python3
"""LangGraph approval-gate prototype (phase 1, zero cost, venv-isolated).

CEO graph: plan -> (approval interrupt if gated) -> execute -> record.
Checkpoint DB is separate from Memory Hub. Side effects live AFTER interrupt.
Run with .venv-langgraph/bin/python org/langgraph_approval.py demo
"""
import os, sqlite3, sys
from typing import TypedDict
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "memory_hub"))
import memory_hub as mh
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.sqlite import SqliteSaver

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CKPT = os.path.join(ROOT, "outputs", "checkpoints.sqlite")

class State(TypedDict):
    title: str
    category: str
    approved: bool
    result: str

def plan(state):
    return {"result": f"計画: {state['title']}"}

def gate(state):
    if state["category"] in mh.APPROVAL_CATEGORIES:
        decision = interrupt({"title": state["title"], "category": state["category"],
                              "question": "人間承認が必要です"})
        return {"approved": bool(decision)}
    return {"approved": True}

def execute(state):
    if not state["approved"]:
        return {"result": "却下のため実行しなかった"}
    return {"result": f"実行完了: {state['title']}"}

def build():
    b = StateGraph(State)
    b.add_node("plan", plan); b.add_node("gate", gate); b.add_node("execute", execute)
    b.add_edge(START, "plan"); b.add_edge("plan", "gate"); b.add_edge("gate", "execute")
    b.add_edge("execute", END)
    os.makedirs(os.path.dirname(CKPT), exist_ok=True)
    saver = SqliteSaver(sqlite3.connect(CKPT, check_same_thread=False))
    return b.compile(checkpointer=saver)

def demo():
    g = build()
    # 1) non-gated task runs straight through
    cfg = {"configurable": {"thread_id": "demo-internal"}}
    print("internal:", g.invoke({"title": "内部調査", "category": "internal",
                                 "approved": False, "result": ""}, cfg)["result"])
    # 2) gated task stops at interrupt, then resumes after approval
    cfg = {"configurable": {"thread_id": "demo-publish"}}
    out = g.invoke({"title": "記事公開", "category": "publish",
                    "approved": False, "result": ""}, cfg)
    print("gated stopped:", "__interrupt__" in out)
    # simulate process restart: rebuild graph, same checkpoint file + thread
    g2 = build()
    out = g2.invoke(Command(resume=True), cfg)
    print("after approval:", out["result"])
    # 3) rejection path
    cfg = {"configurable": {"thread_id": "demo-reject"}}
    g2.invoke({"title": "支払い", "category": "payment", "approved": False, "result": ""}, cfg)
    out = g2.invoke(Command(resume=False), cfg)
    print("after rejection:", out["result"])

if __name__ == "__main__":
    demo()
