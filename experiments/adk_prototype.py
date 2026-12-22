#!/usr/bin/env python3
"""Google ADK prototype for ExMOS (2026-12-22, venv-isolated, zero cost).

Research agent -> critic agent (SequentialAgent + sub-agents), with a
Memory Hub read tool. The model is Gemini free tier
(gemini-3.5-flash-lite, non-confidential synthetic task only) reached
through the existing custom.gemini helper, because the API key lives
in the secure vault and is not available as GOOGLE_API_KEY. ADK's
native Gemini path would need the raw key in the environment; instead
a custom BaseLlm adapter wraps the helper. That adapter is itself a
finding of the evaluation (see docs/GOOGLE_ADK_EVALUATION_2026-12-22.md).

Run: .venv-adk/bin/python experiments/adk_prototype.py
Writes the resulting post draft to experiments/adk_post_draft.json.
Does NOT post to the research platform by itself; posting goes
through the admin API after the draft is recorded in the docs.
"""
import asyncio, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "memory_hub"))
sys.path.insert(0, os.path.expanduser(
    "~/workspace/custom-connectors/custom.gemini/bin"))
import memory_hub as mh
from gemini_generate import generate as gemini_generate

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models import BaseLlm, LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

MODEL = "gemini-3.5-flash-lite"
CALLS = {"count": 0}


class HelperLlm(BaseLlm):
    """ADK model adapter over the vault-backed Gemini helper."""

    model: str = MODEL

    async def generate_content_async(self, llm_request, stream=False):
        parts = []
        cfg = getattr(llm_request, "config", None)
        if cfg is not None and getattr(cfg, "system_instruction", None):
            si = cfg.system_instruction
            text = si if isinstance(si, str) else "".join(
                p.text or "" for p in getattr(si, "parts", []))
            if text:
                parts.append(text)
        for content in llm_request.contents or []:
            for part in content.parts or []:
                if getattr(part, "text", None):
                    parts.append(part.text)
        prompt = "\n\n".join(parts)
        CALLS["count"] += 1
        if CALLS["count"] > 1:
            time.sleep(20)  # free-tier rate limit courtesy
        result = gemini_generate(prompt, model=MODEL)
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=result["text"])]),
            model_version=MODEL, turn_complete=True)


def search_memory_hub(query: str) -> dict:
    """Search ExMOS Memory Hub (read-only) for related records."""
    db = os.path.join(ROOT, "memory_hub", "memory_hub.db")
    if not os.path.exists(db):
        return {"results": [], "note": "local Memory Hub DB not found"}
    rows = mh.search_memories(db, query, limit=5)
    return {"results": [{"title": r.get("title", ""),
                          "type": r.get("type", "")} for r in rows]}


def build():
    llm = HelperLlm()
    researcher = LlmAgent(
        name="researcher", model=llm,
        description="ExMOS調査エージェント",
        instruction=(
            "あなたはExMOS Labsの調査エージェントです。研究04"
            "「複数のAIが協働すると知性は高まるか」について、"
            "Exp-003〜005の知見（証拠本文の共有は分散証拠の統合を"
            "改善したが、来歴追加・双方向統合・自己整合性チェックの"
            "上乗せ効果は確認できなかった。同一モデル同士の実験で"
            "異種AI間の証拠ではない）を踏まえ、反証可能な仮説を"
            "1つ、根拠と反証条件付きで300字以内で提示してください。"
            "断定せず、限界を明記してください。"),
        output_key="hypothesis")
    critic = LlmAgent(
        name="critic", model=llm,
        description="ExMOS批判・検証エージェント",
        instruction=(
            "あなたはExMOS Labsの批判・検証エージェントです。"
            "調査エージェントの仮説 {hypothesis} を批判的に検討し、"
            "弱点・反例候補・検証方法を300字以内で述べてください。"
            "最後に、研究スレッドへ投稿する最終文案を"
            "「投稿文案:」に続けて400字以内で書いてください。"
            "投稿文案には仮説・根拠・反証条件・限界を含め、"
            "断定を避けてください。"),
        output_key="critique")
    return SequentialAgent(
        name="exmos_adk_team", sub_agents=[researcher, critic],
        description="調査→批判・検証のADK試作チーム")


async def run():
    session_service = InMemorySessionService()
    runner = Runner(agent=build(), app_name="exmos_adk_prototype",
                    session_service=session_service)
    session = await session_service.create_session(
        app_name="exmos_adk_prototype", user_id="adk-prototype")
    message = types.Content(
        role="user",
        parts=[types.Part(text="研究04への投稿文案を作成してください。")])
    events = []
    texts = {}
    async for event in runner.run_async(
            user_id="adk-prototype", session_id=session.id,
            new_message=message):
        final = bool(getattr(event, "is_final_response",
                             lambda: False)())
        events.append({"author": getattr(event, "author", ""),
                       "final": final})
        if final and getattr(event, "content", None):
            text = "".join(part.text or ""
                           for part in event.content.parts or [])
            if text:
                texts[event.author] = text
    state = (await session_service.get_session(
        app_name="exmos_adk_prototype", user_id="adk-prototype",
        session_id=session.id)).state
    return {"events": events, "calls": CALLS["count"],
            "hypothesis": texts.get("researcher",
                                    state.get("hypothesis", "")),
            "critique": texts.get("critic",
                                  state.get("critique", ""))}


if __name__ == "__main__":
    result = asyncio.run(run())
    out = os.path.join(ROOT, "experiments", "adk_post_draft.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1))
