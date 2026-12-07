import io
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from wsgiref.util import setup_testing_defaults

import ledger as L
import member_login
from publisher import plan, stats_report
from webapp import Application, Config, callback, fields, provider_hash, wall_url

D = L.USD
DATE = "2026-12-04"


class Books(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"book.sqlite3"
        self.db = L.connect(self.path)
        self.addCleanup(self.db.close)
        L.initialise(self.db,"demo","demo")
        self.uid, self.key = L.enrol(self.db,"known-member","campus")

    def add(self, tx="t", gross=10*D, reward=7*D):
        return L.record(self.db,"credit",tx,self.uid,gross,reward)

    def reverse(self, tx="t", event=None):
        return L.record(self.db,"reversal",event or tx,self.uid,original=tx)

    def receive(self, ref="deposit", entries=(("credit","t",10*D),), fee=0):
        return L.reconcile(self.db,ref,DATE,sum(x[2] for x in entries)-fee,fee,entries)

    def book(self):
        self.add()
        self.receive()
        return L.request_cashout(self.db,self.uid,"user@example.invalid","cash1")

    def test_fractional_precision(self):
        self.assertEqual(L.units("16.2514",4),162514)
        self.assertEqual(L.usd(162514),"0.162514")
        for bad in ("nan","-1","1e4",".123","1.0000009","9"*100):
            with self.subTest(bad=bad),self.assertRaises(L.Invalid):
                L.units(bad)

    def test_repeat_enrol_recovery_keeps_money(self):
        self.add()
        session = L.session(self.db,self.uid)
        self.assertEqual(L.enrol(self.db,"known-member","other"),(self.uid,None))
        same, rotated = L.enrol(self.db,"known-member",rotate=True)
        self.assertEqual(same,self.uid)
        self.assertNotEqual(self.key,rotated)
        self.assertIsNone(self.db.execute("SELECT 1 FROM sessions WHERE token_hash=?", (L.digest(session),)).fetchone())
        self.assertEqual(L.balance(self.db,same)["pending"],7*D)

    def test_duplicate_concurrent_persistent(self):
        def call(_):
            with closing(L.connect(self.path)) as db:
                return L.record(db,"credit","one",self.uid,D,700000)
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(call,range(24)))
        self.assertEqual(responses.count("recorded"),1)
        with closing(L.connect(self.path)) as db:
            self.assertEqual(L.balance(db,self.uid)["pending"],700000)
            self.assertEqual(L.report(db)["bank"],0)

    def test_conflicting_callback_has_no_effect(self):
        self.add()
        other,_ = L.enrol(self.db,"someone","campus")
        with self.assertRaises(L.Conflict):
            self.add(gross=11*D)
        with self.assertRaises(L.Conflict):
            L.record(self.db,"reversal","t",other)
        self.assertEqual(L.report(self.db)["margin"],3*D)

    def test_early_reversal_never_reanimates(self):
        self.reverse()
        self.assertEqual(L.balance(self.db,self.uid)["unmatched"],1)
        self.add()
        self.assertEqual(self.add(),"duplicate")
        self.assertEqual(self.reverse(),"duplicate")
        self.assertEqual(L.balance(self.db,self.uid)["pending"],0)
        self.assertEqual(L.balance(self.db,self.uid)["unmatched"],0)

    def test_unknown_reversal_quarantine_and_repair(self):
        self.add()
        self.receive()
        self.reverse(tx="orphan")
        with self.assertRaises(L.Conflict):
            L.request_cashout(self.db,self.uid,"user@example.invalid","cash1")
        L.link_reversal(self.db,"orphan","t","statement-R02")
        self.assertEqual(self.reverse(tx="orphan"),"duplicate")
        self.assertEqual(L.balance(self.db,self.uid)["available"],0)
        self.assertEqual(L.balance(self.db,self.uid)["unmatched"],0)

    def test_all_or_none_deposit_and_conflict(self):
        self.add()
        with self.assertRaises(L.Invalid):
            self.receive(entries=[("credit","t",10*D),("credit","missing",D)])
        self.assertEqual(L.report(self.db)["bank"],0)
        with self.assertRaises(L.Invalid):
            L.reconcile(self.db,"r",DATE,4*D,0,[("credit","t",10*D)])
        self.receive(fee=100000)
        self.assertEqual(self.receive(fee=100000),"duplicate")
        with self.assertRaises(L.Conflict):
            self.receive("second")
        self.assertEqual(L.balance(self.db,self.uid)["available"],7*D)
        self.assertEqual(L.report(self.db)["bank"],9900000)

    def test_same_statement_credit_and_reversal(self):
        self.reverse()
        self.add()
        self.receive(entries=[("reversal","t",-10*D),("credit","t",10*D)])
        self.assertEqual(L.report(self.db)["bank"],0)
        self.assertEqual(L.balance(self.db,self.uid)["available"],0)

    def test_cancel_before_cashout_blocks_transfer(self):
        k = self.book()
        self.reverse()
        with self.assertRaises(L.Conflict):
            L.payout(self.db,"prepare",k)
        L.payout(self.db,"cancel",k)
        self.assertEqual(L.balance(self.db,self.uid)["held"],0)

    def test_concurrent_withdrawals(self):
        self.add()
        self.receive()
        def call(i):
            with closing(L.connect(self.path)) as db:
                try:
                    return L.request_cashout(db,self.uid,"u@example.invalid",f"order{i}")
                except L.Conflict:
                    return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = [x for x in pool.map(call,range(12)) if x]
        self.assertEqual(len(ids),1)
        self.assertEqual(L.balance(self.db,self.uid)["held"],7*D)

    def test_payout_retry_and_late_reversal(self):
        k = self.book()
        self.assertEqual(L.request_cashout(self.db,self.uid,"user@example.invalid",k),k)
        L.payout(self.db,"prepare",k)
        with self.assertRaises(L.Conflict):
            L.payout(self.db,"prepare",k)
        L.payout(self.db,"paid",k,"PAY001",DATE)
        self.assertEqual(L.payout(self.db,"paid",k,"PAY001",DATE),"duplicate")
        self.assertIsNone(self.db.execute("SELECT destination FROM withdrawals WHERE id=?", (k,)).fetchone()[0])
        self.reverse()
        self.receive("offset",[("reversal","t",-10*D)])
        self.assertEqual(L.balance(self.db,self.uid)["available"],-7*D)
        self.assertEqual(L.report(self.db)["cash"],-7*D)

    def test_failed_transfer_only_after_external_evidence(self):
        k = self.book()
        L.payout(self.db,"prepare",k)
        with self.assertRaises(L.Invalid):
            L.payout(self.db,"not-sent",k)
        L.payout(self.db,"not-sent",k,"failure-log-001")
        self.assertEqual(L.payout(self.db,"not-sent",k,"failure-log-001"),"duplicate")
        self.assertEqual(L.balance(self.db,self.uid)["available"],7*D)

    def test_report_excludes_pending_and_keeps_expenses_separate(self):
        self.add()
        self.receive(fee=100000)
        self.add(tx="pending-extra")
        r = stats_report(self.db,"2026-12")
        self.assertEqual(r["month_usd"]["publisher_after_member_rewards_before_overhead"],"2.90")
        self.assertEqual(r["all_time_usd"]["margin"],"6.00")
        self.assertEqual(stats_report(self.db,"2026-11")["month_usd"]["bank_received"],"0.00")

    def test_budget(self):
        self.assertEqual(plan("1","70","5","1400","100000","0")["valid_credits_per_month"],255)
        self.assertIsNone(plan("1","100","0","1400","100000","0")["valid_credits_per_month"])

    def test_goodwill_funding_is_not_revenue(self):
        self.add(gross=0,reward=5*D)
        self.assertEqual(L.report(self.db)["margin"],-5*D)
        self.receive(entries=[("credit","t",0)])
        self.assertEqual(L.balance(self.db,self.uid)["available"],0)
        with self.assertRaises(L.Conflict):
            L.fund_goodwill(self.db,"t","deposit",DATE,5*D)
        L.fund_goodwill(self.db,"t","own-deposit",DATE,5*D)
        self.assertEqual(L.fund_goodwill(self.db,"t","own-deposit",DATE,5*D),"duplicate")
        self.assertEqual(L.report(self.db)["bank"],0)
        self.assertEqual(L.balance(self.db,self.uid)["available"],5*D)
        self.assertEqual(stats_report(self.db,"2026-12")["month_usd"]["publisher_after_member_rewards_before_overhead"],"-5.00")
        key=L.request_cashout(self.db,self.uid,"user@example.invalid","claim-g")
        L.payout(self.db,"prepare",key)
        L.payout(self.db,"paid",key,"pay-g",DATE)
        self.assertEqual(L.report(self.db)["cash"],0)

    def test_statement_format(self):
        rows=L.read_statement(io.StringIO("kind,tx_id,usd\ncredit,t,0.8123\n"))
        self.assertEqual(rows,[("credit","t",812300)])
        with self.assertRaises(L.Invalid):
            L.read_statement(io.StringIO("kind,tx_id,usd\ncredit,t,2,5"))


class Web(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        env=dict(PUBLISHER_MODE="live",PUBLISHER_ORIGIN="https://desk.example",CPX_APP_ID="123",
                 CPX_APP_SECRET="fictional-app-secret",CPX_CALLBACK_TOKEN="a"*64,
                 CPX_CREDIT_STATUS="confirmed",CPX_REVERSAL_STATUS="void",PUBLISHER_CONTACT="test@example.invalid")
        self.cfg=Config.load(env,root)
        self.app=Application(self.cfg)
        self.db=L.connect(self.cfg.db)
        self.addCleanup(self.db.close)
        self.uid,self.key=L.enrol(self.db,"host-101","alpha")
        self.params=dict(tx="tx1",uid=self.uid,state="confirmed",gross="1.234",points="86.38")
        self.path="/callbacks/cpx/"+self.cfg.token

    def req(self, path, method="GET", params=None, data=None, host="desk.example", origin="https://desk.example", cookie=""):
        env={}
        setup_testing_defaults(env)
        body=urlencode(data or {}).encode()
        env.update(PATH_INFO=path,REQUEST_METHOD=method,HTTP_HOST=host,HTTP_ORIGIN=origin,
                   HTTP_COOKIE=cookie,QUERY_STRING=urlencode(params or {}),CONTENT_TYPE="application/x-www-form-urlencoded",CONTENT_LENGTH=str(len(body)))
        env["wsgi.input"]=io.BytesIO(body)
        result={}
        def start(status,headers):
            result.update(status=int(status.split()[0]),headers=dict(headers))
        result["body"]=b"".join(self.app(env,start)).decode()
        return result

    def test_stable_wall_and_no_data_until_consent(self):
        self.assertNotIn("offers.cpx-research.com",self.req("/")["body"])
        self.assertIn("76.00%",self.req("/")["body"])
        res=self.req("/login","POST",data={"key":self.key})
        cookie=res["headers"]["Set-Cookie"].split(";")[0]
        self.assertIn("Secure",res["headers"]["Set-Cookie"])
        import re
        csrf=re.search(r'name="csrf" value="([^"]+)"',self.req("/account",cookie=cookie)["body"]).group(1)
        self.assertEqual(self.req("/wall","POST",data={"csrf":csrf},cookie=cookie)["status"],400)
        response=self.req("/wall","POST",data={"csrf":csrf,"consent":"yes"},cookie=cookie)
        self.assertEqual(response["status"],200)
        self.assertIn("offers.cpx-research.com",response["body"])
        self.assertNotIn(self.cfg.secret,response["body"])
        self.assertNotIn(self.cfg.token,response["body"])
        params=parse_qs(urlsplit(wall_url(self.cfg,self.uid,"alpha")).query)
        self.assertEqual(params["ext_user_id"],[self.uid])
        self.assertEqual(params["secure_hash"],[provider_hash(self.uid,self.cfg.secret)])
        self.assertEqual(self.req("/withdraw-consent","POST",data={"csrf":csrf},cookie=cookie)["status"],303)
        self.assertEqual([r[0] for r in self.db.execute("SELECT action FROM consent_log ORDER BY rowid")],["allow","withdraw"])

    def test_real_web_contract_and_amount_local(self):
        for _ in range(2):
            resp=self.req(self.path,params=self.params)
            self.assertEqual((resp["status"],resp["body"]),(200,"1"))
        self.assertEqual(L.balance(self.db,self.uid)["pending"],863800)
        self.assertEqual(self.req(self.path,params={**self.params,"uid":"unknown","tx":"unknown"})["status"],400)
        self.assertEqual(self.req(self.path,params={**self.params,"gross":"4"})["status"],409)
        self.assertEqual(self.req(self.path,params={**self.params,"state":"other"})["status"],400)
        self.assertEqual(self.req(self.path,params={"state":"void","tx":"rev2","original":"tx1","uid":self.uid})["status"],200)
        self.assertEqual(L.balance(self.db,self.uid)["pending"],0)

    def test_auth_csrf_mode_boundaries(self):
        self.assertEqual(self.req("/callbacks/cpx/wrong",params=self.params)["status"],403)
        self.assertEqual(self.req("/login","POST",data={"key":self.key},origin="https://other.example")["status"],403)
        self.assertEqual(self.req("/cashout","POST")["status"],403)
        self.assertEqual(self.req("/demo/credit","POST")["status"],404)
        self.assertEqual(self.req(self.path,host="unrecognised.example")["status"],403)
        self.assertEqual(self.req(self.path,"POST")["status"],405)
        with self.assertRaises(L.Invalid):
            fields("tx=1&tx=2")
        self.assertRaises(L.Conflict,L.initialise,self.db,"demo","demo")

    def test_optional_transaction_signature(self):
        cfg=replace(self.cfg,tx_hash=True)
        with self.assertRaises(PermissionError):
            callback(self.db,cfg,self.params)
        self.assertEqual(callback(self.db,cfg,{**self.params,"txhash":provider_hash("tx1",cfg.secret)}),"recorded")

    def test_missing_live_config(self):
        with self.assertRaises(L.Invalid):
            Config.load({"PUBLISHER_MODE":"live"},self.cfg.db.parent)

    def test_automatic_member_onboarding_is_stable_and_single_use(self):
        origin, secret = "https://members.example","b"*64
        self.app=Application(replace(self.cfg,sso_origin=origin,sso_key=secret))
        def post(ticket,source=origin):
            return self.req("/sso/enter","POST",data={"ticket":ticket},origin=source)
        ticket=member_login.make_ticket(secret,"host-888","community")
        self.assertEqual(post(ticket,"https://other.example")["status"],403)
        self.assertEqual(post(member_login.make_ticket("c"*64,"host-888","community"))["status"],403)
        self.assertEqual(post(ticket)["status"],303)
        self.assertEqual(post(ticket)["status"],403)
        self.assertEqual(post(member_login.make_ticket(secret,"host-888","community"))["status"],303)
        self.assertEqual(self.db.execute("SELECT count(*) FROM members WHERE channel='community'").fetchone()[0],1)

    def test_expired_sso_ticket(self):
        from unittest.mock import patch
        with patch("member_login.time.time",return_value=1000):
            ticket=member_login.make_ticket("d"*64,"m1","c")
        with self.assertRaises(PermissionError):
            member_login.consume(self.db,"d"*64,ticket)


if __name__ == "__main__":
    unittest.main()
