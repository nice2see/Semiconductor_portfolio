#!/usr/bin/env python3
"""Operator CLI. The default command runs an offline demo on loopback."""
import argparse
import json
import os
import re
import sys
import threading
import webbrowser
from contextlib import closing
from datetime import date
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

import ledger as L
from webapp import Application, Config


def data_dir():
    base = Path.home() / ("Library/Application Support" if sys.platform == "darwin" else ".local/share")
    return Path(os.environ.get("PUBLISHER_DATA",base/"StudyDeskPublisher")).expanduser().resolve()


def plan(gross, points, cost, fx, goal, expense_per_credit):
    g = Decimal(L.units(gross))/L.USD
    reward = Decimal(L.units(points,4))/L.USD
    fixed = Decimal(L.units(cost))/L.USD
    exchange = Decimal(L.units(fx))/L.USD
    krw = Decimal(L.units(goal))/L.USD
    variable = Decimal(L.units(expense_per_credit))/L.USD
    if exchange <= 0 or krw <= 0:
        raise L.Invalid("환율과 월 목표는 양수여야 합니다.")
    margin = g-reward-variable
    count = None if margin<=0 else int(((krw/exchange+fixed)/margin).to_integral_value(rounding=ROUND_CEILING))
    return dict(contribution_usd=str(margin), valid_credits_per_month=count)


def parsers():
    root = argparse.ArgumentParser(description="Study Desk · CPX 게시자 봇")
    sub = root.add_subparsers(dest="command")
    serve = sub.add_parser("serve",help="로컬 서버")
    serve.add_argument("--port",type=int,default=0)
    serve.add_argument("--no-open",action="store_true")
    sub.add_parser("callback-template",help="콜백 템플릿 표시 (비밀 키는 가림)")
    issue = sub.add_parser("member",help="기존 회원에게 개인 접속 코드 발급")
    issue.add_argument("--channel",required=True)
    issue.add_argument("--existing-id",required=True)
    recover = sub.add_parser("recover",help="본인 확인 후 기존 회원 코드 회전")
    recover.add_argument("--existing-id",required=True)
    stats = sub.add_parser("report",help="장부 및 경로별 집계")
    stats.add_argument("--month",help="YYYY-MM · 입출금 일자 기준")
    cash = sub.add_parser("receipt",help="CPX 입금과 명세 대조")
    for k in ("ref","bank-usd","csv"):
        cash.add_argument("--"+k,required=True)
    cash.add_argument("--fee-usd",default="0")
    cash.add_argument("--date",required=True)
    goodwill = sub.add_parser("fund-goodwill",help="CPX 확인 후 게시자 수입 0인 회원 보상에 별도 지급 재원 대조")
    for k in ("tx","ref","date","usd"):
        goodwill.add_argument("--"+k,required=True)
    fix = sub.add_parser("link-reversal",help="원거래가 불명확한 취소 연결")
    for k in ("event","original","evidence"):
        fix.add_argument("--"+k,required=True)
    sub.add_parser("payout-list",help="미처리 출금 목록 (주소 미표시)")
    detail = sub.add_parser("payout-detail",help="해당 송금의 수령 주소 확인")
    detail.add_argument("id")
    p = sub.add_parser("payout")
    p.add_argument("action",choices=("prepare","paid","cancel","not-sent"))
    p.add_argument("id")
    p.add_argument("--reference")
    p.add_argument("--date")
    model = sub.add_parser("plan",help="가정에 따른 월 목표 거래 수")
    for k,v in (("gross-usd","1"),("points","70"),("monthly-cost-usd","5"),
                ("krw-per-usd","1400"),("target-krw","100000"),("expense-per-credit-usd","0")):
        model.add_argument("--"+k,default=v)
    return root


class QuietHandler(WSGIRequestHandler):
    def log_message(self, fmt, *args):
        # The callback URL contains a bearer secret. Do not write it to access logs.
        pass


def launch(args):
    cfg = Config.load(os.environ,data_dir())
    if cfg.mode != "demo":
        raise L.Invalid("실서비스는 HTTPS 프록시 뒤에서 wsgi:application으로 시작하세요. README.md 참고.")
    with make_server("127.0.0.1",getattr(args,"port",0),None,handler_class=QuietHandler) as httpd:
        origin = f"http://127.0.0.1:{httpd.server_port}"
        app = Application(Config.load(os.environ,data_dir(),origin))
        httpd.set_app(app)
        print("Study Desk 데모  "+origin+"\n종료  Ctrl+C",flush=True)
        if not getattr(args,"no_open",False):
            threading.Timer(.3,webbrowser.open,args=(origin,)).start()
        httpd.serve_forever()


def stats_report(db, month):
    r = L.report(db)
    result = {k:(v if k=="reversed" else L.usd(v)) for k,v in r.items()}
    channels = [dict(row,margin=L.usd(row["margin"])) for row in L.channel_report(db)]
    out = {"all_time_usd":result,"channels_all_time":channels}
    if month:
        if not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])",month):
            raise L.Invalid("월 형식은 YYYY-MM입니다.")
        bank, fee = db.execute("SELECT coalesce(sum(bank),0),coalesce(sum(fee),0) FROM receipts WHERE substr(day,1,7)=?",(month,)).fetchone()
        paid = db.execute("SELECT coalesce(sum(amount),0) FROM withdrawals WHERE state='paid' AND substr(paid_day,1,7)=?",(month,)).fetchone()[0]
        member_due = db.execute("""SELECT coalesce(sum(CASE WHEN l.kind='credit' THEN c.reward ELSE -c.reward END),0)
             FROM lines l JOIN receipts r ON l.ref=r.ref JOIN credits c ON l.tx=c.tx
             WHERE substr(r.day,1,7)=? AND c.gross>0""",(month,)).fetchone()[0]
        capital = db.execute("SELECT coalesce(sum(capital),0) FROM goodwill_funds WHERE substr(day,1,7)=?",(month,)).fetchone()[0]
        out["month_usd"] = dict(month=month,bank_received=L.usd(bank),provider_fees=L.usd(fee),
              member_rewards_on_statement=L.usd(member_due),paid_to_members=L.usd(paid),
              owner_funded_goodwill=L.usd(capital),publisher_after_member_rewards_before_overhead=L.usd(bank-member_due-capital),
              net_cash_flow=L.usd(bank+capital-paid))
    return out


def execute(args):
    command = args.command
    if command in (None,"serve"):
        return launch(args)
    if command == "plan":
        return plan(args.gross_usd,args.points,args.monthly_cost_usd,args.krw_per_usd,args.target_krw,args.expense_per_credit_usd)
    cfg = Config.load(os.environ,data_dir())
    if command == "callback-template":
        template = cfg.origin+"/callbacks/cpx/<CPX_CALLBACK_TOKEN>?state={status}&tx={trans_id}&uid={user_id}&gross={amount_usd}&points={amount_local}"
        return template + ("&txhash={secure_hash}" if cfg.tx_hash else "")
    Application(cfg)
    with closing(L.connect(cfg.db)) as db:
        if command in ("member","recover"):
            uid,access = L.enrol(db,args.existing_id,getattr(args,"channel",None),command=="recover")
            return dict(member_id=uid,private_access_code=access,message="이미 가입됨" if not access else "개별 전달용 코드")
        if command == "report":
            return stats_report(db,args.month)
        if command == "receipt":
            with open(args.csv,encoding="utf-8-sig",newline="") as f:
                items = L.read_statement(f)
            return L.reconcile(db,args.ref,args.date,L.units(args.bank_usd,signed=True),L.units(args.fee_usd),items)
        if command == "fund-goodwill":
            return L.fund_goodwill(db,args.tx,args.ref,args.date,L.units(args.usd))
        if command == "link-reversal":
            L.link_reversal(db,args.event,args.original,args.evidence)
            return "대조 완료"
        if command == "payout-list":
            return [dict(id=r["id"],member=r["member"],state=r["state"],usd=L.usd(r["amount"]))
                    for r in db.execute("SELECT * FROM withdrawals WHERE state IN ('requested','processing') ORDER BY rowid")]
        if command == "payout-detail":
            row = db.execute("SELECT * FROM withdrawals WHERE id=?", (L.ident(args.id),)).fetchone()
            if not row:
                raise L.Invalid("출금 신청을 찾을 수 없습니다.")
            return dict(id=row["id"],usd=L.usd(row["amount"]),state=row["state"],destination=row["destination"],transfer=row["transfer"])
        if command == "payout":
            return L.payout(db,args.action,args.id,args.reference,args.date)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        result = execute(parsers().parse_args())
        if result is not None:
            print(result if isinstance(result,str) else json.dumps(result,ensure_ascii=False,indent=2))
    except (L.Invalid,OSError,ValueError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(2)
    except KeyboardInterrupt:
        pass
