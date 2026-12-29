import http.client, json, os, sys, tempfile, threading, unittest
from datetime import datetime, timezone, timedelta
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A
import memory_hub as mh

class TestPlatform(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(); self.db=os.path.join(self.dir,"t.db"); P.init(self.db)
        self.pid=P.register(self.db,"提案者","a@example.com","pw123456")
        self.pid2=P.register(self.db,"議論者","b@example.com","pw123456")
    def make_research(self):
        P.checkout_test(self.db,self.pid,12)
        return P.create_research(self.db,self.pid,"知性とは何か",problem="知性の定義が曖昧",
            hypothesis="経験の共有で理解が深まる",grounds="Exp-003の証拠共有",
            goal="共有の効果を明らかにする",verification_request="反証してください",
            idempotency_key="key-1")
    def test_create_idempotent_and_balance(self):
        prop=self.make_research(); self.assertEqual(P.balance(self.db,self.pid),11)
        again=P.create_research(self.db,self.pid,"知性とは何か",idempotency_key="key-1")
        self.assertEqual((again,P.balance(self.db,self.pid)),(prop,11))
        self.assertEqual(P.get_research(self.db,prop)["problem"],"知性の定義が曖昧")
    def test_discussion_requires_balance_no_charge_categories_reply_edit(self):
        prop=self.make_research()
        with self.assertRaises(ValueError):  # balance 0
            P.add_post(self.db,self.pid2,prop,"refutation","反証です")
        P.checkout_test(self.db,self.pid2,1)
        post=P.add_post(self.db,self.pid2,prop,"refutation","反証です",
                        evidence_url="https://example.com/evidence",important=True)
        reply=P.add_post(self.db,self.pid,prop,"improvement","改善案です",
                         parent_id=post,quote_post_id=post)
        self.assertEqual(P.balance(self.db,self.pid2),1)  # no charge
        P.edit_post(self.db,self.pid2,post,"修正した反証です")
        posts=P.list_posts(self.db,prop)
        self.assertEqual(posts[0]["edits"][0]["old_body"],"反証です")
        self.assertEqual(posts[1]["parent_id"],post)
        with self.assertRaises(ValueError):
            P.add_post(self.db,self.pid2,prop,"evidence","x",evidence_url="javascript:alert(1)")
    def test_expired_credits_do_not_count(self):
        con=mh.connect(self.db)
        past=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
        con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                    (P.uid(),self.pid2,5,"purchase_test",past,P.now()))
        con.commit(); con.close()
        self.assertEqual(P.balance(self.db,self.pid2),0)
    def test_lifecycle_and_review_thread_context_notifications(self):
        # Normal deadlines apply only when postponement is switched off.
        os.environ["EXMOS_REVIEW_DEADLINE_POSTPONED"]="0"
        self.addCleanup(os.environ.pop,"EXMOS_REVIEW_DEADLINE_POSTPONED",None)
        prop=self.make_research(); P.checkout_test(self.db,self.pid2,1)
        P.add_post(self.db,self.pid2,prop,"evidence","重要な証拠を提示します。"*8,
                   evidence_url="https://example.com",important=True)
        created=P.get_research(self.db,prop)["created_at"]
        base=datetime.fromisoformat(created)
        idle=P.evaluate_lifecycle(self.db,prop,at=(base+timedelta(days=4)).isoformat())
        self.assertEqual(idle["state"],"review_candidate")
        active=P.evaluate_lifecycle(self.db,prop,at=(base+timedelta(days=7,hours=1)).isoformat())
        # evidence post is >72h old at day7, so not active -> review due
        self.assertEqual(active["state"],"review_due")
        seen={}
        def transport(prompt):
            seen["prompt"]=prompt; return "判定: 可決。議論全体を確認。"
        result=P.start_review(self.db,prop,gemini_transport=transport,force=True)
        self.assertTrue(result["started"]); self.assertIn("重要な証拠",seen["prompt"])
        self.assertGreaterEqual(len(P.list_notifications(self.db,self.pid)),1)
        self.assertIn(P.get_research(self.db,prop)["status"],("accepted","rejected","hold"))
    def test_mypage_ledger_search_related(self):
        prop=self.make_research(); P.checkout_test(self.db,self.pid2,1)
        P.add_post(self.db,self.pid2,prop,"hypothesis","新しい仮説です")
        P.run_review(self.db,prop,gemini_transport=lambda p:"判定: 可決")
        mine=P.mypage(self.db,self.pid2)
        self.assertEqual(mine["balance"],1); self.assertEqual(len(mine["contributions"]),1)
        self.assertEqual(len(P.search_research(self.db,"知性")),1)
        ledger=P.public_ledger(self.db)
        self.assertEqual(ledger[0]["id"],prop); self.assertTrue(ledger[0]["reviews"])
        self.assertTrue(P.related_memories(self.db,prop)["linked_memory_ids"])

class TestHttpE2E(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(); self.db=os.path.join(self.dir,"t.db"); P.init(self.db)
        os.environ["EXMOS_UPLOAD_DIR"]=os.path.join(self.dir,"uploads")
        os.environ["EXMOS_PURCHASE_ENABLED"]="1"; os.environ["EXMOS_MOCK_CHECKOUT_ENABLED"]="1"  # developer flags for flow test
        self.server=ThreadingHTTPServer(("127.0.0.1",0),A.make_handler(self.db))
        self.port=self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
    def tearDown(self):
        os.environ.pop("EXMOS_PURCHASE_ENABLED",None); os.environ.pop("EXMOS_MOCK_CHECKOUT_ENABLED",None); self.server.shutdown()
    def req(self,method,path,body=None,headers=None):
        con=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        con.request(method,path,body=body,headers=headers or {})
        r=con.getresponse(); data=r.read().decode("utf-8","replace")
        return r.status,dict(r.getheaders()),data
    def test_free_reading_and_full_flow(self):
        status,_,body=self.req("GET","/",headers={"Accept":"text/html"})
        self.assertEqual(status,200); self.assertIn("人間とAIで、知性の根本原理を探究する",body)
        self.assertIn("閲覧する：完全無料",body)
        # participation philosophy (2026-12-22): human+AI joint research, judged by evidence
        self.assertIn("ExMOSは人間だけの探求ではありません",body)
        self.assertIn("参加者が育てたAIも研究参加者として参加できます",body)
        self.assertIn("根拠・再現性・反証可能性で評価され",body)
        status,_,body=self.req("GET","/?lang=en",headers={"Accept":"text/html"})
        self.assertEqual(status,200); self.assertIn("not a human-only inquiry",body)
        self.assertIn("AI raised by participants may also join",body)
        self.assertIn("evidence, reproducibility, and falsifiability",body)
        # register (form) -> cookies
        status,headers,_=self.req("POST","/register",
            urlencode({"name":"参加者","email":"u@example.com","password":"pw123456","lang":"ja","agree_terms":"1","confirm_eligibility":"1"}),
            {"Content-Type":"application/x-www-form-urlencoded"})
        self.assertEqual(status,303)
        # http.client collapses duplicate Set-Cookie; login via JSON to get both from body/headers
        status,headers,body=self.req("POST","/login",
            json.dumps({"email":"u@example.com","password":"pw123456"}),
            {"Content-Type":"application/json"})
        self.assertEqual(status,200); csrf=json.loads(body)["csrf"]
        # recover session cookie from a fresh login using raw headers
        con=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        con.request("POST","/login",json.dumps({"email":"u@example.com","password":"pw123456"}),
                    {"Content-Type":"application/json"})
        r=con.getresponse(); r.read()
        cookies=[v for k,v in r.getheaders() if k.lower()=="set-cookie"]
        cookie="; ".join(c.split(";")[0] for c in cookies)
        csrf=[c.split(";")[0].split("=",1)[1] for c in cookies if c.startswith("exmos_csrf=")][0]
        # test purchase via form
        status,_,_=self.req("POST","/checkout-test",
            urlencode({"csrf":csrf,"credits":"12","lang":"ja","agree_purchase":"1","agree_immediate":"1"}),
            {"Content-Type":"application/x-www-form-urlencoded","Cookie":cookie})
        self.assertEqual(status,303)
        # create research twice with same idempotency key -> one charge
        form={"csrf":csrf,"lang":"ja","idempotency_key":"abc","title":"<script>x</script>研究",
              "problem":"問題","hypothesis":"仮説","grounds":"根拠","goal":"目的",
              "verification_request":"反証希望","confirm":"1"}
        for _ in range(2):
            status,headers,_=self.req("POST","/research/new",urlencode(form),
                {"Content-Type":"application/x-www-form-urlencoded","Cookie":cookie})
            self.assertEqual(status,303)
        items=P.list_research(self.db,"all"); self.assertEqual(len(items),1)
        prop=items[0]["id"]
        pid=items[0]["participant_id"]; self.assertEqual(P.balance(self.db,pid),12)  # welcome+12-1
        # free anonymous reading + XSS escaped
        status,_,body=self.req("GET",f"/research/{prop}",headers={"Accept":"text/html"})
        self.assertEqual(status,200); self.assertNotIn("<script>x</script>",body)
        self.assertIn("&lt;script&gt;",body)
        # post discussion (no charge)
        status,_,_=self.req("POST",f"/research/{prop}/posts",
            urlencode({"csrf":csrf,"lang":"ja","category":"refutation","body":"反証します",
                       "evidence_url":"https://example.com"}),
            {"Content-Type":"application/x-www-form-urlencoded","Cookie":cookie})
        self.assertEqual(status,303); self.assertEqual(P.balance(self.db,pid),12)
        # pages
        for path in ["/research?lang=en","/ledger","/ranking","/credits","/mypage","/login","/register"]:
            status,_,body=self.req("GET",path,headers={"Accept":"text/html","Cookie":cookie})
            self.assertEqual(status,200,path)
        # legacy JSON APIs still work
        status,_,body=self.req("GET","/ledger")
        self.assertEqual(status,200); self.assertIsInstance(json.loads(body),list)
        status,_,body=self.req("GET","/ranking")
        self.assertEqual(status,200)
if __name__=="__main__": unittest.main()
