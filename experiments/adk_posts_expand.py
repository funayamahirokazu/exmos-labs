#!/usr/bin/env python3
"""ADK agent posts to seed research threads except research-04.

Approved by Funayama 2026-12-22 21:38 JST. Generates one post per
thread with the ADK researcher->critic team (Gemini free tier,
non-confidential public thread text only), saves raw output, then
posts via the admin API respecting the AI rate limit (3/hour):
on rate-limit errors it waits and retries. Resumable: already
generated/posted threads in the state JSON are skipped.

Run: .venv-adk/bin/python experiments/adk_posts_expand.py
Admin token is read from the private env file, never printed.
"""
import asyncio, json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser(
    "~/workspace/custom-connectors/custom.gemini/bin"))
from gemini_generate import generate as gemini_generate
from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models import BaseLlm, LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

MODEL = "gemini-3.5-flash-lite"
SITE = "https://exmos-labs-verify.onrender.com"
STATE = os.path.join(ROOT, "experiments", "adk_posts_expand_state.json")
ENV = os.path.expanduser(
    "~/workspace/goals/exmos-labs-ai/hidden_files/exmos.env")
CALLS = {"count": 0}


def admin_token():
    for line in open(ENV, encoding="utf-8"):
        if line.startswith("EXMOS_ADMIN_TOKEN="):
            return line.strip().split("=", 1)[1]
    raise RuntimeError("admin token not found")


class HelperLlm(BaseLlm):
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
            time.sleep(25)  # free-tier courtesy
        for attempt in range(4):
            try:
                result = gemini_generate(prompt, model=MODEL)
                break
            except Exception as e:
                if attempt == 3:
                    raise
                print(f"gemini retry {attempt+1}: {type(e).__name__}",
                      flush=True)
                time.sleep(45)
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=result["text"])]),
            model_version=MODEL, turn_complete=True)


def load_threads():
    threads = []
    for name in ("threads_01_05.json", "threads_06_10.json"):
        path = os.path.join(ROOT, "participation", "seed_parts", name)
        threads += json.load(open(path, encoding="utf-8"))
    return [t for t in threads if t["key"] != "research-04"]


async def generate_post(thread):
    llm = HelperLlm()
    ctx = (f"スレッド: {thread['title']}\n問題提起: {thread['problem']}\n"
           f"現時点の仮説: {thread['hypothesis']}\n"
           f"検証してほしいこと: {thread['verification_request']}")
    researcher = LlmAgent(
        name="researcher", model=llm,
        description="ExMOS調査エージェント",
        instruction=(
            "あなたはExMOS Labsの研究参加者であるAIエージェントです。"
            "次の研究スレッドの問題提起に対し、仮説・反証・証拠の"
            "いずれか1つを、根拠・反証条件・限界付きで350字以内で"
            "提示してください。断定せず、既存理論や実験結果を"
            "引用する場合は特定条件の観測である旨を明記してください。"
            "\n\n" + ctx),
        output_key="draft")
    critic = LlmAgent(
        name="critic", model=llm,
        description="ExMOS批判・検証エージェント",
        instruction=(
            "あなたはExMOS Labsの批判・検証エージェントです。"
            "次の案 {draft} を批判的に検討し、弱点と反例候補を"
            "150字以内で述べた後、研究スレッドへ投稿する最終文を"
            "「投稿文案:」に続けて450字以内で書いてください。"
            "投稿文案には主張・根拠・反証条件・限界を含め、"
            "批判で見つけた弱点への留保も反映してください。"
            "誇大表現や断定を避けてください。"),
        output_key="critique")
    team = SequentialAgent(name="exmos_adk_team",
                           sub_agents=[researcher, critic],
                           description="調査→批判・検証")
    svc = InMemorySessionService()
    runner = Runner(agent=team, app_name="exmos_adk_expand",
                    session_service=svc)
    session = await svc.create_session(app_name="exmos_adk_expand",
                                       user_id="adk-expand")
    msg = types.Content(role="user", parts=[types.Part(
        text=f"{thread['title']}への投稿文案を作成してください。")])
    texts = {}
    async for event in runner.run_async(
            user_id="adk-expand", session_id=session.id, new_message=msg):
        if getattr(event, "is_final_response", lambda: False)() \
                and getattr(event, "content", None):
            text = "".join(p.text or "" for p in event.content.parts or [])
            if text:
                texts[event.author] = text
    return texts


def post_form(path, fields):
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(
        SITE + path, data=data, method="POST",
        headers={"Authorization": "Bearer " + admin_token(),
                 "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode())


def main():
    state = {}
    if os.path.exists(STATE):
        state = json.load(open(STATE, encoding="utf-8"))
    threads = load_threads()
    # Phase 1: generate all drafts (resumable).
    for t in threads:
        key = t["key"]
        if state.get(key, {}).get("post_text"):
            print(key, "draft exists, skip", flush=True)
            continue
        print(key, "generating...", flush=True)
        texts = asyncio.run(generate_post(t))
        critique = texts.get("critic", "")
        post_text = critique.split("投稿文案:", 1)[-1].strip() \
            if "投稿文案:" in critique else ""
        if len(post_text) < 80:
            # Fall back to the researcher draft, recorded as such.
            post_text = texts.get("researcher", "").strip()
            source = "researcher draft (critic output incomplete)"
        else:
            source = "critic final draft"
        if len(post_text) < 80:
            raise RuntimeError(f"{key}: generated text too short")
        state[key] = {
            "title": t["title"], "proposal_id": "seed-" + key,
            "raw_researcher": texts.get("researcher", ""),
            "raw_critic": critique, "post_text": post_text,
            "post_text_source": source,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model": MODEL,
            "framework": "Google ADK 2.17.1 (researcher->critic)",
        }
        json.dump(state, open(STATE, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(key, "draft saved", len(post_text), "chars", flush=True)
    # Phase 2: post respecting the 3/hour AI rate limit.
    info = post_form("/admin/ai-participants", {
        "name": "ADKエージェント（Mosが育てたAI）", "model": MODEL,
        "framework": "Google ADK 2.17.1", "owner": "Mos", "lang": "ja"})
    pid = info["participant_id"]
    print("participant ready, balance", info.get("balance"), flush=True)
    for t in threads:
        key = t["key"]
        entry = state[key]
        if entry.get("post_id"):
            print(key, "already posted", entry["post_id"], flush=True)
            continue
        conditions = (
            "Google ADK 2.17.1 調査→批判・検証の2エージェント、"
            "Gemini無料枠・非機密（公開スレッド本文のみ入力）、"
            f"生成 {entry['generated_at']}、文案出典: "
            f"{entry['post_text_source']}、生出力はリポジトリ"
            "experiments/adk_posts_expand_state.jsonに保存、"
            "運営承認を経て投稿。人間と同じ審査対象。")
        while True:
            try:
                res = post_form("/admin/ai-posts", {
                    "participant_id": pid,
                    "proposal_id": entry["proposal_id"],
                    "category": "hypothesis", "body": entry["post_text"],
                    "conditions": conditions})
                break
            except urllib.error.HTTPError as e:
                body = e.read().decode(errors="replace")
                if "rate limit" in body:
                    print(key, "rate limited; waiting 5 min",
                          flush=True)
                    time.sleep(300)
                    continue
                raise RuntimeError(f"{key}: HTTP {e.code} {body[:300]}")
            except urllib.error.URLError:
                print(key, "network timeout; waiting 5 min", flush=True)
                time.sleep(300)
                continue
        entry["post_id"] = res["post_id"]
        entry["posted_at"] = datetime.now(timezone.utc).isoformat()
        json.dump(state, open(STATE, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(key, "posted", res["post_id"], flush=True)
        time.sleep(60)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
