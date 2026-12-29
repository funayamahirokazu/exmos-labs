#!/usr/bin/env python3
"""Idempotent seed for the ten initial ExMOS research threads.

The verify site (Render free) starts from an empty, ephemeral DB, so the
initial threads live as data files under seed_parts/ and are inserted on
startup (or via this CLI) without duplicating existing rows. Existing
data is never overwritten or deleted: a thread/post that already exists
is left untouched.

AI comment drafts in the seed data are *drafts only*. They are not
inserted as posts, because no AI has actually posted them.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
import memory_hub as mh
import participation as P

SEED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed_parts")
SEED_PARTICIPANT_ID = "exmos-seed"
SEED_PARTICIPANT_NAME = "ExMOS Labs（初期研究）"
# Initial threads follow the same review-entry condition as every
# other thread (2026-12-29: 50+ posts and 7 days without a post);
# entry never auto-runs a review.
DISCUSSION_ENDS_AT = "2027-12-22T00:00:00+00:00"
SEED_CREATED_AT = "2026-12-22T16:38:00+09:00"
# Research-05 originally described Exp-006 as not yet conducted; it was
# conducted on 2026-12-23. Existing DBs keep the old wording because
# seeding never overwrites, so apply a one-time, history-preserving
# correction: the old initial-post body is kept in post_edits and a
# correction post records what changed and why.
EXP006_CORRECTION_POST_ID = "seed-post-research-05-exp006-correction"
EXP006_OLD_MARKERS = ("Exp-006は未実施", "実施済みではありません")
EXP006_CORRECTION_BODY = (
    "【訂正・更新】Exp-006は2026年12月23日に実施済みです。\n\n"
    "このスレッドの冒頭と初期投稿には当初「Exp-006は未実施であり、"
    "今後の課題候補として扱います」「今後の課題（Exp-006候補）であり、"
    "実施済みではありません」と記載していましたが、Exp-006は"
    "2026年12月23日未明に実施され、結果を関連研究Exp-006として"
    "登録済みです。外部検証器＋修正0.905、決定的パーサ修正0.792、"
    "基礎回答のみ0.625で、修正が改悪を上回りました"
    "（同一モデル同士・合成課題のみ）。\n\n"
    "冒頭と初期投稿の文言は実施済みであることが分かる形に修正しました。"
    "修正前の初期投稿本文は編集履歴に残しています。"
)


def load_seed_data(seed_dir=SEED_DIR):
    threads = []
    for name in ("threads_01_05.json", "threads_06_10.json"):
        with open(os.path.join(seed_dir, name), encoding="utf-8") as f:
            threads.extend(json.load(f))
    with open(os.path.join(seed_dir, "experiments.json"), encoding="utf-8") as f:
        experiments = json.load(f)
    return threads, experiments


def experiment_post_body(exp):
    """Related-research post body. Original results and later
    interpretation are kept separate; results are observations under
    specific conditions, not laws of intelligence in general."""
    lines = [
        f"【関連研究 {exp['id']}：{exp['title']}】",
        "※以下は特定の実験条件での観測結果であり、知性一般の法則として断定するものではありません。",
        f"■実験目的\n{exp['purpose']}",
        f"■仮説\n{exp['hypothesis']}",
        f"■実験方法\n{exp['method']}",
        f"■条件\n{exp['conditions']}",
        f"■生データ所在\n{exp['raw_data']}",
        f"■評価結果（元の結果）\n{exp['results']}",
        f"■支持された仮説\n{exp['supported']}",
        f"■棄却された仮説\n{exp['rejected']}",
        f"■反証・限界\n{exp['refutation']}",
        f"■未解決問題\n{exp['open_questions']}",
    ]
    return "\n\n".join(lines)


def seed_initial_research(db, seed_dir=SEED_DIR):
    """Insert the ten initial threads if missing. Returns a summary dict.
    Safe to run repeatedly and on a DB that already has user data."""
    threads, experiments = load_seed_data(seed_dir)
    exp_by_id = {e["id"]: e for e in experiments}
    P.init(db)
    con = mh.connect(db)
    created_threads, created_posts = [], []
    try:
        # Bulk existence checks (3 queries) instead of one SELECT per
        # thread/post: startup on the remote DB must stay fast.
        _existing=P._batch(con,[
            ("SELECT id FROM proposals WHERE id LIKE 'seed-%'",()),
            ("SELECT id FROM discussion_posts WHERE id LIKE 'seed-post-%'",())])
        existing_threads={r[0] for r in _existing[0]}
        existing_posts={r[0] for r in _existing[1]}
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "INSERT OR IGNORE INTO participants(id,name,email,password_hash,lang,created_at,status)"
            " VALUES (?,?,?,?,?,?,?)",
            (SEED_PARTICIPANT_ID, SEED_PARTICIPANT_NAME,
             "seed@exmos.invalid", "", "ja", SEED_CREATED_AT, "system"))
        for t in threads:
            prop_id = "seed-" + t["key"]
            if prop_id not in existing_threads:
                con.execute(
                    """INSERT INTO proposals(id,participant_id,title,body,public_consent,
                      status,reflected,re_review_used,created_at,problem,hypothesis,
                      grounds,goal,verification_request,discussion_ends_at,updated_at,
                      idempotency_key,origin_proposal_id,origin_post_id)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (prop_id, SEED_PARTICIPANT_ID, t["title"], t["initial_post"], 1,
                     "submitted", 0, 0, SEED_CREATED_AT, t["problem"], t["hypothesis"],
                     t["grounds"], t["goal"], t["verification_request"],
                     DISCUSSION_ENDS_AT, SEED_CREATED_AT, "seed:" + t["key"], "", ""))
                created_threads.append(prop_id)
            posts = [("seed-post-" + t["key"] + "-00-initial", "hypothesis",
                      t["initial_post"])]
            for exp_id in t.get("related_experiments", []):
                exp = exp_by_id.get(exp_id)
                if exp:
                    posts.append((f"seed-post-{t['key']}-{exp_id.lower()}",
                                  "evidence", experiment_post_body(exp)))
            for post_id, category, body in posts:
                if post_id in existing_posts:
                    continue
                con.execute(
                    """INSERT INTO discussion_posts(id,proposal_id,participant_id,
                      author_type,author_label,category,body,parent_id,quote_post_id,
                      evidence_url,attachment_name,attachment_type,attachment_size,
                      attachment_path,important,created_at,updated_at)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (post_id, prop_id, SEED_PARTICIPANT_ID, "system",
                     "ExMOS Labs（初期投稿）", category, body, "", "", "",
                     "", "", 0, "", 1 if category == "evidence" else 0,
                     SEED_CREATED_AT, SEED_CREATED_AT))
                created_posts.append(post_id)
        # One-time Exp-006 wording correction for pre-existing DBs.
        t05 = next((t for t in threads if t["key"] == "research-05"), None)
        if t05 is not None:
            row = con.execute(
                "SELECT verification_request,body FROM proposals"
                " WHERE id='seed-research-05'").fetchone()
            post_row = con.execute(
                "SELECT body FROM discussion_posts"
                " WHERE id='seed-post-research-05-00-initial'").fetchone()
            old_texts = [row[0] or "", row[1] or ""] if row else []
            if post_row:
                old_texts.append(post_row[0] or "")
            if any(marker in text for text in old_texts
                   for marker in EXP006_OLD_MARKERS):
                ts = P.now()
                if post_row and any(m in (post_row[0] or "")
                                    for m in EXP006_OLD_MARKERS):
                    con.execute(
                        "INSERT INTO post_edits VALUES (?,?,?,?,?,?)",
                        (P.uid(), "seed-post-research-05-00-initial",
                         SEED_PARTICIPANT_ID, post_row[0],
                         t05["initial_post"], ts))
                    con.execute(
                        "UPDATE discussion_posts SET body=?,updated_at=?"
                        " WHERE id='seed-post-research-05-00-initial'",
                        (t05["initial_post"], ts))
                con.execute(
                    "UPDATE proposals SET verification_request=?,body=?,"
                    "updated_at=? WHERE id='seed-research-05'",
                    (t05["verification_request"], t05["initial_post"], ts))
                if EXP006_CORRECTION_POST_ID not in existing_posts:
                    con.execute(
                        """INSERT INTO discussion_posts(id,proposal_id,participant_id,
                          author_type,author_label,category,body,parent_id,quote_post_id,
                          evidence_url,attachment_name,attachment_type,attachment_size,
                          attachment_path,important,created_at,updated_at)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (EXP006_CORRECTION_POST_ID, "seed-research-05",
                         SEED_PARTICIPANT_ID, "system",
                         "ExMOS Labs（初期投稿）", "evidence",
                         EXP006_CORRECTION_BODY, "", "", "", "", "", 0, "",
                         1, ts, ts))
                    created_posts.append(EXP006_CORRECTION_POST_ID)
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    # Link threads to existing experiment memories (only when those
    # memories exist in this DB; never overwrite/delete them).
    linked = []
    con = mh.connect(db)
    try:
        _existing=P._batch(con,[
            ("SELECT id FROM memories",()),
            ("SELECT proposal_id,memory_id FROM research_memory_links "
             "WHERE kind='related_experiment'",())])
        existing_memories={r[0] for r in _existing[0]}
        existing_links={(r[0],r[1]) for r in _existing[1]}
        for t in threads:
            prop_id = "seed-" + t["key"]
            for exp_id in t.get("related_experiments", []):
                exp = exp_by_id.get(exp_id) or {}
                for mid in exp.get("memory_ids", []):
                    if mid not in existing_memories:
                        continue
                    if (prop_id, mid) in existing_links:
                        continue
                    con.execute("INSERT INTO research_memory_links VALUES (?,?,?,?,?)",
                                (P.uid(), prop_id, mid, "related_experiment", P.now()))
                    linked.append((prop_id, mid))
        con.commit()
    finally:
        con.close()
    return {"threads_created": created_threads, "posts_created": created_posts,
            "memory_links_created": linked,
            "thread_ids": ["seed-" + t["key"] for t in threads]}


if __name__ == "__main__":
    db = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("EXMOS_DB", mh.DB_DEFAULT)
    result = seed_initial_research(db)
    print(json.dumps(result, ensure_ascii=False, indent=1))
