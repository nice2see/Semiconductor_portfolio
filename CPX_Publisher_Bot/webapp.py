import hashlib
import hmac
import html
import re
import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import ledger as L
import member_login

HERE = Path(__file__).resolve().parent
NOTICE = "2026-12-04-v1"
PROVIDER = "https://offers.cpx-research.com/index.php"
PRIVACY = "https://cpx-research.com/en/privacy.php"


def esc(value):
    return html.escape(str(value), quote=True)


@dataclass(frozen=True)
class Config:
    mode: str
    origin: str
    db: Path
    app: str = "demo"
    secret: str = ""
    token: str = ""
    credit: str = "1"
    reversal: str = "2"
    contact: str = ""
    tx_hash: bool = False
    ack: str = "1"
    sso_origin: str = ""
    sso_key: str = ""

    @classmethod
    def load(cls, env, data, origin="http://127.0.0.1:8766"):
        mode = env.get("PUBLISHER_MODE", "demo")
        if mode == "demo":
            return cls(mode, origin, data/"demo.sqlite3")
        if mode != "live":
            raise L.Invalid("PUBLISHER_MODE 값은 demo 또는 live입니다.")
        def required(name):
            value = env.get(name, "").strip()
            if not value:
                raise L.Invalid(name + " 설정이 필요합니다.")
            return value
        origin = required("PUBLISHER_ORIGIN").rstrip("/")
        parsed = urlsplit(origin)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.path or parsed.query or parsed.fragment:
            raise L.Invalid("PUBLISHER_ORIGIN에는 공개 HTTPS 주소만 입력하세요.")
        app, secret, token = required("CPX_APP_ID"), required("CPX_APP_SECRET"), required("CPX_CALLBACK_TOKEN")
        if not re.fullmatch(r"[1-9][0-9]{0,12}", app) or not re.fullmatch(r"[0-9a-f]{64}", token) or secret == token:
            raise L.Invalid("앱 ID 또는 독립적인 64자 hex 콜백 키를 확인하세요.")
        yes, no = L.ident(required("CPX_CREDIT_STATUS")), L.ident(required("CPX_REVERSAL_STATUS"))
        contact = required("PUBLISHER_CONTACT")
        if yes == no or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", contact):
            raise L.Invalid("상이한 상태 코드와 운영자 이메일이 필요합니다.")
        sign = env.get("CPX_TX_HASH", "off")
        ack = env.get("CPX_ACK", "1")
        if sign not in ("off","md5-tx-dash-secret") or ack not in ("1","OK","ok"):
            raise L.Invalid("콜백 검증 또는 성공 응답 설정을 확인하세요.")
        sso_origin = env.get("PUBLISHER_SSO_ORIGIN","").rstrip("/")
        sso_key = env.get("PUBLISHER_SSO_KEY","")
        if sso_origin or sso_key:
            source = urlsplit(sso_origin)
            if (source.scheme != "https" or not source.hostname or source.username is not None or source.path or source.query or source.fragment
                or not re.fullmatch("[a-f0-9]{64}",sso_key) or sso_key in (token,secret)):
                raise L.Invalid("SSO에는 신뢰하는 원서비스의 HTTPS 주소와 별도 키가 필요합니다.")
        return cls(mode, origin, data/"live.sqlite3", app, secret, token, yes, no, contact, sign != "off", ack,sso_origin,sso_key)


def fields(raw):
    if len(raw) > 8192:
        raise L.Invalid("요청이 너무 큽니다.")
    try:
        values = parse_qs(raw, keep_blank_values=True, max_num_fields=20, errors="strict")
    except (UnicodeError, ValueError) as exc:
        raise L.Invalid("요청을 읽을 수 없습니다.") from exc
    if any(len(v) != 1 for v in values.values()):
        raise L.Invalid("중복된 필드가 있습니다.")
    return {k:v[0] for k,v in values.items()}


def provider_hash(value, secret):
    # CPX's wall protocol specifies MD5; member credentials use independent secrets.
    return hashlib.md5((value + "-" + secret).encode()).hexdigest()


def wall_url(cfg, uid, channel):
    return PROVIDER + "?" + urlencode(dict(app_id=cfg.app, ext_user_id=uid, subid_1=channel,
                                           secure_hash=provider_hash(uid, cfg.secret)))


def callback(db, cfg, data):
    tx = L.ident(data.get("tx"))
    if cfg.tx_hash:
        expected = provider_hash(tx, cfg.secret)
        if not secrets.compare_digest(expected.encode(), data.get("txhash", "").lower().encode()):
            raise PermissionError
    state, uid = data.get("state"), data.get("uid")
    if state == cfg.credit:
        return L.record(db, "credit", tx, uid, L.units(data.get("gross")), L.units(data.get("points"), places=4))
    if state == cfg.reversal:
        return L.record(db, "reversal", tx, uid, original=data.get("original") or None)
    raise L.Invalid("알 수 없는 CPX 상태입니다.")


def form(action, label, csrf="", inputs="", quiet=False):
    token = f'<input type="hidden" name="csrf" value="{esc(csrf)}">' if csrf else ""
    style = ' class="quiet"' if quiet else ""
    return f'<form method="post" action="{action}">{token}{inputs}<button{style}>{esc(label)}</button></form>'


def page(title, body, cfg):
    mode = "로컬 데모 · 가상 USD" if cfg.mode == "demo" else "회원 서비스"
    return f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{esc(title)} · Study Desk</title><link rel="stylesheet" href="/style.css"></head><body>
    <header><a href="/">Study Desk</a><nav><a href="/account">내 계정</a><a href="/privacy">데이터 안내</a></nav></header>
    <main><p class="mode">{mode}</p>{body}</main></body></html>'''


def study_home(cfg, data):
    defaults = {"done":"60", "average":"64", "remaining":"60", "target":"70"}
    values = {k:data.get(k,v) for k,v in defaults.items()}
    def numeric(k, high):
        v = values[k]
        if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,3})?", v) or Decimal(v) > high:
            raise L.Invalid("학점과 점수 범위를 확인해 주세요.")
        return Decimal(v)
    done, average = numeric("done",9999), numeric("average",100)
    remaining, target = numeric("remaining",9999), numeric("target",100)
    if remaining == 0:
        raise L.Invalid("남은 학점은 0보다 커야 합니다.")
    required = (target*(done+remaining) - average*done)/remaining
    result = "이미 확보" if required <= 0 else "100% 초과" if required > 100 else f"{required:.2f}%"
    labels = {"done":"이수 학점","average":"현재 가중평균 (%)","remaining":"남은 학점","target":"목표 평균 (%)"}
    inputs = "".join(f'<label>{label}<input name="{k}" type="number" min="0" max="{9999 if k in ("done","remaining") else 100}" step="any" required value="{esc(values[k])}"></label>' for k,label in labels.items())
    body = f'''<h1>목표 평균 계산기</h1><p>남은 학점에서 필요한 평균 점수를 계산해 봐.</p>
    <div class="grid"><section><form method="get" action="/"><div class="fields">{inputs}</div>
    <button>필요한 점수 계산</button></form></section><section class="feature"><h2>남은 과목의 목표 평균</h2>
    <strong class="big">{esc(result)}</strong><p>학점 가중평균 기준이야. 학년별 가중치와 학위 등급 규정은 따로 적용해.</p></section></div>'''
    if cfg.mode == "demo":
        body += "<section><h2>게시자 봇 체험</h2><p>가상 적립부터 입금 대조까지 직접 실행해 볼 수 있어.</p>" + form("/demo/login","데모 열기") + "</section>"
    return page("목표 평균 계산기",body,cfg)


def privacy(cfg):
    contact = esc(cfg.contact) if cfg.mode == "live" else "데모 운영자"
    return page("데이터 안내", f'''<h1>데이터 안내</h1><section><h2>계산기와 선택형 설문</h2>
      <p>계산기는 로그인 없이 쓸 수 있어. 입력 점수는 이 앱의 데이터베이스에 저장하지 않아.</p>
      <p>회원이 동의하고 설문을 열면 CPX에 임의 회원 ID와 유입 경로 코드가 전달돼. CPX가 브라우저에서 IP, 기기 정보와 활동 데이터를 수집하고 설문 제공자와 처리할 수 있어. 답변은 설문 제공자에게 직접 제출해.</p>
      <p>이 서비스는 로그인 세션 쿠키, 동의 이력, 설문 열기 기록, 거래와 정산 내역을 보관해. 출금 요청 이메일은 처리 중에만 보관하며 지급 또는 취소 시 요청에서 지워. 거래 내역에는 이체 참조가 남아.</p>
      <p>계정에서 향후 설문 공유 동의를 철회할 수 있어. 계정 정보 열람·삭제는 운영자 {contact}에게 회원 ID와 함께 요청해. CPX에 이미 전달된 정보의 처리는 CPX 정책을 확인해.</p>
      <a href="{PRIVACY}" rel="noreferrer">CPX 개인정보 안내</a></section>''',cfg)


def cards(pairs):
    return '<div class="cards">' + "".join(f'<div><span>{esc(label)}</span><b>&#36;{L.usd(n)}</b></div>' for label,n in pairs) + "</div>"


def account(db, cfg, user, csrf):
    if not user:
        content = "<h1>회원 로그인</h1><section>" + form("/login", "로그인", inputs='<label>개인 접속 코드<input type="password" name="key" autocomplete="current-password" required></label>') + "</section>"
        if cfg.mode == "demo":
            content += form("/demo/login","가상 회원으로 열기")
        return page("회원 로그인",content,cfg)
    uid, b = user["id"], L.balance(db, user["id"])
    body = "<h1>회원 지갑</h1>" + cards([("적립 예정", b["pending"]), ("출금 가능",max(0,b["available"])),("출금 처리 중",b["held"]),("누적 지급",b["paid"])])
    if b["unmatched"] or b["available"] < 0:
        body += "<p class='notice'>취소 대조 또는 잔액 조정이 진행 중이야. 다음 지급 전에 정산 내역을 확인해.</p>"
    body += '<section><h2>선택형 설문</h2><p>1포인트는 US $0.01이야. 보통 CPX 입금을 대조한 뒤 보상을 출금할 수 있어. 고객지원 보상은 운영자 재원을 확인한 뒤 지급해. 기본 정산 기한은 청구 후 90일이며 취소된 건은 차감돼.</p>'
    consent = '<label class="check"><input name="consent" value="yes" type="checkbox" required> CPX에 회원 ID·유입 경로를 전달하고 기기·이용 데이터가 수집되는 데 동의해. <a href="/privacy">데이터 안내</a></label>'
    body += form("/wall","설문 열기" if cfg.mode=="live" else "가상 설문 열기",csrf,consent) + "</section>"
    if cfg.mode == "demo":
        body += "<section><h2>정산 시뮬레이션</h2><p>예시 한 건의 총액은 $10, 회원 몫은 $7이야. 실제 매출과 송금은 발생하지 않아.</p><div class='actions'>"
        for path,label in (("credit","예시 적립"),("replay","같은 통지 재전송"),("settle","입금 대조"),("reverse","최근 적립 취소"),("pay","가상 출금 지급")):
            body += form("/demo/"+path,label,csrf,quiet=True)
        body += "</div></section>"
        totals = L.report(db)
        body += "<section><h2>운영자 장부 · 데모 전체</h2>" + cards([("취소 반영 총매출",totals["gross"]),("회원 보상",totals["rewards"]),("비용 전 운영자 몫",totals["margin"]),("CPX 대조 입금",totals["bank"])]) + "</section>"
    body += "<section><h2>출금 신청</h2><p>정산 잔액이 $5 이상이면 센트 단위의 잔액 전체를 요청할 수 있어. 운영자가 PayPal로 지급해.</p>"
    if b["available"] >= L.MIN_CASHOUT and not b["held"] and not b["unmatched"]:
        target = '<input type="hidden" name="email" value="demo@example.invalid">' if cfg.mode == "demo" else '<label>수령용 PayPal 이메일<input type="email" name="email" required></label>'
        body += form("/cashout","출금 신청",csrf,target+f'<input type="hidden" name="request" value="{secrets.token_hex(16)}">')
    orders = db.execute("SELECT state,amount FROM withdrawals WHERE member=? ORDER BY rowid DESC LIMIT 5",(uid,)).fetchall()
    names = {"requested":"신청 접수","processing":"송금 준비","paid":"지급 완료","cancelled":"신청 취소"}
    for order in orders:
        body += f'<p>{names[order["state"]]} <b>&#36;{L.usd(order["amount"])}</b></p>'
    body += "</section><section><h2>최근 적립 내역</h2>"
    rows = db.execute("SELECT * FROM earnings WHERE member=? ORDER BY at DESC, tx DESC LIMIT 10",(uid,)).fetchall()
    if not rows:
        body += "<p>아직 적립 내역이 없어.</p>"
    for row in rows:
        status = "취소" if row["reversed"] else "입금 대조 완료" if row["cleared"] else "입금 대기"
        body += f'<div class="line"><span>{esc(row["tx"])} · {status}</span><b>&#36;{L.usd(row["reward"])}</b></div>'
    body += "</section><p>회원 ID <code>"+esc(uid)+"</code></p><div class='actions'>"+form("/withdraw-consent","설문 공유 동의 철회",csrf,quiet=True)+form("/logout","로그아웃",csrf,quiet=True)+"</div>"
    return page("회원 지갑",body,cfg)


def demo_action(db, action, uid):
    latest = db.execute("SELECT tx FROM credits WHERE member=? ORDER BY rowid DESC LIMIT 1",(uid,)).fetchone()
    if action in ("credit","replay","reverse"):
        if not latest and action != "credit":
            raise L.Invalid("먼저 예시 적립을 실행해 주세요.")
        tx = "demo-"+secrets.token_hex(6) if action == "credit" else latest["tx"]
        if action == "reverse":
            L.record(db, "reversal", tx, uid)
        else:
            L.record(db, "credit", tx, uid, 10*L.USD, 7*L.USD)
    elif action == "settle":
        items = []
        for row in db.execute("SELECT * FROM earnings WHERE member=?", (uid,)):
            if not row["cleared"] and not row["reversed"]:
                items.append(("credit", row["tx"], row["gross"]))
            if row["cleared"] and row["reversed"] and not db.execute(
                "SELECT 1 FROM lines WHERE tx=? AND kind='reversal'", (row["tx"],)).fetchone():
                items.append(("reversal", row["tx"], -row["gross"]))
        if items:
            L.reconcile(db, "demo-"+secrets.token_hex(8),date.today().isoformat(),sum(i[2] for i in items),0,items)
    elif action == "pay":
        row = db.execute("SELECT id,state FROM withdrawals WHERE member=? AND state IN ('requested','processing')",(uid,)).fetchone()
        if not row:
            raise L.Invalid("먼저 출금을 신청해 주세요.")
        if row["state"] == "requested":
            L.payout(db,"prepare",row["id"])
        L.payout(db,"paid",row["id"],"demo-"+row["id"],date.today().isoformat())
    else:
        raise L.Invalid("알 수 없는 데모 명령입니다.")


class Application:
    def __init__(self, cfg):
        self.cfg = cfg
        cfg.db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(L.connect(cfg.db)) as db:
            L.initialise(db,cfg.mode,cfg.app)
        self.style = (HERE/"style.css").read_text(encoding="utf-8")

    def __call__(self, environ, start_response):
        try:
            with closing(L.connect(self.cfg.db)) as db:
                status, content, kind, extras = self.dispatch(db,environ)
        except (L.Invalid, PermissionError, UnicodeError) as exc:
            status = 403 if isinstance(exc,PermissionError) else 409 if isinstance(exc,L.Conflict) else 400
            path = environ.get("PATH_INFO","")
            message = "요청을 인증할 수 없습니다." if status == 403 else str(exc)
            if path.startswith("/callbacks/"):
                content, kind = "Denied", "text/plain"
            else:
                content, kind = page("요청 확인",f'<h1>요청 확인</h1><p>{esc(message)}</p><a href="/account">계정으로 돌아가기</a>',self.cfg),"text/html"
            extras = []
        except sqlite3.OperationalError:
            status,content,kind,extras = 503,"Temporarily unavailable","text/plain",[("Retry-After","10")]
        body = content.encode("utf-8")
        headers = [("Content-Type",kind+"; charset=utf-8"),("Content-Length",str(len(body))),
                   ("Cache-Control","no-store"),("Referrer-Policy","same-origin"),("X-Content-Type-Options","nosniff"),
                   ("Content-Security-Policy","default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'; frame-src https://offers.cpx-research.com https://*.cpx-research.com")]
        if self.cfg.mode == "live":
            headers.append(("Strict-Transport-Security","max-age=31536000"))
        start_response(f"{status} {HTTPStatus(status).phrase}",headers+extras)
        return [body]

    def cookie(self, value, max_age):
        secure = "; Secure" if self.cfg.mode == "live" else ""
        return ("Set-Cookie",f"sd_session={value}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}")

    def dispatch(self, db, env):
        cfg = self.cfg
        path, method = env.get("PATH_INFO","/"), env.get("REQUEST_METHOD","GET")
        host = env.get("HTTP_HOST","").lower()
        if host != urlsplit(cfg.origin).netloc.lower():
            raise PermissionError
        missing = (404,"Not found","text/plain",[])
        def back(*headers):
            return 303,"","text/plain",[("Location","/account"),*headers]
        if path.startswith("/callbacks/"):
            if cfg.mode != "live":
                return missing
            if method != "GET":
                return 405,"Method not allowed","text/plain",[("Allow","GET")]
            supplied = path.removeprefix("/callbacks/cpx/")
            if not hmac.compare_digest(supplied.encode(),cfg.token.encode()):
                raise PermissionError
            callback(db,cfg,fields(env.get("QUERY_STRING","")))
            return 200,cfg.ack,"text/plain",[]
        if cfg.mode == "live" and path.startswith("/demo/"):
            return missing
        cookie = SimpleCookie()
        try:
            cookie.load(env.get("HTTP_COOKIE",""))
        except CookieError:
            pass
        raw = cookie["sd_session"].value if "sd_session" in cookie else ""
        user = db.execute("""SELECT m.* FROM members m JOIN sessions s ON m.id=s.member
                             WHERE token_hash=? AND expires>?""",(L.digest(raw),int(time.time()))).fetchone() if raw else None
        csrf = hmac.new(raw.encode(),b"form-v1",hashlib.sha256).hexdigest() if user else ""
        if method == "GET":
            if path == "/":
                return 200,study_home(cfg,fields(env.get("QUERY_STRING",""))),"text/html",[]
            if path == "/style.css":
                return 200,self.style,"text/css",[]
            if path == "/privacy":
                return 200,privacy(cfg),"text/html",[]
            if path == "/account":
                return 200,account(db,cfg,user,csrf),"text/html",[]
            return missing
        if method != "POST":
            return 405,"Method not allowed","text/plain",[("Allow","GET, POST")]
        if path == "/sso/enter" and not cfg.sso_key:
            return missing
        expected_origin = cfg.sso_origin if path == "/sso/enter" else cfg.origin
        if env.get("HTTP_ORIGIN") != expected_origin or env.get("CONTENT_TYPE","").split(";")[0] != "application/x-www-form-urlencoded":
            raise PermissionError
        length = env.get("CONTENT_LENGTH","") or "0"
        if not re.fullmatch("[0-9]{1,5}",length) or int(length)>8192:
            raise L.Invalid("요청 길이를 확인해 주세요.")
        data = fields(env["wsgi.input"].read(int(length)).decode("utf-8"))
        if path == "/sso/enter":
            token = member_login.consume(db,cfg.sso_key,data.get("ticket",""))
            return back(self.cookie(token,30*86400))
        if path in ("/login","/demo/login"):
            with L.write(db):
                if path == "/demo/login":
                    if user:
                        return back()
                    uid,_ = L.member(db,"local-demo")
                else:
                    who = db.execute("SELECT id FROM members WHERE access_hash=?",(L.digest(data.get("key","")),)).fetchone()
                    if not who:
                        raise PermissionError
                    uid = who["id"]
                if raw:
                    db.execute("DELETE FROM sessions WHERE token_hash=?", (L.digest(raw),))
                token = L.session(db,uid)
            return back(self.cookie(token,30*86400))
        if not user or not secrets.compare_digest(csrf.encode(),data.get("csrf","").encode()):
            raise PermissionError
        uid = user["id"]
        if path == "/logout":
            db.execute("DELETE FROM sessions WHERE token_hash=?", (L.digest(raw),))
            return back(self.cookie("",0))
        if path == "/wall":
            if data.get("consent") != "yes":
                raise L.Invalid("선택형 설문의 데이터 안내를 확인해 주세요.")
            with L.write(db):
                db.execute("INSERT INTO consent_log(member,version,action) VALUES(?,?,'allow')",(uid,NOTICE))
                db.execute("INSERT INTO launches(member) VALUES(?)",(uid,))
            if cfg.mode == "demo":
                return back()
            url = esc(wall_url(cfg,uid,user["channel"]))
            body = f'<h1>CPX 설문</h1><p><a href="{url}" target="_blank" rel="noopener noreferrer">설문을 새 탭에서 열기</a> · <a href="/account">내 계정</a></p><iframe title="CPX 설문 목록" src="{url}" referrerpolicy="no-referrer"></iframe>'
            return 200,page("CPX 설문",body,cfg),"text/html",[]
        if path == "/withdraw-consent":
            db.execute("INSERT INTO consent_log(member,version,action) VALUES(?,?,'withdraw')",(uid,NOTICE))
            return back()
        if path == "/cashout":
            L.request_cashout(db,uid,data.get("email",""),data.get("request",""))
            return back()
        if cfg.mode == "demo" and path.startswith("/demo/"):
            demo_action(db,path.removeprefix("/demo/"),uid)
            return back()
        return missing
