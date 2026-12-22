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
# Initial threads stay in discussion; they are not auto-reviewed/completed.
DISCUSSION_ENDS_AT = "2027-12-22T00:00:00+00:00"
SEED_CREATED_AT = "2026-12-22T16:38:00+09:00"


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
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "INSERT OR IGNORE INTO participants(id,name,email,password_hash,lang,created_at,status)"
            " VALUES (?,?,?,?,?,?,?)",
            (SEED_PARTICIPANT_ID, SEED_PARTICIPANT_NAME,
             "seed@exmos.invalid", "", "ja", SEED_CREATED_AT, "system"))
        for t in threads:
            prop_id = "seed-" + t["key"]
            exists = con.execute("SELECT 1 FROM proposals WHERE id=?",
                                 (prop_id,)).fetchone()
            if not exists:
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
                if con.execute("SELECT 1 FROM discussion_posts WHERE id=?",
                               (post_id,)).fetchone():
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
        for t in threads:
            prop_id = "seed-" + t["key"]
            for exp_id in t.get("related_experiments", []):
                exp = exp_by_id.get(exp_id) or {}
                for mid in exp.get("memory_ids", []):
                    if not con.execute("SELECT 1 FROM memories WHERE id=?",
                                       (mid,)).fetchone():
                        continue
                    if con.execute(
                            "SELECT 1 FROM research_memory_links"
                            " WHERE proposal_id=? AND memory_id=? AND kind=?",
                            (prop_id, mid, "related_experiment")).fetchone():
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
