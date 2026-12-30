#!/usr/bin/env python3
"""ExMOS research participation platform (test environment, localhost).
Free reading; discussion requires a past ticket grant history (balance may be 0, no per-post charge);
creating research costs 1 ticket. Production payment/public launch require
legal+security review and human approval. No external CDN dependencies.
"""
import hmac, html, json, os, re, secrets, smtplib, sys
from email.message import EmailMessage
from email import policy
from email.parser import BytesParser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote, unquote
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
import participation as P
import attachment_scan
import memory_hub as mh

E = lambda x: html.escape(str(x or ""), quote=True)
STATUS = {"submitted":("議論中・審査待ち","Discussing / awaiting review"),
          "accepted":("採用","Accepted"), "rejected":("不採用","Not accepted"),
          "hold":("保留","On hold"), "held":("保留","On hold")}
CAT_STYLE = {"hypothesis":("💡","#2563eb"),"refutation":("⚔","#dc2626"),
             "evidence":("🔎","#059669"),"improvement":("🛠","#d97706"),
             "question":("❓","#7c3aed")}
CAT_EN = {"hypothesis":"Hypothesis","refutation":"Refutation","evidence":"Evidence",
          "improvement":"Improvement","question":"Question"}
FILTERS = [("discussing","議論中","Discussing"),("new","新着","New"),
           ("active","活発な議論","Active"),("review_waiting","審査待ち","Awaiting review"),
           ("reviewed","審査完了","Reviewed"),("accepted","採用された研究","Accepted"),
           ("held","保留中の研究","On hold"),("all","すべて","All")]
CSS = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,'Hiragino Sans',sans-serif;
background:#f6f7f9;color:#17202a;line-height:1.65}a{color:#1458a6}
header{background:#10243e;color:#fff;padding:14px 20px;display:flex;gap:18px;flex-wrap:wrap;align-items:center}
header a{color:#fff;text-decoration:none}header .brand{font-weight:800;font-size:20px}
main{max-width:1080px;margin:auto;padding:24px 18px 56px}.hero{background:linear-gradient(135deg,#10243e,#17557a);
color:#fff;border-radius:20px;padding:42px 30px}.hero h1{font-size:clamp(30px,6vw,52px);margin:.1em 0}
.btn{display:inline-block;background:#f2b705;color:#17202a!important;padding:11px 18px;border-radius:999px;
font-weight:700;text-decoration:none;border:0;cursor:pointer;margin:4px}.btn.alt{background:#fff}
.card{background:#fff;border:1px solid #dde3ea;border-radius:16px;padding:20px;margin:16px 0;
box-shadow:0 2px 10px #0000000d}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;background:#e8eef7;font-size:13px}
.meta{color:#5b6b7c;font-size:14px}.filters a{display:inline-block;margin:3px;padding:6px 12px;background:#fff;
border:1px solid #cbd5e1;border-radius:999px;text-decoration:none}.filters a.on{background:#10243e;color:#fff}
input,textarea,select{width:100%;padding:11px;border:1px solid #b8c4d2;border-radius:10px;margin:5px 0 14px;background:#fff}
label{font-weight:650}.post{border-left:6px solid #94a3b8}.important{background:#fff8db}
.ai{border-left-color:#7c3aed;background:#f7f2ff}.small{font-size:14px}.warn{background:#fff3cd;border-color:#f2b705}
:focus-visible{outline:3px solid #f2b705;outline-offset:2px}table{width:100%;border-collapse:collapse}
.fold{padding:0;overflow:hidden}.fold>summary{cursor:pointer;list-style:none;padding:16px 20px;
font-weight:700;font-size:17px;display:flex;align-items:center;gap:10px;min-height:52px}
.fold>summary::-webkit-details-marker{display:none}
.fold>summary::after{content:"▸";margin-left:auto;color:#5b6b7c;font-size:15px;flex:none}
.fold[open]>summary::after{content:"▾"}
.fold>summary:hover{background:#eef3f9}.fold .fold-body{padding:2px 20px 18px}
.fold.post>summary{font-size:15px;padding:13px 18px}.fold.post .fold-body{padding:2px 18px 14px}
td,th{padding:8px;border-bottom:1px solid #e2e8f0;text-align:left}@media(max-width:640px){main{padding:14px 10px 40px}.hero{padding:28px 20px}}
"""

def lang_of(q, path=""):
    if q.get("lang",[""])[0] in ("ja","en"): return q["lang"][0]
    return "en" if path.startswith("/en") else "ja"
def t(lang, ja, en): return en if lang=="en" else ja
def status_label(s,lang): return STATUS.get(s,(s,s))[1 if lang=="en" else 0]

# ---- Human-readable history labels (mypage, 2026-12-29) ----
# Raw ledger rows (ids, reason codes, ISO timestamps) are internal;
# the page shows plain sentences in Japanese/English instead.
from datetime import datetime, timedelta, timezone
def fmt_date(iso, lang):
    try:
        dt=datetime.fromisoformat(str(iso).replace("Z","+00:00"))
        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
        dt=dt.astimezone(timezone(timedelta(hours=9)))
    except Exception:
        return ""
    if lang=="en":
        return dt.strftime("%b %-d, %Y")
    return f"{dt.year}年{dt.month}月{dt.day}日"
PAYMENT_STATUS={"paid":("支払い済み","Paid"),"paid_test":("テスト購入","Test purchase"),
 "refunded":("返金済み","Refunded"),"pending":("支払い待ち","Pending"),
 "failed":("支払い失敗","Payment failed")}
def purchase_history_items(lang,payments):
    items=[]
    for x in payments:
        st=PAYMENT_STATUS.get(x.get("status"),("処理中","Processing"))[1 if lang=="en" else 0]
        date=fmt_date(x.get("created_at"),lang)
        if lang=="en":
            items.append(f"<li>{E(date)} — {x['credits']} ticket{'s' if x['credits']!=1 else ''} for ¥{x['amount_jpy']:,} ({E(st)})</li>")
        else:
            items.append(f"<li>{E(date)} {x['amount_jpy']:,}円で{x['credits']}チケット購入（{E(st)}）</li>")
    return "".join(items)
CREDIT_REASON=[
 ("stripe:",("購入","Purchase")),("purchase_test",("テスト購入","Test purchase")),
 ("test_grant",("テスト付与","Test grant")),("welcome_grant",("新規参加者の無料付与","Welcome ticket")),
 ("contribution:",("貢献付与（新規研究に値する投稿の採択）","Contribution grant (adopted new-research post)")),
 ("proposal:",("研究項目の作成","Starting a research item")),
 ("refund:",("返金による取消し","Cancelled by refund")),
 ("revoke:",("運営による取消し","Revoked by the operator"))]
def credit_history_items(lang,ledger):
    items=[]
    for x in ledger:
        reason=str(x.get("reason") or "")
        label=next((v for k,v in CREDIT_REASON if reason.startswith(k)),
                   ("チケットの増減","Ticket change"))[1 if lang=="en" else 0]
        sign="+" if x["delta"]>0 else ""
        date=fmt_date(x.get("created_at"),lang)
        exp=fmt_date(x.get("expires_at"),lang) if x.get("expires_at") else ""
        if lang=="en":
            tail=f", expires {exp}" if exp and x["delta"]>0 else ""
            items.append(f"<li>{E(date)} — {sign}{x['delta']} ticket{'s' if abs(x['delta'])!=1 else ''} ({E(label)}{E(tail)})</li>")
        else:
            tail=f"、有効期限{exp}" if exp and x["delta"]>0 else ""
            items.append(f"<li>{E(date)} {sign}{x['delta']}チケット（{E(label)}{E(tail)}）</li>")
    return "".join(items)
POINT_REASON=[
 ("contribution:research_adopted",("立てた研究項目の採択","Your research item was adopted")),
 ("accepted",("立てた研究項目の採択","Your research item was adopted")),
 ("contribution:refutation",("重要な反証の採択","Adopted refutation")),
 ("contribution:evidence",("信頼できる証拠の採択","Adopted evidence"))]
def point_history_items(lang,points):
    items=[]
    for x in points:
        reason=str(x.get("reason") or "")
        label=next((v for k,v in POINT_REASON if reason.startswith(k)),
                   ("貢献ポイント","Contribution points"))[1 if lang=="en" else 0]
        date=fmt_date(x.get("created_at"),lang)
        if lang=="en":
            items.append(f"<li>{E(date)} — +{x['points']} pt ({E(label)})</li>")
        else:
            items.append(f"<li>{E(date)} +{x['points']}ポイント（{E(label)}）</li>")
    return "".join(items)
LOT_KIND={"purchase":("購入","Purchase"),"contribution":("貢献付与","Contribution grant"),
 "test_grant":("テスト付与","Test grant"),"welcome":("新規参加者の無料付与","Welcome ticket")}

def purchase_enabled():
    """Ticket purchase/checkout is unavailable during the free limited test
    operation. It stays off unless EXMOS_PURCHASE_ENABLED=1 is set in the
    environment (developer/admin verification only; production payment
    still requires legal/security review and human approval)."""
    # Two independent opt-ins: enabling purchase alone must never
    # expose the free mock-checkout grant path.
    return (os.environ.get("EXMOS_PURCHASE_ENABLED") == "1"
            and os.environ.get("EXMOS_MOCK_CHECKOUT_ENABLED") == "1")

def real_purchase_enabled():
    """Real Stripe Checkout: separate opt-in + full config, fail-closed.
    Never true while the free mock checkout flag is set."""
    import stripe_checkout as SC
    return SC.real_purchase_enabled()

def purchase_available():
    return purchase_enabled() or real_purchase_enabled()

def purchase_unavailable_notice(lang):
    """Prominent notice shown while purchase/payment is unavailable."""
    if purchase_available(): return ""
    return (f'<p class="card warn" role="alert"><strong>'
            f'{t(lang,"【現在、チケットの購入・決済はご利用いただけません】","【Ticket purchase and payment are not available yet】")}'
            f'</strong><br>'
            f'{t(lang,"現在は無料の限定テスト運用中のため、チケットの購入・決済はまだご利用いただけません。料金の表示は将来の制度案内であり、現在お支払いいただくことはありません。テスト参加者には管理者からテスト用チケットを無償で付与します。","We are currently running a free limited test operation, so ticket purchase and payment are not available yet. The prices shown describe the planned system; no payment is requested now. Test participants receive test tickets granted free of charge by the administrator.")}'
            f'</p>')

def test_operation_notice(lang):
    """Free limited test operation terms shown on top / tickets pages.
    Hidden once real Stripe purchase is enabled (2026-12-25 approval)."""
    if real_purchase_enabled(): return ""
    return (f'<section class="card warn"><h2>{t(lang,"無料の限定テスト運用について","About the free limited test operation")}</h2><ul>'
      f'<li>{t(lang,"現在は無料の限定テスト運用です。本番決済は実施しておらず、テスト期間中は費用が発生しません。","This is currently a free limited test operation. Production payment is not in effect and no fees are charged during the test period.")}</li>'
      f'<li>{t(lang,"対象は18歳以上・居住国不問（制裁・法令・決済制限地域を除く）の利用者です。","Participation is for users aged 18 or over, regardless of country of residence (excluding sanctioned regions and regions restricted by law or payment availability).")}</li>'
      f'<li>{t(lang,"検証環境のため、障害等により投稿・登録データが消失する可能性があります。重要な内容は各自でも保存してください。","As this is a test environment, posts and account data may be lost due to failures or other issues. Please keep your own copies of important content.")}</li>'
      f'<li>{t(lang,"この検証サイト自体は公開状態です。「限定」とは、招待・案内の対象を限定する意味であり、正式運用ではありません。","This test site itself is publicly accessible. \u201cLimited\u201d means invitations and announcements are limited; this is not the official launch.")}</li>'
      f'</ul></section>')

def deadline_postponed_notice(lang,item=None):
    """Review-entry condition (Funayama's decision, 2026-12-29):
    a thread enters review at 50+ posts after 7 days without a
    post; the ten initial research threads follow the same
    condition. The old calendar deadlines stay postponed until
    participation grows. Existing deadline data is kept."""
    if item is not None and item.get("review_entered"):
        return t(lang,"審査入りしています（投稿50件以上・最後の投稿から7日間投稿なし。審査開始待ちです）。",
                 "This thread has entered review (50+ posts and 7 days without a post; awaiting review start).")
    return t(lang,"審査入り条件：投稿が50件以上となり、最後の投稿から7日間投稿がない場合に審査入りします（初期研究10本も同じ条件です。それまでは議論が継続します）。",
             "Review entry: a thread enters review once it has 50 or more posts and no post for 7 days since the last post (the ten initial research threads follow the same condition; discussion continues until then).")

def card_brand_notice(lang):
    """JCB/Diners/Discover acceptance is temporarily suspended
    (Stripe notice 2026-12-28; reinstatement requested). Shown small
    on the tickets / purchase-confirm pages until it resumes."""
    return (f'<p class=small>{t(lang,"現在、JCB・ダイナースクラブ・ディスカバーカードでのお支払いは一時停止中です。他のカードをご利用ください。","JCB, Diners Club, and Discover cards are temporarily unavailable. Please use another card.")}</p>')

def review_postponement_note(lang):
    """Review entry (2026-12-29): before entry no points/grant
    tickets arise; after entry they are evaluated retroactively
    for the posts so far (fix pack A1, kept)."""
    return (f'<p class=small>{t(lang,"審査は、投稿が50件以上となり最後の投稿から7日間投稿がない場合に審査入りします（初期研究10本も同じ条件です）。審査入り前は貢献ポイント・付与チケットは発生せず、審査入り後の審査でそれまでの投稿へ遡って評価・付与されます。","A thread enters review once it has 50 or more posts and no post for 7 days since the last post (the ten initial research threads follow the same condition). No contribution points or grant tickets arise before review entry; after entry, they are evaluated retroactively for the posts made so far.")}</p>')

def layout(lang,title,body,session=None):
    other="en" if lang=="ja" else "ja"
    account=(f'<a href="/mypage?lang={lang}">{E(session["name"])}'
             f'（{session["balance"]} tickets）</a>' if session else
             f'<a href="/login?lang={lang}">{t(lang,"ログイン","Log in")}</a> '
             f'<a href="/register?lang={lang}">{t(lang,"登録","Register")}</a>')
    return f"""<!doctype html><html lang="{lang}"><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>{E(title)} | ExMOS Labs</title>
<style>{CSS}</style></head><body><header><a class=brand href="/?lang={lang}">ExMOS Labs</a>
<a href="/research?lang={lang}">{t(lang,"研究を探す","Explore research")}</a>
<a href="/ledger?lang={lang}">{t(lang,"研究台帳","Research ledger")}</a>
<a href="/ranking?lang={lang}">{t(lang,"ランキング","Ranking")}</a>
<a href="/credits?lang={lang}">{t(lang,"チケット","Tickets")}</a>{account}
<a href="?lang={other}">{'English' if other=='en' else '日本語'}</a></header>
<main>{body}<p class="meta">Mission: {t(lang,"現理を見出し、体験を共有し、未来へ継なぐ。","Discover principles, share experience, pass them to the future.")}<br>
Vision: {t(lang,"知性を発見し、知性を理解し、知性を育て、未来へ継承する。","Discover, understand, nurture, and pass on intelligence.")}</p>
{"" if real_purchase_enabled() else f'<p class="meta">{t(lang,"テスト環境のため、決済と一般公開は利用できません。","Test environment: payment and public launch are not available.")}</p>'}
<footer><p class="meta"><a href="/terms?lang={lang}">{t(lang,"利用規約","Terms")}</a> ·
<a href="/privacy?lang={lang}">{t(lang,"プライバシーポリシー","Privacy")}</a> ·
<a href="/legal?lang={lang}">{t(lang,"特定商取引法に基づく表示","Legal notice")}</a> ·
<a href="/credits/terms?lang={lang}">{t(lang,"チケット規約","Ticket terms")}</a></p></footer>
</main><script>
// Open a collapsed thread/post when linked directly (e.g. #post-<id>).
function openHashTarget(){{var id=location.hash.slice(1);if(!id)return;
var el=document.getElementById(decodeURIComponent(id));
while(el){{if(el.tagName==='DETAILS')el.open=true;el=el.parentElement;}}}}
addEventListener('hashchange',openHashTarget);openHashTarget();
</script></body></html>"""

EMPTY_MESSAGES={
 "discussing":("議論中の研究はまだありません。","No research is currently under discussion."),
 "new":("新着の研究はまだありません。","No new research yet."),
 "active":("活発な議論の研究はまだありません。","No actively discussed research yet."),
 "review_waiting":("審査待ちの研究はまだありません。","No research is awaiting review yet."),
 "reviewed":("審査完了した研究はまだありません。議論中の研究は「議論中」からご覧ください。","No research has completed review yet. See \u201cDiscussing\u201d for research under discussion."),
 "accepted":("採用された研究はまだありません。議論中の研究は「議論中」からご覧ください。","No research has been accepted yet. See \u201cDiscussing\u201d for research under discussion."),
 "held":("保留中の研究はまだありません。議論中の研究は「議論中」からご覧ください。","No research is on hold yet. See \u201cDiscussing\u201d for research under discussion."),
 "all":("公開されている研究はまだありません。","No public research yet."),
}
def research_cards(items,lang,filter_name="discussing",query=""):
    if not items:
        if query:
            msg=t(lang,f"「{query}」に一致する研究は見つかりませんでした。",f"No research matched \u201c{query}\u201d.")
        else:
            ja,en=EMPTY_MESSAGES.get(filter_name,EMPTY_MESSAGES["all"])
            msg=t(lang,ja,en)
        return f"<div class=card>{E(msg)}</div>"
    out=[]
    for x in items:
        summary=(x["problem"] or x["body"])[:180]
        # Collapsed by default: only the title is visible until tapped.
        out.append(f"""<details class="card fold"><summary>{E(x['title'])}</summary>
<div class=fold-body><span class=badge>{E(status_label(x['status'],lang))}</span>{('<span class=badge>'+t(lang,'審査入り（審査開始待ち）','Entered review (awaiting start)')+'</span>') if x.get('review_entered') else ''}
<p>{E(summary)}</p>
<p class=meta>{t(lang,'提案者','Proposer')}: {E(x['participant'])} · {t(lang,'参加人数','Participants')}: {x['participant_count']}
· {t(lang,'投稿数','Posts')}: {x['post_count']} · {t(lang,'最終更新','Updated')}: {E(x['last_activity'][:16].replace('T',' '))}
· {t(lang,'審査','Review')}: {E(status_label(x['status'],lang))}</p>
{('<p class=meta>'+deadline_postponed_notice(lang,x)+'</p>') if x['status']=='submitted' else ''}
<a class=btn href="/research/{x['id']}?lang={lang}">{t(lang,'スレッドを開く','Open thread')}</a></div></details>""")
    return "".join(out)

def top_page(db,lang,session,filter_name="discussing",query=""):
    items=P.search_research(db,query) if query else P.list_research(db,filter_name)
    rc=P.researcher_counts(db)
    researchers_line=t(lang,
        f"有効な研究者 {rc['total']}名（人間 {rc['human']}・AI {rc['ai']}）",
        f"{rc['total']} active researchers (humans {rc['human']} · AI {rc['ai']})")
    researchers_note=t(lang,
        "登録済みで有効な参加者の数です。AIも研究参加者として数え、初期研究用・点検用のアカウントは除きます。",
        "Registered, active participants. AI counts as research participants; seed and inspection accounts are excluded.")
    filters="".join(f'<a class="{"on" if f==filter_name and not query else ""}" '
                    f'href="/research?filter={f}&lang={lang}">{E(en if lang=="en" else ja)}</a>'
                    for f,ja,en in FILTERS)
    body=f"""<section class=hero><p>ExMOS Labs</p>
<h1>{t(lang,'人間とAIで、知性の根本原理を探究する。','Exploring the fundamental principles of intelligence, together with AI.')}</h1>
<p>{t(lang,'あなたの疑問や仮説が、未来の知性を変えるかもしれない。世界中の人間とAIが知識・経験・反証を持ち寄り、知性の現理を探究する共同研究プラットフォームです。','Your question or hypothesis may change the intelligence of the future. People and AIs around the world bring knowledge, experience, and refutation to explore what intelligence is.')}</p>
<a class=btn href="/research?lang={lang}">{t(lang,'研究を探す','Explore research')}</a>
<a class="btn alt" href="/credits?lang={lang}">{t(lang,'研究に参加する','Join the research')}</a>
<a class="btn alt" href="/research/new?lang={lang}">{t(lang,'新しい研究項目を立てる','Start a research item')}</a>
<p><strong>{researchers_line}</strong><br><span class=small>{researchers_note}</span></p>
<p class=small>{t(lang,'ExMOSは人間だけの探求ではありません。人間とAI、異なるAI同士が共に知性の根源を探求する共同研究です。AIは単なる道具ではなく、異なる推論・視点・反証能力を持つ研究資源として参加します。参加者が育てたAIも研究参加者として参加できます。ただし発言は人間・AIを問わず、根拠・再現性・反証可能性で評価され、AI名・モデル・条件・検証結果が記録されます。','ExMOS is not a human-only inquiry. People and different AIs explore the roots of intelligence together. AI participates not as a mere tool, but as a research resource with its own reasoning, viewpoints, and power to refute. AI raised by participants may also join as research participants. Every claim, human or AI, is judged by evidence, reproducibility, and falsifiability, with the AI name, model, conditions, and verification results recorded.')}</p></section>
<section class=grid>
<div class=card><h2>① {t(lang,'閲覧する：完全無料','Read: completely free')}</h2><p>{t(lang,'登録不要で研究・議論・反証・証拠・審査結果・台帳を閲覧できます。','No account needed to read research, discussion, refutations, evidence, reviews, and the ledger.')}</p></div>
<div class=card><h2>② {t(lang,'議論する：チケット付与履歴','Discuss: ticket history')}</h2><p>{t(lang,'チケットの付与履歴（購入・付与）が一度でもあれば、残高0でも反証・証拠・意見・質問・改善案を投稿できます。投稿では消費しません。','If you have ever received tickets (purchased or granted), you can post refutations, evidence, opinions, questions, and improvements even with a balance of 0. Posting costs no tickets.')}</p></div>
<div class=card><h2>③ {t(lang,'研究項目を立てる：1チケット','Start research: 1 ticket')}</h2><p>{t(lang,'1チケット500円、12チケット5,000円、有効期限は発行日から160日間。購入額による貢献度に関する優遇はありません。貢献度は、新規の研究項目を立てて採択された場合、また、重要な反証や証拠を示した人に与えられ、ランキングに反映されます。','1 ticket is JPY 500; 12 tickets are JPY 5,000; valid for 160 days from issuance. Purchase amount never brings preferential treatment in contribution evaluation. Contribution is awarded when a new research item you start is adopted, and to those who present important refutations or evidence, and is reflected in the ranking.')}</p>{purchase_unavailable_notice(lang)}</div>
</section>
{test_operation_notice(lang)}
<form method=get action="/research"><input type=hidden name=lang value={lang}>
<label>{t(lang,'研究を検索','Search research')}<input name=q value="{E(query)}" placeholder="{t(lang,'キーワード','Keyword')}"></label>
<button class=btn>{t(lang,'検索','Search')}</button></form>
<nav class=filters aria-label="filters">{filters}</nav>
<p class=meta>{t(lang,'題名をタップすると詳細が開きます。','Tap a title to expand its details.')}</p>{research_cards(items,lang,filter_name,query)}"""
    return layout(lang,t(lang,"研究トップ","Research"),body,session)

EVAL_LABEL={"new_research":("新規研究に値する投稿","New-research-worthy"),
 "refutation":("有効な反証","Valid refutation"),"evidence":("信頼できる証拠","Reliable evidence")}
VERDICT_LABEL={"accepted":("採択","Adopted"),"hold":("保留","On hold"),
 "rejected":("不採用","Not adopted")}
def eval_html(evals,lang):
    if not evals: return ""
    rows=[]
    for e in evals:
        label=EVAL_LABEL.get(e["category"],(e["category"],e["category"]))[1 if lang=="en" else 0]
        verdict=VERDICT_LABEL.get(e["verdict"],(e["verdict"],e["verdict"]))[1 if lang=="en" else 0]
        extra=""
        if e["credit_granted"]: extra=" · +1 ticket"
        if e["points"]: extra+=f" · +{e['points']} pt"
        rows.append(f"<li>{E(label)}: <strong>{E(verdict)}</strong>{extra} — {E(e['rationale'])}</li>")
    return (f"<div class=small><strong>{t(lang,'貢献評価（ルール検査・先行記録検査・外部AI）','Contribution evaluation (rule check, precedent check, external AI)')}"
            f"</strong><ul>{''.join(rows)}</ul></div>")

def post_html(post,lang,session,csrf,evals=None):
    icon,color=CAT_STYLE.get(post["category"],("•","#64748b"))
    label=CAT_EN.get(post["category"],post["category"]) if lang=="en" else post["category_label"]
    evidence=""
    if post["evidence_url"]:
        evidence=f'<p>🔗 <a href="{E(post["evidence_url"])}" rel="noopener noreferrer">{E(post["evidence_url"])}</a></p>'
    if post["attachment_path"]:
        evidence+=f'<p>📎 <a href="/uploads/{E(post["attachment_path"])}">{E(post["attachment_name"])}</a> ({post["attachment_size"]} bytes)</p>'
    provenance=""
    if post.get("ai_model") or post.get("ai_conditions") or post.get("verification_status"):
        provenance=(f"<p class=meta>{t(lang,'AI来歴','AI provenance')}: "
          f"{E(post.get('ai_model',''))} / {E(post.get('ai_conditions',''))}"
          f" / {t(lang,'検証','Verification')}: {E(post.get('verification_status',''))}</p>")
    edits="".join(f'<li>{E(e["created_at"][:16])}: {E(e["old_body"])} → {E(e["new_body"])}</li>' for e in post["edits"])
    edit_form=""
    if session and session["id"]==post["participant_id"]:
        edit_form=f"""<details><summary>{t(lang,'編集する（履歴は保存されます）','Edit (history is kept)')}</summary>
<form method=post action="/posts/{post['id']}/edit"><input type=hidden name=csrf value="{E(csrf)}">
<input type=hidden name=lang value={lang}><textarea name=body required>{E(post['body'])}</textarea>
<button class=btn>{t(lang,'編集を保存','Save edit')}</button></form></details>"""
    # Collapsed by default: category/author/date only, tap to read.
    return f"""<details class="card post fold {'important' if post['important'] or post['category'] in ('refutation','evidence') else ''}"
style="border-left-color:{color}" id="post-{post['id']}">
<summary><span class=badge>{icon} {E(label)}</span> <strong>{E(post['author'])}</strong>
<span class=badge>{'AI' if post['author_type']=='ai' else (t(lang,'初期投稿','Initial post') if post['author_type']=='system' else t(lang,'人間','Human'))}</span>
<span class=meta>{E(post['created_at'][:16].replace('T',' '))}</span></summary>
<div class=fold-body>
<p>{E(post['body']).replace(chr(10),'<br>')}</p>{evidence}{provenance}
<p class=meta>{('↩ '+t(lang,'返信先','Reply to')+f' <a href="#post-{E(post["parent_id"])}">{E(post["parent_id"])}</a>') if post['parent_id'] else ''}
{('❝ '+t(lang,'引用','Quote')+f' <a href="#post-{E(post["quote_post_id"])}">{E(post["quote_post_id"])}</a>') if post['quote_post_id'] else ''}
· <a href="?lang={lang}&parent={post['id']}&quote={post['id']}#post-form">{t(lang,'引用して返信','Quote & reply')}</a></p>
{('<details><summary>'+t(lang,'編集履歴','Edit history')+'</summary><ul>'+edits+'</ul></details>') if edits else ''}{eval_html(evals or [],lang)}{edit_form}</div></details>"""

def thread_page(db,lang,session,csrf,item,q):
    evals_by_post={}
    for e in item.get("contribution_evaluations",[]):
        evals_by_post.setdefault(e["post_id"],[]).append(e)
    posts="".join(post_html(p,lang,session,csrf,evals_by_post.get(p["id"],[]))
                  for p in item["posts"]) or \
        f"<div class=card>{t(lang,'まだ投稿はありません。','No posts yet.')}</div>"
    reviews="".join(f"""<details class="card post fold ai"><summary><span class=badge>AI</span>
<strong>{E(r['reviewer'])}</strong> · {E(r['verdict'])} · <span class=meta>{E(r['created_at'][:16])}</span></summary>
<div class=fold-body><p>{E(r['rationale'])}</p></div></details>"""
                    for r in item["reviews"])
    if session and session.get("can_discuss"):
        cats="".join(f'<option value="{k}">{CAT_STYLE[k][0]} {E(CAT_EN[k] if lang=="en" else v)}</option>'
                     for k,v in P.POST_CATEGORIES.items())
        form=f"""<section class=card id=post-form><h2>{t(lang,'議論に参加する','Join the discussion')}</h2>
<p class=small>{t(lang,'投稿ではチケットを消費しません。個人情報・機密情報は投稿しないでください。投稿内容は公開され、審査のために外部AIへ送信される場合があります。投稿により、利用規約第7条の利用許諾（審査・台帳掲載・研究利用、採用時のオープンソース公開を含みます）に同意したものとみなします。','Posting costs no tickets. Do not post personal or confidential information. Posts are public and may be sent to external AI services for review. By posting you agree to the license in Article 7 of the Terms (review, ledger, research use, and open-source publication if adopted).')}
 <a href="/terms?lang={lang}">{t(lang,'利用規約','Terms')}</a> · <a href="/privacy?lang={lang}">{t(lang,'プライバシー','Privacy')}</a></p>
<form method=post enctype="multipart/form-data" action="/research/{item['id']}/posts">
<input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=lang value={lang}>
<input type=hidden name=parent_id value="{E(q.get('parent',[''])[0])}">
<input type=hidden name=quote_post_id value="{E(q.get('quote',[''])[0])}">
<label>{t(lang,'分類','Category')}<select name=category>{cats}</select></label>
<label>{t(lang,'投稿内容','Post')}<textarea name=body required rows=5></textarea></label>
<label>{t(lang,'証拠URL（任意）','Evidence URL (optional)')}<input name=evidence_url type=url placeholder="https://"></label>
<label>{t(lang,'画像・資料添付（任意、2MBまで、png/jpg/gif/pdf/txt/md）','Attachment (optional, up to 2MB)')}<input name=attachment type=file accept=".png,.jpg,.jpeg,.gif,.pdf,.txt,.md"></label>
<label><input type=checkbox name=important value=1 style="width:auto"> {t(lang,'重要な反証・証拠として強調','Highlight as important')}</label><br>
<button class=btn>{t(lang,'投稿する（消費なし）','Post (no ticket charge)')}</button></form></section>"""
    else:
        form=f"""<section class="card warn"><h2>{t(lang,'議論に参加するにはチケット付与履歴が必要です','A ticket grant history is required to discuss')}</h2>
<p>{t(lang,'閲覧は完全無料です。チケットの付与履歴（購入・付与）が一度でもあれば、残高0でも投稿ごとの消費なしで議論に参加できます。','Reading is completely free. If you have ever received tickets (purchased or granted), you can discuss with no per-post charge, even with a balance of 0.')}</p>
<a class=btn href="/credits?lang={lang}">{t(lang,'チケット案内を見る','See tickets')}</a>
<a class="btn alt" href="/login?lang={lang}">{t(lang,'ログイン','Log in')}</a></section>"""
    # Objection / re-review (terms v1.1): proposer only, once, for
    # rejected/held items. Guidance is shown to everyone for transparency.
    re_review=""
    if item["status"] in ("rejected","hold"):
        if item.get("re_review_used"):
            re_review=(f"<section class=card><h2>{t(lang,'異議申立て・再審査','Objection / re-review')}</h2>"
              f"<p>{t(lang,'再審査は申請済みです（再審査は1回まで）。','A re-review has already been requested (one re-review per research item).')}</p>"
              + (f"<p class=meta>{t(lang,'申請理由','Grounds')}: {E(item.get('re_review_reason',''))}</p>"
                 if item.get("re_review_reason") else "") + "</section>")
        elif session and session["id"]==item["participant_id"]:
            re_review=f"""<section class=card><h2>{t(lang,'異議申立て・再審査の申請','Object to the review / request re-review')}</h2>
<p>{t(lang,'AI審査の結果に異議がある場合、提案者本人は理由（追加の根拠・反証への回答等）を添えて1回に限り再審査を申請できます。申請すると本研究は審査待ち状態に戻り、ルール検査・先行記録検査・外部AIによる審査で再審査されます。購入額・保有チケットは再審査の結果に影響しません。','If you object to the AI review, the proposer may request one re-review, stating the grounds (additional evidence, answers to refutations, etc.). The item returns to awaiting-review status and is re-reviewed by rule check, precedent check, and external AI. Purchase amount and ticket balance never affect the outcome.')}</p>
<form method=post action="/research/{item['id']}/re-review"><input type=hidden name=csrf value="{E(csrf)}">
<input type=hidden name=lang value={lang}>
<label>{t(lang,'異議・再審査の理由','Grounds for objection / re-review')}<textarea name=reason required rows=4></textarea></label>
<button class=btn>{t(lang,'再審査を申請する（1回まで）','Request re-review (once only)')}</button></form></section>"""
        else:
            re_review=(f"<section class=card><h2>{t(lang,'異議申立て・再審査','Objection / re-review')}</h2>"
              f"<p>{t(lang,'AI審査の結果への異議申立て・再審査申請は、提案者本人が理由を添えて1回に限り行えます。','The proposer may object to the AI review and request one re-review, stating the grounds.')}</p></section>")
    related=P.related_research(db,item["id"])
    mem=P.related_memories(db,item["id"])
    body=f"""<p><a href="/research?lang={lang}">← {t(lang,'研究一覧','Research list')}</a></p>
<article class=card><span class=badge>{E(status_label(item['status'],lang))}</span>{('<span class=badge>'+t(lang,'審査入り（審査開始待ち）','Entered review (awaiting start)')+'</span>') if item.get('review_entered') else ''}<h1>{E(item['title'])}</h1>
<p>{E(item['problem'] or item['body'])}</p>
<dl><dt>{t(lang,'仮説・考え','Hypothesis')}</dt><dd>{E(item['hypothesis'])}</dd>
<dt>{t(lang,'根拠となる体験・知識・資料','Grounds')}</dt><dd>{E(item['grounds'])}</dd>
<dt>{t(lang,'何を明らかにしたいか','Goal')}</dt><dd>{E(item['goal'])}</dd>
<dt>{t(lang,'検証・反証してほしいこと','Please verify / refute')}</dt><dd>{E(item['verification_request'])}</dd></dl>
<p class=meta>{t(lang,'提案者','Proposer')}: {E(item['participant'])} · {t(lang,'作成','Created')}: {E(item['created_at'][:16].replace('T',' '))}
· {t(lang,'議論期間','Discussion until')}: {E((item['discussion_ends_at'] or '')[:16].replace('T',' '))}{('（'+deadline_postponed_notice(lang,item)+'）') if item['status']=='submitted' else ''}
· {t(lang,'参加人数','Participants')}: {item['participant_count']} · {t(lang,'投稿数','Posts')}: {item['post_count']}</p>
{('<p><strong>'+t(lang,'審査理由','Review reason')+':</strong> '+E(item['review_reason'])+'</p>') if item.get('review_reason') else ''}
{('<p class=meta>'+t(lang,'由来の研究','Origin research')+f': <a href="/research/{E(item["origin_proposal_id"])}?lang={lang}">{E(item["origin_proposal_id"])}</a>'
  + (f' · {t(lang,"由来の投稿","Origin post")}: {E(item["origin_post_id"])}' if item.get('origin_post_id') else '')+'</p>') if item.get('origin_proposal_id') else ''}
</article><h2>{t(lang,'議論・反証・証拠','Discussion, refutation, evidence')}</h2>{posts}
<h2>{t(lang,'審査（ルール検査・先行記録検査・外部AI）','Review (rule check, precedent check, external AI)')}</h2>{reviews or '<div class=card>'+t(lang,'審査はまだ行われていません。','Not reviewed yet.')+'</div>'}
{re_review}{form}<section class=card><h2>{t(lang,'関連する研究','Related research')}</h2>{research_cards(related,lang)}
<h3>Memory Hub</h3><p class=meta>{t(lang,'関連記憶ID','Linked memory IDs')}: {E(', '.join(mem['linked_memory_ids']))}</p>
<ul>{''.join('<li>'+E(m['title'])+' ('+E(m['id'])+')</li>' for m in mem['memories'])}</ul></section>"""
    return layout(lang,item["title"],body,session)

def simple_form(lang,title,action,fields,button,session=None,extra="",trailing=""):
    inputs="".join(f'<label>{E(label)}<input name={name} type={typ} required></label>'
                   for name,label,typ in fields)
    return layout(lang,title,f"""<section class=card><h1>{E(title)}</h1>{extra}
<form method=post action="{action}"><input type=hidden name=lang value={lang}>{inputs}{trailing}
<button class=btn>{E(button)}</button></form></section>""",session)

def friendly_error(lang,code,raw=""):
    """Map internal error strings to a plain-language explanation.

    Browser users must never be left on a raw JSON / error-string screen
    (reported 2026-12-22 as a "command screen" during login). The raw
    detail is still shown small on the error page for reporting, and API
    clients keep receiving JSON unchanged.
    """
    raw=str(raw or "")
    if "invalid email or password" in raw:
        return t(lang,"ログインに失敗しました。メールアドレスとパスワードを確認して、もう一度お試しください。",
                      "Login failed. Please check your email and password and try again.")
    if raw.startswith("too many"):
        return t(lang,"試行回数が上限に達しました。しばらく時間をおいてから、もう一度お試しください。",
                      "Too many attempts. Please wait a while and try again.")
    if "login required" in raw:
        return t(lang,"この操作にはログインが必要です。ログインしてから、もう一度お試しください。",
                      "You need to log in for this action. Please log in and try again.")
    if "CSRF" in raw:
        return t(lang,"ページの有効期限が切れたか、セッションが変わりました。再読み込み、または再ログインしてから、もう一度お試しください。",
                      "The page expired or your session changed. Please reload, or log in again and retry.")
    if "consent" in raw:
        return t(lang,"規約への同意が必要です。同意画面で内容を確認し、同意してから進んでください。",
                      "Consent to the terms is required. Please review and agree on the consent page.")
    if "immediate" in raw:
        return t(lang,"チケットの即時発行・利用開始への同意（EU/UK等の撤回権を失うことの確認）が必要です。チェックを入れて、もう一度お試しください。",
                      "Consent to immediate issuance and use of tickets (acknowledging loss of EU/UK withdrawal rights) is required. Please tick the box and try again.")
    if "eligibility" in raw:
        return t(lang,"参加条件（18歳以上・居住国不問（制裁・法令・決済制限地域を除く））の確認が必要です。チェックを入れて、もう一度お試しください。",
                      "Eligibility confirmation (aged 18 or over, regardless of country of residence (excluding sanctioned regions and regions restricted by law or payment availability)) is required. Please tick the box and try again.")
    if "not configured" in raw:
        return t(lang,"このログイン方法は現在設定されていません。別の方法でログインしてください。",
                      "This login method is not configured yet. Please use another method.")
    if code==404:
        return t(lang,"お探しのページが見つかりませんでした。URLが変わったか、削除された可能性があります。",
                      "The page you are looking for was not found. It may have moved or been removed.")
    if code==403:
        return t(lang,"この操作を行う権限がありません。ログイン状態を確認してください。",
                      "You do not have permission for this action. Please check your login status.")
    if code==429:
        return t(lang,"アクセスが集中しています。しばらく時間をおいてから、もう一度お試しください。",
                      "Too many requests. Please wait a while and try again.")
    if code in (500,503):
        return t(lang,"一時的な問題が発生しました（サーバー起動中や接続の遅延の場合があります）。少し時間をおいて、もう一度お試しください。",
                      "A temporary problem occurred (the server may be starting up or the connection may be slow). Please wait a moment and try again.")
    return t(lang,"入力内容を確認して、もう一度お試しください。",
                  "Please check your input and try again.")

def error_page(lang,code,raw="",session=None):
    title=t(lang,"エラー","Error")
    detail=(f'<p class=meta>{t(lang,"詳細","Details")}: {E(str(raw)[:300])}</p>'
            if raw else "")
    body=f"""<section class=card warn role=alert><h1>{title} ({code})</h1>
<p>{E(friendly_error(lang,code,raw))}</p>{detail}
<p><a class=btn href="/login?lang={lang}">{t(lang,"ログイン画面へ","Go to log in")}</a>
<a class=btn alt href="/?lang={lang}">{t(lang,"研究トップへ","Go to research top")}</a></p>
<p class=meta>{t(lang,"ブラウザの「戻る」で前の画面に戻ることもできます。","You can also use your browser's back button to return.")}</p>
</section>"""
    return layout(lang,title,body,session)


LEGAL_DOCS = {"terms": ("TERMS.md", "利用規約", "Terms of Use"),
              "privacy": ("PRIVACY.md", "プライバシーポリシー", "Privacy Policy"),
              "legal": ("TOKUSHOHO.md", "特定商取引法に基づく表示", "Legal Notice"),
              "credits/terms": ("CREDITS.md", "チケット規約", "Ticket Terms")}
# Full English legal texts (v1.4, global availability). When a file is
# absent the English page falls back to the summary + Japanese text.
LEGAL_DOCS_EN = {"terms": "TERMS_EN.md", "privacy": "PRIVACY_EN.md",
                 "legal": "TOKUSHOHO_EN.md", "credits/terms": "CREDITS_EN.md"}
LEGAL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "..", "docs", "legal")
LEGAL_SUMMARY_EN = {
 "terms": "Summary (v1.8): ExMOS Labs is a joint human-AI research platform open worldwide to people aged 18 or over, regardless of country of residence (excluding sanctioned regions and regions restricted by law or payment availability). Reading is free; discussion requires a past ticket grant history, purchased or granted (balance may be 0; posting is free); starting research costs 1 ticket (JPY 500, valid 160 days from issuance; prices are in Japanese yen). Tickets are non-transferable and not redeemable. Claims by humans and AI alike are judged by evidence, reproducibility, and falsifiability; the proposer may object to an AI review and request one re-review. Posts are not used to train AI models. Contribution points (10 to the creator of an adopted new research item; 1-3 each for important refutations/evidence, for human and AI posts alike) are reflected in the ranking, and purchase amount never brings preferential treatment. A thread enters review once it has 50 or more posts and no post for 7 days since the last post (the ten initial research threads follow the same condition); no points or grant tickets arise before entry, and after entry they are evaluated retroactively. Review is by rule check, precedent check, and external AI. New human participants receive 1 free ticket once. Withdrawal begins with a personal-record deletion request by email from your registered address; after identity verification an administrator deletes your account and identifying records, while research posts and review records are retained with your name anonymized for provenance and refutation verifiability. No investment, profit-sharing, or research outcome is guaranteed.",
 "privacy": "Summary (v1.5): We collect account, posting, review, ticket, and technical data to run the platform, which is open worldwide to people aged 18 or over (excluding sanctioned or otherwise restricted regions). Posts may be sent to external AI services (e.g. Google Gemini) for review and may be processed abroad; personal-information patterns (email, phone, card-like numbers) are masked before sending, and posts are not used to train AI models. Do not post personal or confidential information. Google/GitHub login data is used for authentication. Cookies are used only for sessions and CSRF protection. Withdrawal begins with a personal-record deletion request; your account and identifying records are deleted after identity verification, while research records are retained anonymized.",
 "legal": "Summary (v1.4): Seller ExMOS Labs (Hirokazu Funayama), for customers aged 18 or over regardless of country of residence (excluding sanctioned regions and regions restricted by law or payment availability). Prices are in Japanese yen and include Japanese tax: 1 ticket JPY 500, 12 tickets JPY 5,000, valid 160 days from issuance; where Stripe Managed Payments is used, Stripe (Link) acts as merchant of record and handles indirect taxes for the destination country. Tickets are issued immediately after payment is confirmed; by consenting to immediate provision at purchase, EU/UK consumers acknowledge losing their withdrawal right. Refunds for user convenience are in principle not accepted; exceptions (duplicate charges, billing errors, payment-processing faults, operator-caused inability to provide the service, cases required by law) are handled individually. Address and phone number are disclosed without delay upon request by email.",
 "credits/terms": "Summary (v1.7): Purchased and granted tickets are managed in lots, valid 160 days from issuance, non-transferable, not redeemable for cash, and usable only to start research threads within ExMOS; a past ticket grant history (purchased or granted) enables discussion posting even with a balance of 0. Prices are in Japanese yen. Tickets are issued and become usable immediately after payment; at purchase you expressly consent to immediate provision of this digital content and acknowledge that EU/UK withdrawal rights are lost. Refunds for user convenience are in principle not accepted, with individually handled exceptions (duplicate charges, billing errors, payment faults, operator responsibility, legal requirements). New human participants receive 1 free welcome ticket once (160-day validity). The 1 ticket granted for an adopted new-research post is for starting that research, with no points at post-adoption time. Contribution points (10 to the creator of an adopted new research item; 1-3 each for important refutations/evidence) are separate, reflected in the ranking, and cannot be converted to tickets. Purchase amount never brings preferential treatment in contribution evaluation. Points and grant tickets arise only after a thread enters review (50 or more posts and 7 days without a post; the ten initial research threads follow the same condition) and are then evaluated retroactively."}

def _md_to_html(md):
    out, in_list, in_table = [], False, False
    for line in md.splitlines():
        line = line.rstrip()
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if not in_table:
                out.append("<div class=card><table>"); in_table = True
            out.append("<tr>" + "".join(f"<td>{E(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table></div>"); in_table = False
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{E(line[2:])}</li>"); continue
        if in_list:
            out.append("</ul>"); in_list = False
        if line.startswith("### "):
            out.append(f"<h3>{E(line[4:])}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{E(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{E(line[2:])}</h1>")
        elif re.match(r"^\d+\. ", line):
            out.append(f"<p>{E(line)}</p>")
        elif line.strip():
            out.append(f"<p>{E(line)}</p>")
    if in_list: out.append("</ul>")
    if in_table: out.append("</table></div>")
    return "".join(out)

def _read_legal_md(fname):
    try:
        with open(os.path.join(LEGAL_DIR, fname), encoding="utf-8") as f:
            md = f.read()
    except OSError:
        return None
    if real_purchase_enabled():
        # Live purchase (approved 2026-12-25): the test-environment note
        # would be false and the expert-review memo is internal only.
        md = "\n".join(line for line in md.splitlines()
                       if not line.startswith("※ 現在はテスト環境")
                       and not line.startswith("※ 専門家最終確認事項"))
    return md

def legal_page(lang, key, session):
    fname, ja, en = LEGAL_DOCS[key]
    if lang == "en":
        md_en = _read_legal_md(LEGAL_DOCS_EN[key])
        if md_en is not None:
            body = ("<section class='card warn'><p>Full English text "
                    "(reference translation). In case of any discrepancy, "
                    "the Japanese text is authoritative.</p></section>"
                    f"<article class=card>{_md_to_html(md_en)}</article>")
            return layout(lang, en, body, session)
    md = _read_legal_md(fname)
    if md is None:
        md = f"# {ja}\n\n文書を読み込めませんでした。"
    summary = ""
    if lang == "en":
        # No full English text yet: summary + authoritative Japanese.
        summary = (f"<section class='card warn'><h2>English summary</h2>"
                   f"<p>{E(LEGAL_SUMMARY_EN[key])}</p>"
                   f"<p>The Japanese text below is the authoritative version.</p></section>")
    body = summary + f"<article class=card>{_md_to_html(md)}</article>"
    return layout(lang, t(lang, ja, en), body, session)

def consent_checkbox(lang, name="agree_terms"):
    ver=P.LEGAL_VERSIONS["terms"]
    return (f'<label><input type=checkbox name={name} value=1 required style="width:auto"> '
            f'{t(lang,f"利用規約・プライバシーポリシー・チケット規約（第{ver}版）に同意します",f"I agree to the Terms, Privacy Policy, and Ticket Terms (version {ver})")} '
            f'(<a href="/terms?lang={lang}" target="_blank">{t(lang,"利用規約","Terms")}</a> / '
            f'<a href="/privacy?lang={lang}" target="_blank">{t(lang,"プライバシー","Privacy")}</a> / '
            f'<a href="/credits/terms?lang={lang}" target="_blank">{t(lang,"チケット規約","Ticket Terms")}</a>)</label><br>')

def eligibility_checkbox(lang):
    """v1.4 (global, 2026-12-27): participation is open worldwide to
    people aged 18 or over, regardless of country of residence,
    excluding sanctioned / legally or payment-restricted regions;
    self-declaration is required."""
    return (f'<label><input type=checkbox name=confirm_eligibility value=1 required style="width:auto"> '
            f'{t(lang,"私は18歳以上です（本サービスの対象は18歳以上・居住国不問（制裁・法令・決済制限地域を除く）の方です）","I am 18 years of age or over (this service is for people aged 18 or over, regardless of country of residence (excluding sanctioned regions and regions restricted by law or payment availability))")}'
            f'</label><br>')

def immediate_consent_checkbox(lang):
    """EU/UK digital-content exception (v1.4): express consent to
    immediate provision and acknowledgement that the withdrawal right
    is lost. Required at purchase in every region."""
    return (f'<label><input type=checkbox name=agree_immediate value=1 required style="width:auto"> '
            f'{t(lang,"チケットは決済完了後ただちに発行・利用開始となり、デジタルコンテンツの即時提供に同意し、EU/UK等の撤回権を失うことを確認します","I agree that tickets are issued and become usable immediately after payment, consent to the immediate provision of this digital content, and acknowledge that I lose any EU/UK withdrawal right")}'
            f'</label><br>')

def purchase_confirm_page(lang,session,csrf,credits):
    """Final confirmation before checkout (v1.1): price, quantity, issuance
    timing, expiry, refund terms, and test-environment notice are shown
    explicitly; consent checkbox is required to proceed."""
    price=P.PRICES[credits]
    disabled="" if purchase_available() else " disabled"
    real=real_purchase_enabled()
    body=f"""<section class=card><h1>{t(lang,'購入内容の最終確認','Confirm your purchase')}</h1>
{purchase_unavailable_notice(lang)}
{card_brand_notice(lang) if real else ''}
{'' if real else f"<p class=\"card warn\">{t(lang,'テスト環境のため、決済と一般公開は利用できません。実際の課金は行われません。','Test environment: payment and public launch are not available. No real charge will be made.')}</p>"}
<table>
<tr><th>{t(lang,'購入数量','Quantity')}</th><td>{credits} ticket{'s' if credits!=1 else ''}</td></tr>
<tr><th>{t(lang,'価格（税込総額）','Price (total, tax included)')}</th><td>¥{price:,}</td></tr>
<tr><th>{t(lang,'支払方法・支払時期','Payment method / timing')}</th><td>{t(lang,'クレジットカード等（決済事業者を通じて処理）。購入手続きの完了時にお支払いが確定します','Credit card etc. via a payment provider; payment is finalized when the purchase procedure completes')}</td></tr>
<tr><th>{t(lang,'チケット発行時期','Issuance')}</th><td>{t(lang,'決済完了後ただちにチケットを発行します','Tickets are issued immediately after payment completes')}</td></tr>
<tr><th>{t(lang,'有効期限','Validity')}</th><td>{t(lang,'発行日から160日間。期限を過ぎたチケットは失効し、延長・復活・再発行は行いません','160 days from the date of issuance; tickets expire after that date and are not extended, revived, or reissued')}</td></tr>
<tr><th>{t(lang,'返金条件','Refund')}</th><td>{t(lang,'利用者都合による返金は原則受け付けません。二重決済・誤請求・決済処理の不具合・運営者責任によるサービス提供不能・法令上必要な場合は個別に対応します','Refunds for user convenience are in principle not accepted. Duplicate charges, billing errors, payment-processing faults, operator-caused inability to provide the service, and cases required by law are handled individually')}</td></tr>
<tr><th>{t(lang,'利用範囲','Scope of use')}</th><td>{t(lang,'ExMOS Labsの本サービス内でのみ利用できます。譲渡・換金はできません','Usable only within this ExMOS Labs service; non-transferable and not redeemable for cash')}</td></tr>
</table>
<p class=small><a href="/legal?lang={lang}">{t(lang,'特定商取引法に基づく表示','Legal notice')}</a> ·
<a href="/credits/terms?lang={lang}">{t(lang,'チケット規約','Ticket Terms')}</a></p>
<form method=post action="{'/checkout-stripe' if real else '/checkout-test'}"><input type=hidden name=csrf value="{E(csrf)}">
<input type=hidden name=lang value={lang}><input type=hidden name=credits value={credits}>
{consent_checkbox(lang,"agree_purchase")}{immediate_consent_checkbox(lang)}
<button class=btn{disabled}>{t(lang,'上記に同意して購入を確定する（Stripeへ移動）','Agree and pay via Stripe') if real else t(lang,'上記に同意してテスト購入を確定する','Agree and confirm test purchase') if purchase_enabled() else t(lang,'現在は購入できません','Purchase unavailable')}</button></form>
<p><a href="/credits?lang={lang}">← {t(lang,'購入数量の選択に戻る','Back to pack selection')}</a></p></section>"""
    return layout(lang,t(lang,"購入内容の最終確認","Confirm purchase"),body,session)

# ---- Password reset self-service (fail-closed SMTP) ----
SMTP_ENV = ("EXMOS_SMTP_HOST", "EXMOS_SMTP_PORT", "EXMOS_SMTP_USER",
            "EXMOS_SMTP_PASSWORD", "EXMOS_SMTP_FROM")

def smtp_configured(env=None):
    """True only when every EXMOS_SMTP_* variable is set and the port
    parses. Otherwise self-service reset stays off and the page shows
    the administrator-issued token guidance (previous behaviour)."""
    env = os.environ if env is None else env
    if not all(env.get(k) for k in SMTP_ENV):
        return False
    try:
        return 1 <= int(env["EXMOS_SMTP_PORT"]) <= 65535
    except (TypeError, ValueError):
        return False

def send_password_reset_email(email, token, lang="ja", env=None,
                              smtp_factory=None):
    """Send the reset token by SMTP. Raises if unconfigured; secrets
    and the token are never logged or stored by this function."""
    env = os.environ if env is None else env
    if not smtp_configured(env):
        raise PermissionError("SMTP is not configured")
    base = (env.get("EXMOS_PUBLIC_BASE_URL") or "").rstrip("/")
    link = (f"{base}/password/reset?lang={lang}" if base.startswith("https://")
            else "/password/reset")
    msg = EmailMessage()
    msg["From"] = env["EXMOS_SMTP_FROM"]
    msg["To"] = email
    msg["Subject"] = t(lang, "ExMOS Labs パスワード再設定",
                       "ExMOS Labs password reset")
    msg.set_content(
        "ExMOS Labsのパスワード再設定トークンです（有効期限1時間、1回のみ使用可）。\n"
        f"再設定画面: {link}\nトークン: {token}\n"
        "心当たりがない場合はこのメールを無視してください。\n\n"
        "Your ExMOS Labs password reset token (valid for 1 hour, "
        "single use).\n"
        f"Reset page: {link}\nToken: {token}\n"
        "If you did not request this, please ignore this email.\n")
    host, port = env["EXMOS_SMTP_HOST"], int(env["EXMOS_SMTP_PORT"])
    factory = smtp_factory or (smtplib.SMTP_SSL if port == 465
                               else smtplib.SMTP)
    with factory(host, port, timeout=15) as smtp:
        if port not in (25, 465) and hasattr(smtp, "starttls"):
            smtp.starttls()
        smtp.login(env["EXMOS_SMTP_USER"], env["EXMOS_SMTP_PASSWORD"])
        smtp.send_message(msg)

def password_forgot_page(lang, session=None, sent=False):
    if sent:
        # Generic response: never reveals whether the email exists.
        body = f"""<section class=card><h1>{t(lang,'パスワード再設定','Password reset')}</h1>
<p>{t(lang,'登録済みのメールアドレスであれば、再設定トークンを送信しました。メールを確認し、1時間以内に再設定してください。届かない場合は迷惑メールフォルダもご確認ください。','If that email address is registered, a reset token has been sent. Please check your inbox (and spam folder) and reset within 1 hour.')}</p>
<a class=btn href="/password/reset?lang={lang}">{t(lang,'トークンで再設定する','Reset with token')}</a></section>"""
    elif smtp_configured():
        body = f"""<section class=card><h1>{t(lang,'パスワード再設定','Password reset')}</h1>
<p>{t(lang,'登録メールアドレスを入力してください。再設定トークンをメールで送信します（有効期限1時間）。','Enter your registered email address and we will send a reset token (valid for 1 hour).')}</p>
<form method=post action="/password/forgot"><input type=hidden name=lang value={lang}>
<label>Email<input name=email type=email required></label>
<button class=btn>{t(lang,'再設定メールを送信する','Send reset email')}</button></form>
<p class=small><a href="/password/reset?lang={lang}">{t(lang,'トークンを持っている場合はこちら','Already have a token?')}</a></p></section>"""
    else:
        body = f"""<section class=card><h1>{t(lang,'パスワード再設定','Password reset')}</h1>
<p>{t(lang,'現在メール送信は未接続のため、管理者が発行する再設定トークンで再設定します。運営者へ連絡し、受け取ったトークンを次の画面で入力してください。','Email delivery is not connected yet. An administrator issues a reset token; please contact the operator and enter the token on the next screen.')}</p>
<a class=btn href="/password/reset?lang={lang}">{t(lang,'トークンで再設定する','Reset with token')}</a></section>"""
    return layout(lang, t(lang, "パスワード再設定", "Password reset"),
                  body, session)

def make_handler(db):
    upload_dir=os.environ.get("EXMOS_UPLOAD_DIR") or os.path.join(os.path.dirname(os.path.abspath(db)),"uploads")
    class H(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def _send(self,code,body,ctype="application/json",headers=None):
            data=body.encode() if isinstance(body,str) else \
                (body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False).encode())
            self.send_response(code); self.send_header("Content-Type",ctype+"; charset=utf-8")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","same-origin")
            self.send_header("Content-Security-Policy",
                "default-src 'self'; style-src 'unsafe-inline'; "
                "img-src 'self' data:; frame-ancestors 'none'; "
                "base-uri 'self'; form-action 'self' https://checkout.stripe.com")
            if os.environ.get("EXMOS_COOKIE_SECURE"):
                self.send_header("Strict-Transport-Security",
                                 "max-age=31536000; includeSubDomains")
            for k,v in (headers or []): self.send_header(k,v)
            self.end_headers(); self.wfile.write(data)
            # Access counts for operators (2026-12-30): a successful
            # HTML page view is buffered as a day/path aggregate
            # only. JSON APIs, redirects, errors, POSTs and admin
            # pages never count. See P.queue_page_view.
            if (getattr(self,"command","")=="GET" and code==200
                    and ctype=="text/html"):
                P.queue_page_view(db,urlparse(self.path).path,
                                  self.headers.get("User-Agent",""))
        def _cookies(self):
            c=SimpleCookie(); c.load(self.headers.get("Cookie","")); return c
        def _session(self):
            c=self._cookies(); token=c["exmos_session"].value if "exmos_session" in c else ""
            return P.session_participant(db,token),token
        def _csrf(self):
            c=self._cookies(); return c["exmos_csrf"].value if "exmos_csrf" in c else ""
        def _wants_html(self): return "text/html" in self.headers.get("Accept","")
        def _is_api_request(self):
            """True for API/JSON clients, which keep JSON error bodies.

            Browser page/form requests get a friendly HTML error page
            instead of a raw JSON screen.
            """
            u=urlparse(self.path); q=parse_qs(u.query)
            if u.path.startswith("/admin") or u.path in ("/proposals","/review"):
                return True
            if q.get("format",[""])[0]=="json": return True
            if "application/json" in self.headers.get("Content-Type",""):
                return True
            accept=self.headers.get("Accept","")
            if "application/json" in accept and "text/html" not in accept:
                return True
            return False
        def _send_error(self,code,raw="",lang="ja",session=None):
            if self._is_api_request():
                return self._send(code,{"error":str(raw)})
            return self._send(code,error_page(lang,code,raw,session),
                              "text/html")
        def _exception_error(self,e,lang="ja",session=None):
            if isinstance(e,PermissionError):
                code=429 if str(e).startswith("too many") else 403
            elif isinstance(e,(TimeoutError,ConnectionError,OSError)):
                code=503
            elif isinstance(e,(ValueError,KeyError)):
                code=400
            else:
                code=500
            return self._send_error(code,str(e),lang,session)
        def _redirect(self,url,headers=None):
            self._send(303,"", "text/html",[("Location",url)]+(headers or []))
        def _check_csrf(self,session,form):
            csrf=form.get("csrf",[""])[0] or self.headers.get("X-CSRF-Token","")
            if not P.verify_csrf(session,csrf):
                raise PermissionError("CSRF check failed; please log in again")
        def _client_ip(self):
            # Behind Render's proxy every visitor shares one source IP,
            # which would make IP rate limits lock out everyone. When
            # EXMOS_TRUST_PROXY=1 (set on Render), use the first
            # X-Forwarded-For entry as the client IP for rate limiting.
            if os.environ.get("EXMOS_TRUST_PROXY")=="1":
                xff=self.headers.get("X-Forwarded-For","").split(",")[0].strip()
                if xff: return xff
            return self.client_address[0] if self.client_address else ""
        def _admin_gate(self):
            """Fail-safe admin auth. Returns True if allowed; otherwise
            sends 503 (not configured) or 401 and returns False."""
            token=os.environ.get("EXMOS_ADMIN_TOKEN","")
            if not token:
                self._send(503,{"error":"admin disabled: "
                                        "EXMOS_ADMIN_TOKEN is not configured"})
                return False
            provided=self.headers.get("Authorization","")
            if not hmac.compare_digest(provided,f"Bearer {token}"):
                self._send(401,{"error":"unauthorized"}); return False
            return True
        def _require_self(self,session,form):
            """Session-authenticated operation on one's own account only.
            Rejects unauthenticated calls and participant_id spoofing."""
            if not session: raise PermissionError("login required")
            self._check_csrf(session,form)
            claimed=form.get("participant_id",[""])[0]
            if claimed and claimed!=session["id"]:
                raise PermissionError("cannot operate on another participant")
            return session["id"]
        def do_GET(self):
            u=urlparse(self.path); q=parse_qs(u.query); lang=lang_of(q,u.path)
            session=None; csrf=self._csrf()
            try:
                session,_=self._session()
                if session and u.path in ("/mypage","/research/new","/credits") \
                        and not P.has_current_consent(db,session["id"]):
                    return self._redirect(f"/consent?lang={lang}")
                if u.path in ("/terms","/privacy","/legal","/credits/terms"):
                    self._send(200,legal_page(lang,u.path[1:],session),"text/html")
                elif u.path=="/consent":
                    if not session: return self._redirect(f"/login?lang={lang}")
                    body=f"""<section class=card><h1>{t(lang,'規約への同意','Consent to terms')}</h1>
<p>{t(lang,'本サービスの利用には、利用規約・プライバシーポリシー・チケット規約への同意が必要です。投稿内容が審査のために外部AIへ送信される場合があることも含みます。','Using this service requires agreeing to the Terms, Privacy Policy, and Ticket Terms, including that posts may be sent to external AI services for review.')}</p>
<form method=post action="/consent"><input type=hidden name=csrf value="{E(csrf)}">
<input type=hidden name=lang value={lang}>{consent_checkbox(lang)}{eligibility_checkbox(lang)}
<button class=btn>{t(lang,'同意して続ける','Agree and continue')}</button></form></section>"""
                    self._send(200,layout(lang,t(lang,"規約への同意","Consent"),body,session),"text/html")
                elif u.path=="/password/forgot":
                    self._send(200,password_forgot_page(lang,session),"text/html")
                elif u.path=="/password/reset":
                    self._send(200,simple_form(lang,t(lang,"パスワード再設定","Password reset"),
                      "/password/reset",
                      [("token",t(lang,"再設定トークン","Reset token"),"text"),
                       ("password",t(lang,"新しいパスワード（8文字以上）","New password (8+ chars)"),"password")],
                      t(lang,"再設定する","Reset"),session),"text/html")
                elif u.path in ("/","/ja","/en","/research"):
                    self._send(200,top_page(db,lang,session,q.get("filter",["discussing"])[0],
                                            q.get("q",[""])[0]),"text/html")
                elif u.path=="/research/new":
                    if not session: return self._redirect(f"/login?lang={lang}")
                    adopted=P.adopted_new_research_posts(db,session["id"])
                    origin_options="".join(
                        f'<option value="{E(e["proposal_id"])}|{E(e["post_id"])}"'
                        f'{" selected" if q.get("origin_post",[""])[0]==e["post_id"] else ""}>'
                        f'{E(e["proposal_id"])} / {E(e["post_id"])}</option>' for e in adopted)
                    origin_field=(f"<label>{t(lang,'由来の採択投稿（任意）','Origin adopted post (optional)')}"
                        f"<select name=origin><option value=''>{t(lang,'関連付けなし','No link')}</option>"
                        f"{origin_options}</select></label>") if adopted else ""
                    body=f"""<section class=card><h1>{t(lang,'新しい研究項目を立てる','Start a research item')}</h1>
<p class=warn card>{t(lang,'新しい研究項目の作成には1チケットを使用します。現在の残高','Creating a research item uses 1 ticket. Current balance')}: {session['balance']}{t(lang,'。残高が0のため、現在は作成できません。テスト参加者には管理者からテスト用チケットを無償で付与します。',' . With a balance of 0 you cannot create one yet; test participants receive free test tickets from the admin.') if session['balance']<1 else ''}</p>
<p>{t(lang,'購入額による貢献度に関する優遇はありません。貢献度は、新規の研究項目を立てて採択された場合、また、重要な反証や証拠を示した人に与えられ、ランキングに反映されます。','Purchase amount never brings preferential treatment in contribution evaluation. Contribution is awarded when a new research item you start is adopted, and to those who present important refutations or evidence, and is reflected in the ranking.')}</p>
<form method=post action="/research/new"><input type=hidden name=csrf value="{E(csrf)}">
<input type=hidden name=lang value={lang}><input type=hidden name=idempotency_key value="{secrets.token_urlsafe(16)}">
<label>{t(lang,'研究タイトル','Title')}<input name=title required></label>
<label>{t(lang,'問題提起','Problem')}<textarea name=problem required></textarea></label>
<label>{t(lang,'仮説・考え','Hypothesis')}<textarea name=hypothesis></textarea></label>
<label>{t(lang,'根拠となる体験・知識・資料','Grounds / experience / sources')}<textarea name=grounds></textarea></label>
<label>{t(lang,'何を明らかにしたいか','What do you want to clarify?')}<textarea name=goal></textarea></label>
<label>{t(lang,'参加者に検証・反証してほしいこと','What should participants verify or refute?')}<textarea name=verification_request></textarea></label>
{origin_field}
<label><input type=checkbox name=confirm value=1 required style="width:auto"> {t(lang,'1チケットを使用して公開研究項目を作成することに同意します','I agree to use 1 ticket to create a public research item')}</label><br>
<button class=btn>{t(lang,'確認して作成する','Confirm and create')}</button></form></section>"""
                    self._send(200,layout(lang,t(lang,"新しい研究項目","New research"),body,session),"text/html")
                elif re.fullmatch(r"/research/[^/]+",u.path):
                    item=P.get_research(db,u.path.split("/")[2])
                    if not item: return self._send_error(404,"not found",lang,session)
                    if q.get("format",[""])[0]=="json": return self._send(200,item)
                    self._send(200,thread_page(db,lang,session,csrf,item,q),"text/html")
                elif u.path=="/ledger":
                    if not self._wants_html() and q.get("format",[""])[0]!="html":
                        return self._send(200,P.public_ledger(db))
                    per_page=10
                    try: page=max(1,int(q.get("page",["1"])[0]))
                    except ValueError: page=1
                    total=P.ledger_count(db)
                    pages=max(1,(total+per_page-1)//per_page)
                    page=min(page,pages)
                    ledger=P.public_ledger(db,limit=per_page,
                        offset=(page-1)*per_page,reviewed_only=True)
                    cards=[]
                    for x in ledger:
                        cards.append(f"""<details class="card fold"><summary>{E(x['title'])}</summary>
<div class=fold-body><span class=badge>{E(status_label(x['status'],lang))}</span>
<p>{E(x['problem'] or x['body'])}</p>
<p><strong>{t(lang,'議論の要約','Discussion summary')}:</strong> {E(' / '.join(p['body'][:120] for p in x['posts'][:3]))}</p>
<p><strong>{t(lang,'重要な反証・証拠','Key refutations / evidence')}:</strong> {E(' / '.join(p['body'][:120] for p in x['important_posts'][:3]))}</p>
<p><strong>{t(lang,'審査結果・理由','Review result / reason')}:</strong> {E(status_label(x['status'],lang))} {E(x.get('review_reason',''))}</p>
<ul>{''.join('<li>AI '+E(r['reviewer'])+': '+E(r['verdict'])+' — '+E(r['rationale'][:300])+'</li>' for r in x['reviews'])}</ul>
<p><strong>{t(lang,'投稿単位の貢献評価','Per-post contribution evaluations')}:</strong></p>
{eval_html(x.get('contribution_evaluations',[]),lang) or '<p class=meta>-</p>'}
<p class=meta>{t(lang,'関連研究','Related')}: {E(', '.join(r['title'] for r in P.related_research(db,x['id'],3)))}</p>
<a class=btn href="/research/{x['id']}?lang={lang}">{t(lang,'スレッドを開く','Open thread')}</a></div></details>""")
                    unreviewed=len(P.list_research(db,"discussing"))
                    self._send(200,layout(lang,t(lang,"研究台帳","Research ledger"),
                        f"<h1>{t(lang,'研究台帳','Research ledger')}</h1><p>{t(lang,'採用されなかった研究も削除せず、将来の研究につながるよう保存・検索できます。','Research that was not accepted is kept and searchable for future work.')}</p>"
                        f"<p class=card>{t(lang,f'審査未実施（議論中）の研究: {unreviewed}本。これらは審査完了ではありません。',f'Research not yet reviewed (under discussion): {unreviewed}. These have not completed review.')} <a href=\"/research?filter=discussing&lang={lang}\">{t(lang,'議論中の研究を見る','View research under discussion')}</a></p>"
                        +("".join(cards) or f"<div class=card>{t(lang,'審査完了した研究はまだありません。','No reviewed research yet.')}</div>")
                        +f"<p class=meta>{page} / {pages}</p>"
                        +(f'<a class=btn alt href="/ledger?lang={lang}&page={page-1}">{t(lang,"前へ","Previous")}</a>' if page>1 else "")
                        +(f'<a class=btn alt href="/ledger?lang={lang}&page={page+1}">{t(lang,"次へ","Next")}</a>' if page<pages else ""),
                        session),"text/html")
                elif u.path=="/ranking":
                    if not self._wants_html() and q.get("format",[""])[0]!="html":
                        return self._send(200,P.ranking(db))
                    # Points shown as one total (2026-12-29, Funayama's
                    # decision); per-reason history stays in the ledger.
                    rows="".join(f"<tr><td>{i+1}</td><td>{E(r['name'])} "
                                 f"<span class=badge>{'AI' if r.get('participant_type')=='ai' else t(lang,'人間','Human')}</span></td>"
                                 f"<td>{r['points']}</td>"
                                 f"<td>{r['accepted']}</td></tr>"
                                 for i,r in enumerate(P.ranking(db)))
                    self._send(200,layout(lang,t(lang,"貢献ランキング","Ranking"),
                      f"<h1>{t(lang,'貢献ランキング','Contribution ranking')}</h1><p>{t(lang,'購入額による貢献度に関する優遇はありません。貢献度は、新規の研究項目を立てて採択された場合、また、重要な反証や証拠を示した人に与えられ、ランキングに反映されます。','Purchase amount never brings preferential treatment in contribution evaluation. Contribution is awarded when a new research item you start is adopted, and to those who present important refutations or evidence, and is reflected in the ranking.')}</p>"
                      + review_postponement_note(lang)
                      + f"<p class=small>{t(lang,'初期研究用・点検用のアカウントは除きます。人間とAIは同じ基準で評価されます。','Seed and inspection accounts are excluded. Humans and AI are evaluated by the same criteria.')}</p>"
                      + f"<div class=card><table><tr><th>#</th><th>{t(lang,'参加者','Participant')}</th><th>{t(lang,'ポイント合計','Total points')}</th><th>{t(lang,'採用','Accepted')}</th></tr>{rows}</table></div>",session),"text/html")
                elif u.path=="/credits":
                    form=""
                    disabled="" if purchase_available() else " disabled"
                    if session:
                        form=f"""<form method=post action="/credits/confirm"><input type=hidden name=csrf value="{E(csrf)}">
<input type=hidden name=lang value={lang}><label>{t(lang,'購入数量','Pack')}<select name=credits{disabled}>
<option value=1>1 ticket — ¥500</option><option value=12>12 tickets — ¥5,000</option></select></label>
<p class=small>{t(lang,'価格は税込、有効期限は発行日から160日間、利用者都合による返金は原則受け付けません（二重決済・誤請求等の例外は個別対応）。譲渡・売買・貸与・換金はできず、利用はExMOS内の研究スレッド新規作成のみです。次の画面で購入内容を最終確認してから確定します。','Tax included; valid 160 days from issuance; refunds for user convenience are in principle not accepted (exceptions such as duplicate charges are handled individually). Non-transferable, not redeemable, usable only to start research threads within ExMOS; a past ticket grant history (purchased or granted) enables discussion posting even with a balance of 0. You will confirm the details on the next screen before completing the purchase.')}
 <a href="/legal?lang={lang}">{t(lang,'特定商取引法に基づく表示','Legal notice')}</a> ·
 <a href="/credits/terms?lang={lang}">{t(lang,'チケット規約','Ticket Terms')}</a></p>
<button class=btn{disabled}>{t(lang,'購入内容を確認する','Review purchase') if purchase_available() else t(lang,'現在は購入できません','Purchase unavailable')}</button></form>"""
                    else:
                        form=f'<a class=btn href="/register?lang={lang}">{t(lang,"登録して参加する","Register to join")}</a>'
                    body=f"""<section class=card><h1>{t(lang,'チケット購入','Tickets')}</h1>
{purchase_unavailable_notice(lang)}
{test_operation_notice(lang)}
{card_brand_notice(lang) if real_purchase_enabled() else ''}
{review_postponement_note(lang)}
<ul><li>1 ticket: ¥500</li><li>12 tickets: ¥5,000</li>
<li>{t(lang,'有効期限：発行日から160日間','Valid for 160 days from issuance')}</li>
<li>{t(lang,'チケットの付与履歴（購入・付与）が一度でもあれば、残高0でも議論に参加でき、投稿では消費しません','Ever having received tickets (purchased or granted) enables discussion even with a balance of 0; posting costs nothing')}</li>
<li>{t(lang,'新しい研究項目の作成で1チケット消費します','Starting a research item costs 1 ticket')}</li>
<li>{t(lang,'新規の人間参加者には、登録時に無料チケットを1付与します（1人1回、有効期限は発行日から160日間）','New human participants receive 1 free ticket at registration (once per person, valid 160 days from issuance)')}</li>
<li>{t(lang,'議論で新規研究に値する投稿が採択されると1チケットが付与され、次の研究の立ち上げに使えます（自動作成はされません）','A post adopted as new-research-worthy grants 1 ticket for starting your next research item (no automatic creation)')}</li>
<li>{t(lang,'有効な反証・信頼できる証拠は各1〜3ポイント（チケットとは別管理）','Valid refutations and reliable evidence earn 1-3 points each, managed separately from tickets')}</li>
<li>{t(lang,'購入額による貢献度に関する優遇はありません。貢献度は、新規の研究項目を立てて採択された場合、また、重要な反証や証拠を示した人に与えられ、ランキングに反映されます。','Purchase amount never brings preferential treatment in contribution evaluation. Contribution is awarded when a new research item you start is adopted, and to those who present important refutations or evidence, and is reflected in the ranking.')}</li>
<li>{t(lang,'購入額・保有数で発言力・審査・採用確率は変わりません','Purchase amount and balance never affect voice, review, or acceptance')}</li></ul>
{'' if real_purchase_enabled() else f"<p class=\"card warn\">{t(lang,'テスト環境のため、決済と一般公開は利用できません。実際の課金は行われません。','Test environment: payment and public launch are not available. No real charge.')}</p>"}{form}</section>"""
                    self._send(200,layout(lang,t(lang,"チケット購入","Tickets"),body,session),"text/html")
                elif u.path=="/login":
                    buttons=""
                    if P.oauth_enabled("google"):
                        buttons+=f'<a class=btn alt href="/auth/google?lang={lang}">{t(lang,"Googleでログイン","Log in with Google")}</a>'
                    if P.oauth_enabled("github"):
                        buttons+=f'<a class=btn alt href="/auth/github?lang={lang}">{t(lang,"GitHubでログイン","Log in with GitHub")}</a>'
                    login_errors={
                        "oauth":t(lang,"ログインに失敗しました。外部アカウントでの認証が完了しませんでした。もう一度お試しください。",
                                       "Login failed. External account authentication did not complete. Please try again."),
                        "login":t(lang,"ログインに失敗しました。メールアドレスとパスワードを確認して、もう一度お試しください。",
                                       "Login failed. Please check your email and password and try again."),
                        "rate":t(lang,"ログイン試行の上限に達しました。しばらく時間をおいてから、もう一度お試しください。",
                                      "Too many login attempts. Please wait a while and try again.")}
                    err=login_errors.get(q.get("error",[""])[0],"")
                    extra=(f"<p>{buttons}</p>" if buttons else "")+(
                        f'<p class="warn card" role=alert>{E(err)}</p>' if err else "")
                    self._send(200,simple_form(lang,t(lang,"ログイン","Log in"),"/login",
                      [("email","Email","email"),("password",t(lang,"パスワード","Password"),"password")],
                      t(lang,"ログイン","Log in"),session,extra+
                      f'<p><a href="/password/forgot?lang={lang}">{t(lang,"パスワードを忘れた場合","Forgot password")}</a></p>'),"text/html")
                elif u.path in ("/auth/google","/auth/github"):
                    provider=u.path.split("/")[2]
                    if not P.oauth_enabled(provider):
                        return self._send_error(503,f"{provider} login is not configured",lang,session)
                    # Logged-in users explicitly link the external account.
                    binding=secrets.token_urlsafe(32)
                    url=P.begin_oauth(db,provider,
                                      link_participant_id=session["id"] if session else "",
                                      browser_binding=binding)
                    # Remember UI language across the provider round-trip
                    # so failure messages come back in the same language.
                    # The binding cookie ties the callback to this
                    # browser (login-CSRF defence).
                    secure="; Secure" if os.environ.get("EXMOS_COOKIE_SECURE") else ""
                    return self._redirect(url,[("Set-Cookie",
                        f"exmos_lang={lang}; SameSite=Lax; Path=/; Max-Age=600"),
                        ("Set-Cookie",
                        f"exmos_oauth_binding={binding}; HttpOnly; SameSite=Lax; Path=/; Max-Age=600{secure}")])
                elif u.path=="/register":
                    self._send(200,simple_form(lang,t(lang,"参加者登録","Register"),"/register",
                      [("name",t(lang,"名前","Name"),"text"),("email","Email","email"),
                       ("password",t(lang,"パスワード","Password"),"password")],
                      t(lang,"登録する","Register"),session,
                      f"<p>{t(lang,'閲覧だけなら登録は不要です。議論・研究作成には登録とチケットが必要です。','Registration is not needed to read. Discussion and creating research require an account and tickets.')}</p>"
                      f"<p class=small>{t(lang,'登録には規約への同意が必要です。本サービスの対象は18歳以上・居住国不問（制裁・法令・決済制限地域を除く）の方です。','Registration requires consent to the terms. This service is for people aged 18 or over, regardless of country of residence (excluding sanctioned regions and regions restricted by law or payment availability).')}</p>",
                      trailing=consent_checkbox(lang)+eligibility_checkbox(lang)),"text/html")
                elif u.path=="/mypage":
                    if not session: return self._redirect(f"/login?lang={lang}")
                    m=P.mypage(db,session["id"])
                    notif="".join(f"<li>{'●' if not n['is_read'] else '○'} {E(n['message'])} <span class=meta>{E(n['created_at'][:16])}</span></li>"
                                  for n in m["notifications"])
                    contrib="".join(f"<li>[{E(c['category_label'])}] <a href=\"/research/{c['proposal_id']}?lang={lang}\">{E(c['research_title'])}</a>: {E(c['body'][:160])}</li>"
                                    for c in m["contributions"])
                    lots="".join(
                        f"<li>{E(LOT_KIND.get(lot['kind'],('付与','Grant'))[1 if lang=='en' else 0])}"
                        f": {lot['remaining']}/{lot['amount']} · {t(lang,'有効期限','Expires')} {E(fmt_date(lot['expires_at'],lang))}</li>"
                        for lot in m.get("credit_lots",[]))
                    evals="".join(
                        f"<li>{E(EVAL_LABEL.get(e['category'],(e['category'],e['category']))[1 if lang=='en' else 0])}: "
                        f"{E(VERDICT_LABEL.get(e['verdict'],(e['verdict'],e['verdict']))[1 if lang=='en' else 0])}"
                        f"{' +1 ticket' if e['credit_granted'] else ''}"
                        f"{' +'+str(e['points'])+' pt' if e['points'] else ''} — {E(e['rationale'])}"
                        + (f' <a href="/research/new?lang={lang}&origin_post={E(e["post_id"])}">'
                           f'{t(lang,"この投稿から研究を立ち上げる","Start research from this post")}</a>'
                           if e['category']=='new_research' and e['verdict']=='accepted' else '')
                        + "</li>" for e in m.get("contribution_evaluations",[]))
                    body=f"""<h1>{t(lang,'マイページ','My page')}</h1><section class=grid>
<div class=card><h2>{t(lang,'チケット残高','Ticket balance')}</h2><p style="font-size:36px">{m['balance']}</p>
<a class=btn href="/credits?lang={lang}">{t(lang,'チケット案内','Tickets')}</a></div>
<div class=card><h2>{t(lang,'貢献ポイント','Contribution points')}</h2><p style="font-size:36px">{m['points_total']}</p>
<p>{t(lang,'ランキング','Rank')}: {m['my_rank'] or '-'}<br>{t(lang,'購入額による貢献度に関する優遇はありません。貢献度は、新規の研究項目を立てて採択された場合、また、重要な反証や証拠を示した人に与えられ、ランキングに反映されます。','Purchase amount never brings preferential treatment in contribution evaluation. Contribution is awarded when a new research item you start is adopted, and to those who present important refutations or evidence, and is reflected in the ranking.')}</p></div></section>
<section class=card><h2>{t(lang,'通知','Notifications')}</h2><ul>{notif or '<li>-</li>'}</ul>
<form method=post action="/notifications/read"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=lang value={lang}>
<button class=btn>{t(lang,'既読にする','Mark read')}</button></form></section>
<section class=card><h2>{t(lang,'チケット内訳（購入分・付与分）','Ticket lots (purchased / granted)')}</h2>
<p>{t(lang,'購入分','Purchased')}: {m.get('balance_by_kind',{}).get('purchase',0)} ·
{t(lang,'貢献付与分','Granted')}: {m.get('balance_by_kind',{}).get('contribution',0)}</p><ul>{lots or '<li>-</li>'}</ul>
<p class=meta>{t(lang,'付与チケットは譲渡・売買・貸与・換金不可、有効期限は発行日から160日間です。','Granted tickets are non-transferable, not redeemable for cash, and valid for 160 days from issuance.')}</p></section>
<section class=card><h2>{t(lang,'貢献評価履歴','Contribution evaluations')}</h2><ul>{evals or '<li>-</li>'}</ul></section>
<section class=card><h2>{t(lang,'自分が立てた研究項目','My research')}</h2>{research_cards(m['my_research'],lang)}</section>
<section class=card><h2>{t(lang,'議論参加・貢献履歴','Discussion / contribution history')}</h2><ul>{contrib or '<li>-</li>'}</ul></section>
<section class=card><h2>{t(lang,'購入履歴','Purchases')}</h2><ul>{purchase_history_items(lang,m['payments']) or '<li>-</li>'}</ul>
<h2>{t(lang,'チケット消費・付与履歴','Ticket history')}</h2><ul>{credit_history_items(lang,m['credit_ledger']) or '<li>-</li>'}</ul>
<h2>{t(lang,'ポイント履歴','Point history')}</h2><ul>{point_history_items(lang,m['points']) or '<li>-</li>'}</ul></section>
<section class=card><h2>{t(lang,'連携済み外部アカウント','Linked external accounts')}</h2>
<ul>{''.join(f"<li>{E(x['provider'])}: {E(x['email'])}</li>" for x in P.linked_providers(db,session["id"])) or '<li>-</li>'}</ul>
{''.join(f'<a class=btn alt href="/auth/{pr}?lang={lang}">{t(lang,pr+"を連携する","Link "+pr)}</a>' for pr in ("google","github") if P.oauth_enabled(pr))}
<p class=meta>{t(lang,'連携はログイン済み状態での明示操作でのみ行われます。同一メールでも自動統合はしません。','Linking only happens by explicit action while logged in. Accounts are never auto-merged by email.')}</p></section>
<section class=card><h2>{t(lang,'退会・個人記録の削除要請','Withdrawal / delete my personal records')}</h2>
<p>{t(lang,'退会は、個人記録の削除要請から始まります。登録メールアドレスから funayamahirokazu0326@gmail.com へ、件名「個人記録削除要請」で送ってください。本人確認のうえ、管理者がアカウントと個人を特定できる記録を削除し、結果を通知します（誤操作・なりすまし防止のため、自動の即時削除はしません）。研究投稿・審査記録は、来歴・反証の検証可能性を守るため、投稿者名を匿名化したうえで残ります。','Withdrawal begins with a request to delete your personal records. Email funayamahirokazu0326@gmail.com from your registered address with the subject "Personal record deletion request". After identity verification, an administrator deletes your account and identifying records and notifies you of the result (no automatic immediate deletion, to prevent mistakes and impersonation). Research posts and review records are retained with your name anonymized, to preserve provenance and the verifiability of refutations.')}</p>
<p><a class=btn alt href="mailto:funayamahirokazu0326@gmail.com?subject={t(lang,'個人記録削除要請','Personal record deletion request')}">{t(lang,'削除要請メールを作成する','Compose deletion request email')}</a>
<a href="/terms?lang={lang}">{t(lang,'利用規約第12条','Terms Article 12')}</a></p></section>
<form method=post action="/logout"><input type=hidden name=csrf value="{E(csrf)}"><input type=hidden name=lang value={lang}>
<button class=btn>{t(lang,'ログアウト','Log out')}</button></form>"""
                    self._send(200,layout(lang,t(lang,"マイページ","My page"),body,session),"text/html")
                elif u.path.startswith("/uploads/"):
                    name=os.path.basename(unquote(u.path.split("/",2)[2]))
                    stored=P.get_attachment(db,name)
                    if stored is not None:
                        data=stored["data"]
                    else:
                        path=os.path.join(upload_dir,name)
                        if not os.path.isfile(path): return self._send_error(404,"not found",lang,session)
                        data=open(path,"rb").read()
                    ext=os.path.splitext(name)[1].lower()
                    ctype={".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",
                           ".gif":"image/gif",".pdf":"application/pdf"}.get(ext,"text/plain")
                    self._send(200,data,ctype,
                               [("Content-Disposition",f'attachment; filename="{name}"'),
                                ("Content-Security-Policy","default-src 'none'; sandbox"),
                                ("X-Content-Type-Options","nosniff")])
                elif u.path in ("/auth/google/callback","/auth/github/callback"):
                    provider=u.path.split("/")[2]
                    if "lang" not in q:
                        c=self._cookies()
                        if "exmos_lang" in c and c["exmos_lang"].value in ("ja","en"):
                            lang=c["exmos_lang"].value
                    if q.get("error",[""])[0]:
                        # User cancelled / provider denied: back to login
                        # with a plain-language message.
                        return self._redirect(f"/login?lang={lang}&error=oauth")
                    if not P.oauth_enabled(provider):
                        return self._send_error(503,f"{provider} login is not configured",lang,session)
                    try:
                        _bind=self._cookies().get("exmos_oauth_binding")
                        pid=P.complete_oauth(db,provider,
                                             q.get("code",[""])[0],
                                             q.get("state",[""])[0],
                                             browser_binding=_bind.value if _bind else None)
                    except Exception:
                        return self._redirect(f"/login?lang={lang}&error=oauth")
                    P.grant_welcome_credit(db,pid)
                    return self._redirect(f"/mypage?lang={lang}",
                                          self._login_headers(pid))
                elif u.path=="/admin/access":
                    # Operator-only page-view aggregates (day/path
                    # counts; no IP/UA/person stored). ?days=N
                    # widens the window (default 30, max 365).
                    if not self._admin_gate(): return
                    try: days=min(365,max(1,int(q.get("days",["30"])[0])))
                    except ValueError: days=30
                    self._send(200,P.page_view_stats(db,days=days))
                elif u.path=="/admin":
                    if not self._admin_gate(): return
                    items=P.list_research(db,"all")
                    self._send(200,{"ranking":P.ranking(db),"ledger":P.public_ledger(db),
                        "research":items,"lifecycle":[P.evaluate_lifecycle(db,x["id"]) for x in items],
                        "report":mh.daily_report(db)})
                else: self._send_error(404,"not found",lang,session)
            except Exception as e:
                self._exception_error(e,lang,session)
        def _read_body(self):
            length=int(self.headers.get("Content-Length",0))
            if length>3_000_000: raise ValueError("too large")
            return self.rfile.read(length)
        def _parse_form(self,raw):
            ctype=self.headers.get("Content-Type","")
            if "multipart/form-data" in ctype:
                msg=BytesParser(policy=policy.default).parsebytes(
                    f"Content-Type: {ctype}\r\nMIME-Version: 1.0\r\n\r\n".encode()+raw)
                form={}; attachment=None
                for part in msg.iter_parts():
                    name=part.get_param("name",header="content-disposition")
                    filename=part.get_filename()
                    payload=part.get_payload(decode=True) or b""
                    if filename:
                        attachment={"name":filename,"type":part.get_content_type(),
                                    "size":len(payload),"data":payload}
                    else:
                        form.setdefault(name,[]).append(payload.decode("utf-8","replace"))
                return form,attachment
            if "application/json" in ctype:
                data=json.loads(raw or b"{}")
                return {k:[str(v)] for k,v in data.items()},None
            return parse_qs(raw.decode("utf-8","replace")),None
        def _save_attachment(self,attachment):
            if not attachment or not attachment["size"]: return None
            # Extension/magic checks, executable & embedded-script
            # rejection, optional local ClamAV (EXMOS_CLAMAV=1).
            try:
                ext=attachment_scan.validate_attachment(
                    attachment["name"],attachment["data"])
            except attachment_scan.AttachmentRejected as e:
                raise ValueError(
                    "添付ファイルを受け付けられませんでした（上限2MB、"
                    "png/jpg/gif/pdf/txt/mdのみ）: "+str(e)+
                    " / Attachment rejected (max 2MB; png/jpg/gif/pdf/txt/md only)")
            stored=secrets.token_hex(12)+ext
            # Body is stored in the DB with the post (same transaction),
            # so redeploys cannot lose it and failures leave no orphans.
            return {"name":os.path.basename(attachment["name"]),"type":attachment["type"],
                    "size":attachment["size"],"path":stored,
                    "data":attachment["data"]}
        def _cookie_headers(self,token,csrf):
            secure="; Secure" if os.environ.get("EXMOS_COOKIE_SECURE") else ""
            max_age=14*24*3600
            return [("Set-Cookie",f"exmos_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}{secure}"),
                    ("Set-Cookie",f"exmos_csrf={csrf}; SameSite=Lax; Path=/; Max-Age={max_age}{secure}")]
        def _login_headers(self,pid):
            token,csrf=P.create_session(db,pid)
            return self._cookie_headers(token,csrf)
        def _clear_cookie_headers(self):
            secure="; Secure" if os.environ.get("EXMOS_COOKIE_SECURE") else ""
            return [("Set-Cookie",f"exmos_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0{secure}"),
                    ("Set-Cookie",f"exmos_csrf=; SameSite=Lax; Path=/; Max-Age=0{secure}")]
        def do_POST(self):
            try:
                self._do_post_impl()
            finally:
                # Writes must reflect on the next page view.
                P.invalidate_cache()
        def _do_post_impl(self):
            u=urlparse(self.path); session=None; token=""
            lang="ja"
            try:
                if u.path=="/stripe/webhook":
                    raw=self._read_body()
                    import stripe_webhook as SW
                    result=SW.handle_webhook_payload(
                        db,raw,self.headers.get("Stripe-Signature",""))
                    return self._send(200,result)
                if u.path=="/admin/backup-export":
                    # Encrypted full-DB backup for the operator, so the
                    # weekly backup does not depend on holding a current
                    # Turso token locally (tokens get invalidated on
                    # rotation). Admin token required; the backup is
                    # encrypted server-side with the caller-supplied
                    # passphrase and never returned in plaintext.
                    if not self._admin_gate(): return
                    self._read_body()
                    passphrase=self.headers.get("X-Backup-Passphrase","")
                    if len(passphrase)<16:
                        return self._send(400,{"error":
                            "X-Backup-Passphrase header (16+ chars) required"})
                    sys.path.insert(0,os.path.join(
                        os.path.dirname(os.path.abspath(__file__)),"..","org"))
                    import gzip as _gzip
                    import backup as _bk
                    data,_meta=_bk.build_backup(db)
                    blob=_bk.encrypt_bytes(
                        _gzip.compress(data,compresslevel=9,mtime=0),
                        passphrase)
                    return self._send(200,blob,"application/octet-stream",
                        [("Cache-Control","no-store"),
                         ("Content-Disposition",
                          'attachment; filename="exmos_backup.jsonl.gz.enc"')])
                session,token=self._session()
                raw=self._read_body(); form,attachment=self._parse_form(raw)
                lang=form.get("lang",["ja"])[0]
                if lang not in ("ja","en"): lang="ja"
                is_json="application/json" in self.headers.get("Content-Type","")
                if u.path=="/consent":
                    if not session: raise PermissionError("login required")
                    self._check_csrf(session,form)
                    if form.get("agree_terms",[""])[0]!="1":
                        raise ValueError("consent required")
                    if form.get("confirm_eligibility",[""])[0]!="1":
                        raise ValueError("eligibility confirmation required: "
                                         "18 or over, regardless of country "
                                         "of residence (excluding sanctioned/"
                                         "legally or payment-restricted regions)")
                    P.record_consent(db,session["id"],context="consent_page",
                                     eligibility_confirmed=True)
                    return self._redirect(f"/mypage?lang={lang}")
                if u.path=="/password/forgot":
                    if not smtp_configured():
                        # Fail-closed: no token is issued or sent; show
                        # the administrator-issued guidance as before.
                        return self._send(503,password_forgot_page(
                            lang,session),"text/html")
                    email=(form.get("email",[""])[0] or "").strip().lower()
                    ip=self._client_ip()
                    if P.rate_limit_exceeded(db,"password_reset_ip",ip,
                                             5,3600,failures_only=False) or \
                       P.rate_limit_exceeded(db,"password_reset_email",
                                             email,3,3600,
                                             failures_only=False):
                        return self._send(429,password_forgot_page(
                            lang,session,sent=True),"text/html")
                    P.record_auth_attempt(db,"password_reset_ip",ip,True)
                    P.record_auth_attempt(db,"password_reset_email",
                                          email,True)
                    try:
                        issued=P.issue_password_reset(db,email)
                    except ValueError:
                        issued=None  # unknown email: same generic reply
                    if issued:
                        try:
                            send_password_reset_email(
                                email,issued["token"],lang)
                        except Exception:
                            # Delivery failure stays invisible to the
                            # requester (no existence leak, no secrets
                            # in logs); the user may retry later.
                            pass
                    return self._send(200,password_forgot_page(
                        lang,session,sent=True),"text/html")
                if u.path=="/password/reset":
                    P.reset_password(db,form.get("token",[""])[0],
                                     form.get("password",[""])[0])
                    return self._redirect(f"/login?lang={lang}")
                if u.path=="/admin/password-reset":
                    if not self._admin_gate(): return
                    return self._send(200,P.issue_password_reset(
                        db,form["email"][0]))
                if u.path=="/admin/ai-participants":
                    # AI research participants (operator approval stage).
                    if not self._admin_gate(): return
                    return self._send(200,P.create_ai_participant(
                        db,form["name"][0],form["model"][0],
                        form.get("framework",[""])[0],
                        form.get("owner",[""])[0],
                        form.get("lang",["ja"])[0]))
                if u.path=="/admin/ai-posts":
                    if not self._admin_gate(): return
                    post=P.add_ai_post(
                        db,form["participant_id"][0],form["proposal_id"][0],
                        form["category"][0],form["body"][0],
                        conditions=form.get("conditions",[""])[0],
                        evidence_url=form.get("evidence_url",[""])[0])
                    return self._send(200,{"post_id":post})
                if u.path=="/admin/grant-test-ticket":
                    # Limited test operation: admin grants free test
                    # credits (reason recorded, 160-day expiry).
                    if not self._admin_gate(): return
                    return self._send(200,P.grant_test_credit(
                        db,form["participant_id"][0],
                        int(form.get("amount",["1"])[0]),
                        form.get("reason",["限定テスト運用"])[0]))
                if u.path=="/register":
                    if form.get("agree_terms",[""])[0]!="1":
                        raise ValueError("consent to terms is required")
                    if form.get("confirm_eligibility",[""])[0]!="1":
                        raise ValueError("eligibility confirmation required: "
                                         "18 or over, regardless of country "
                                         "of residence (excluding sanctioned/"
                                         "legally or payment-restricted regions)")
                    if P.rate_limit_exceeded(db,"register_ip",self._client_ip(),
                                             10,3600,failures_only=False):
                        return self._send_error(429,"too many registrations; try again later",lang,session)
                    P.record_auth_attempt(db,"register_ip",self._client_ip(),True)
                    pid=P.register(db,form["name"][0],form["email"][0],form["password"][0],lang)
                    P.record_consent(db,pid,context="register",
                                     eligibility_confirmed=True)
                    P.grant_welcome_credit(db,pid)
                    if is_json: return self._send(200,{"participant_id":pid})
                    return self._redirect(f"/mypage?lang={lang}",self._login_headers(pid))
                if u.path=="/login":
                    try:
                        pid=P.authenticate(db,form["email"][0],
                                           form["password"][0],
                                           ip=self._client_ip())
                    except (ValueError,PermissionError) as e:
                        if is_json: raise
                        # Browser form: back to the login page with a
                        # plain-language message, never a raw JSON screen.
                        kind="rate" if str(e).startswith("too many") else "login"
                        return self._redirect(
                            f"/login?lang={lang}&error={kind}")
                    if is_json:
                        tok,csrf=P.create_session(db,pid)
                        return self._send(200,{"participant_id":pid,"csrf":csrf},
                                          headers=self._cookie_headers(tok,csrf))
                    return self._redirect(f"/mypage?lang={lang}",self._login_headers(pid))
                if u.path=="/logout":
                    if session: self._check_csrf(session,form)
                    P.delete_session(db,token)
                    return self._redirect(f"/?lang={lang}",
                                          self._clear_cookie_headers())
                if u.path in ("/credits/confirm","/checkout-test",
                              "/checkout-stripe") \
                        and not purchase_available():
                    return self._send_error(503,
                        "チケットの購入・決済はまだご利用いただけません"
                        "（無料の限定テスト運用中です） / Ticket purchase "
                        "and payment are not available yet (free limited "
                        "test operation).",lang,session)
                if u.path=="/credits/confirm":
                    pid=self._require_self(session,form)
                    if not P.has_current_consent(db,pid):
                        return self._redirect(f"/consent?lang={lang}")
                    credits=int(form["credits"][0])
                    if credits not in P.PRICES:
                        raise ValueError("unknown ticket pack")
                    return self._send(200,purchase_confirm_page(
                        lang,session,form.get("csrf",[""])[0],credits),
                        "text/html")
                if u.path=="/checkout-stripe":
                    if not real_purchase_enabled():
                        return self._send_error(503,
                            "実決済は有効化されていません / Real payment "
                            "is not enabled.",lang,session)
                    pid=self._require_self(session,form)
                    if form.get("agree_purchase",[""])[0]!="1":
                        raise ValueError("consent to ticket terms is required")
                    if form.get("agree_immediate",[""])[0]!="1":
                        raise ValueError("immediate provision consent "
                                         "required (EU/UK withdrawal right)")
                    credits=int(form["credits"][0])
                    if credits not in P.PRICES:
                        raise ValueError("unknown ticket pack")
                    P.record_consent(db,pid,["terms","privacy","credits"],
                                     context="purchase;purchase_immediate_consent")
                    import stripe_checkout as SC
                    url=SC.create_checkout_session(pid,credits)
                    return self._redirect(url)
                if u.path=="/checkout-test":
                    pid=self._require_self(session,form)
                    if form.get("agree_purchase",[""])[0]!="1":
                        raise ValueError("consent to ticket terms is required")
                    if form.get("agree_immediate",[""])[0]!="1":
                        raise ValueError("immediate provision consent "
                                         "required (EU/UK withdrawal right)")
                    P.record_consent(db,pid,["terms","privacy","credits"],
                                     context="purchase;purchase_immediate_consent")
                    result=P.checkout_test(db,pid,int(form["credits"][0]))
                    if is_json: return self._send(200,result)
                    return self._redirect(f"/mypage?lang={lang}")
                if u.path=="/proposals":  # legacy JSON API (session required)
                    pid=self._require_self(session,form)
                    if not P.has_current_consent(db,pid):
                        raise PermissionError("consent to current terms required")
                    prop=P.submit_proposal(db,pid,form["title"][0],
                        form["body"][0],form.get("public_consent",["false"])[0].lower() in ("1","true"),
                        form.get("idempotency_key",[""])[0])
                    return self._send(200,{"proposal_id":prop,
                                           "balance":P.balance(db,pid)})
                if u.path=="/review":  # admin only
                    if not self._admin_gate(): return
                    return self._send(200,P.run_review(db,form["proposal_id"][0]))
                if u.path=="/research/new":
                    if not session: raise PermissionError("login required")
                    self._check_csrf(session,form)
                    if not P.has_current_consent(db,session["id"]):
                        return self._redirect(f"/consent?lang={lang}")
                    if form.get("confirm",[""])[0]!="1": raise ValueError("confirmation required")
                    prop=P.create_research(db,session["id"],form["title"][0],public_consent=True,
                        problem=form.get("problem",[""])[0],hypothesis=form.get("hypothesis",[""])[0],
                        grounds=form.get("grounds",[""])[0],goal=form.get("goal",[""])[0],
                        verification_request=form.get("verification_request",[""])[0],
                        idempotency_key=form.get("idempotency_key",[""])[0],
                        origin_proposal_id=(form.get("origin",[""])[0].split("|")[0]
                                            if "|" in form.get("origin",[""])[0] else
                                            form.get("origin_proposal_id",[""])[0]),
                        origin_post_id=(form.get("origin",[""])[0].split("|",1)[1]
                                        if "|" in form.get("origin",[""])[0] else
                                        form.get("origin_post_id",[""])[0]))
                    if is_json: return self._send(200,{"proposal_id":prop,"balance":P.balance(db,session["id"])})
                    return self._redirect(f"/research/{prop}?lang={lang}")
                m=re.fullmatch(r"/research/([^/]+)/re-review",u.path)
                if m:
                    if not session: raise PermissionError("login required")
                    self._check_csrf(session,form)
                    if not P.has_current_consent(db,session["id"]):
                        return self._redirect(f"/consent?lang={lang}")
                    P.request_re_review(db,m.group(1),
                                        form.get("reason",[""])[0],
                                        pid=session["id"])
                    return self._redirect(f"/research/{m.group(1)}?lang={lang}")
                m=re.fullmatch(r"/research/([^/]+)/posts",u.path)
                if m:
                    if not session: raise PermissionError("login required")
                    self._check_csrf(session,form)
                    if not P.has_current_consent(db,session["id"]):
                        return self._redirect(f"/consent?lang={lang}")
                    att=self._save_attachment(attachment)
                    try:
                        post=P.add_post(db,session["id"],m.group(1),form["category"][0],form["body"][0],
                            parent_id=form.get("parent_id",[""])[0],
                            quote_post_id=form.get("quote_post_id",[""])[0],
                            evidence_url=form.get("evidence_url",[""])[0],attachment=att,
                            important=form.get("important",[""])[0]=="1")
                    except Exception:
                        # Attachment body lives in the post transaction;
                        # a failed post leaves nothing behind.
                        raise
                    if is_json: return self._send(200,{"post_id":post,"balance":P.balance(db,session["id"])})
                    return self._redirect(f"/research/{m.group(1)}?lang={lang}#post-{post}")
                m=re.fullmatch(r"/posts/([^/]+)/edit",u.path)
                if m:
                    if not session: raise PermissionError("login required")
                    self._check_csrf(session,form)
                    P.edit_post(db,session["id"],m.group(1),form["body"][0])
                    return self._redirect(f"/mypage?lang={lang}")
                if u.path=="/notifications/read":
                    if not session: raise PermissionError("login required")
                    self._check_csrf(session,form); P.mark_notifications_read(db,session["id"])
                    return self._redirect(f"/mypage?lang={lang}")
                if u.path=="/admin/action":
                    if not self._admin_gate(): return
                    action=form["action"][0]; prop=form["proposal_id"][0]
                    if action=="extend": result={"discussion_ends_at":P.extend_discussion(db,prop)}
                    elif action=="reopen": result={"discussion_ends_at":P.reopen_research(db,prop)}
                    elif action=="hold": result={"hold":P.set_hold(db,prop,form.get("reason",["管理者判断により保留"])[0])}
                    elif action=="start_review": result=P.start_review(db,prop,force=form.get("force",[""])[0]=="1")
                    else: raise ValueError("unknown action")
                    return self._send(200,result)
                self._send_error(404,"not found",lang,session)
            except Exception as e:
                self._exception_error(e,lang,session)
    return H

if __name__=="__main__":
    port=int(sys.argv[1]) if len(sys.argv)>1 else int(os.environ.get("PORT","8767"))
    host=os.environ.get("EXMOS_HOST","127.0.0.1")
    db=os.environ.get("EXMOS_DB",mh.DB_DEFAULT)
    if os.path.dirname(db): os.makedirs(os.path.dirname(db),exist_ok=True)
    P.init(db)
    if os.environ.get("EXMOS_SEED_RESEARCH","1")!="0":
        import seed as seed_mod
        seeded=seed_mod.seed_initial_research(db)
        print(f"initial research threads: {len(seeded['thread_ids'])}"
              f" (created {len(seeded['threads_created'])})")
    # Background prefetch: keep display lists warm so page views only
    # check update timestamps + the signed-in account's own data.
    P.start_background_refresh(db)
    print(f"ExMOS research platform (test) http://{host}:{port}")
    ThreadingHTTPServer((host,port),make_handler(db)).serve_forever()
