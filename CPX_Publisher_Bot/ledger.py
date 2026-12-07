"""Amounts are integer millionths of USD. One site point is one US cent."""
import csv
import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation

USD = 1_000_000
CENT = 10_000
MIN_CASHOUT = 5 * USD
ID = re.compile(r"[A-Za-z0-9_.:-]{1,120}\Z")


class Invalid(ValueError):
    pass


class Conflict(Invalid):
    pass


def ident(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise Invalid("식별자를 확인해 주세요.")
    return value


def units(value, places=6, signed=False):
    raw = str(value)
    # Bound size before conversion and reject rounding, exponents and NaN.
    pattern = (r"-?" if signed else "") + r"[0-9]{1,8}(?:\.[0-9]{1,12})?"
    if not re.fullmatch(pattern, raw):
        raise Invalid("금액 형식이 올바르지 않습니다.")
    try:
        scaled = Decimal(raw) * (10 ** places)
    except InvalidOperation as exc:
        raise Invalid("금액을 읽을 수 없습니다.") from exc
    if scaled != scaled.to_integral_value():
        raise Invalid("금액 정밀도가 지원 범위를 넘습니다.")
    return int(scaled)


def usd(value):
    amount = f"{Decimal(value) / USD:.6f}"
    whole, fraction = amount.split(".")
    return whole + "." + fraction.rstrip("0").ljust(2, "0")


def day(value):
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise Invalid("날짜는 YYYY-MM-DD 형식입니다.") from exc
    if parsed.isoformat() != value:
        raise Invalid("날짜는 YYYY-MM-DD 형식입니다.")
    return value


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def connect(path):
    db = sqlite3.connect(path, timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


SCHEMA = """
CREATE TABLE IF NOT EXISTS identity(mode TEXT, app TEXT);
CREATE TABLE IF NOT EXISTS members(
 id TEXT PRIMARY KEY, access_hash TEXT UNIQUE NOT NULL, channel TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS enrolments(
 source_hash TEXT PRIMARY KEY, member TEXT UNIQUE NOT NULL REFERENCES members);
CREATE TABLE IF NOT EXISTS sso_used(nonce TEXT PRIMARY KEY, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
 token_hash TEXT PRIMARY KEY, member TEXT NOT NULL REFERENCES members, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS launches(member TEXT NOT NULL REFERENCES members, at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS consent_log(
 member TEXT NOT NULL REFERENCES members, version TEXT NOT NULL, action TEXT NOT NULL, at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS credits(
 tx TEXT PRIMARY KEY, member TEXT NOT NULL REFERENCES members, gross INTEGER NOT NULL CHECK(gross>=0),
 reward INTEGER NOT NULL CHECK(reward>=0 AND (gross=0 OR reward<=gross)), at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS reversals(
 event TEXT PRIMARY KEY, tx TEXT UNIQUE NOT NULL, member TEXT NOT NULL REFERENCES members, at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS repairs(event TEXT, old_tx TEXT, new_tx TEXT, evidence TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS receipts(ref TEXT PRIMARY KEY, day TEXT NOT NULL, bank INTEGER NOT NULL, fee INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS goodwill_funds(
 tx TEXT PRIMARY KEY REFERENCES credits, ref TEXT UNIQUE NOT NULL, day TEXT NOT NULL, capital INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS lines(
 ref TEXT NOT NULL REFERENCES receipts, tx TEXT NOT NULL REFERENCES credits,
 kind TEXT NOT NULL CHECK(kind IN ('credit','reversal')), amount INTEGER NOT NULL, PRIMARY KEY(tx,kind));
CREATE TABLE IF NOT EXISTS withdrawals(
 id TEXT PRIMARY KEY, member TEXT NOT NULL REFERENCES members, amount INTEGER NOT NULL,
 destination TEXT, state TEXT NOT NULL CHECK(state IN ('requested','processing','paid','cancelled')),
 transfer TEXT UNIQUE, requested_at TEXT DEFAULT CURRENT_TIMESTAMP, paid_day TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_request ON withdrawals(member) WHERE state IN ('requested','processing');
CREATE TABLE IF NOT EXISTS failed_transfers(
 withdrawal TEXT PRIMARY KEY REFERENCES withdrawals, evidence TEXT NOT NULL, at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS credits_member ON credits(member);
CREATE INDEX IF NOT EXISTS reversals_member ON reversals(member);
CREATE INDEX IF NOT EXISTS launches_member ON launches(member);
CREATE VIEW IF NOT EXISTS earnings AS
 SELECT c.*, r.tx IS NOT NULL AS reversed,
        CASE WHEN c.gross=0 AND c.reward>0 THEN f.tx IS NOT NULL ELSE l.tx IS NOT NULL END AS cleared
 FROM credits c LEFT JOIN reversals r ON r.tx=c.tx
 LEFT JOIN lines l ON l.tx=c.tx AND l.kind='credit' LEFT JOIN goodwill_funds f ON f.tx=c.tx;
"""


def initialise(db, mode, app):
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    with write(db):
        row = db.execute("SELECT mode,app FROM identity").fetchone()
        if row and tuple(row) != (mode, app):
            raise Conflict("이 데이터베이스는 다른 모드 또는 CPX 앱에 속합니다.")
        if not row:
            db.execute("INSERT INTO identity VALUES(?,?)", (mode, app))


def member(db, channel):
    key, uid = secrets.token_urlsafe(32), secrets.token_hex(16)
    db.execute("INSERT INTO members VALUES(?,?,?)", (uid, digest(key), ident(channel)))
    return uid, key


def existing_member(db, existing_id, channel):
    """Resolve a host account inside the caller's write transaction."""
    source = digest(ident(existing_id))
    old = db.execute("SELECT member FROM enrolments WHERE source_hash=?", (source,)).fetchone()
    if old:
        return old["member"], None
    uid, key = member(db, channel)
    db.execute("INSERT INTO enrolments VALUES(?,?)", (source,uid))
    return uid, key


def enrol(db, existing_id, channel=None, rotate=False):
    with write(db):
        if not rotate:
            return existing_member(db,existing_id,channel)
        old = db.execute("SELECT member FROM enrolments WHERE source_hash=?", (digest(ident(existing_id)),)).fetchone()
        if not old:
            raise Invalid("등록된 원서비스 회원이 아닙니다.")
        uid, key = old["member"], secrets.token_urlsafe(32)
        db.execute("UPDATE members SET access_hash=? WHERE id=?", (digest(key),uid))
        db.execute("DELETE FROM sessions WHERE member=?", (uid,))
        return uid, key


def session(db, uid):
    key = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(key), uid, now + 30 * 86400))
    return key


def record(db, kind, event, uid, gross=None, reward=None, original=None):
    event, uid, tx = ident(event), ident(uid), ident(original or event)
    if kind not in ("credit", "reversal") or (kind == "credit" and tx != event):
        raise Invalid("거래 종류 또는 원거래 참조 오류입니다.")
    if kind == "credit" and (type(gross) is not int or type(reward) is not int
                              or gross < 0 or reward < 0 or (gross > 0 and reward > gross)):
        raise Invalid("회원 표시 보상과 게시자 총액을 확인해 주세요.")
    with write(db):
        if not db.execute("SELECT 1 FROM members WHERE id=?", (uid,)).fetchone():
            raise Invalid("등록되지 않은 회원입니다.")
        credit = db.execute("SELECT member,gross,reward FROM credits WHERE tx=?", (tx,)).fetchone()
        reversal = db.execute("SELECT event,member FROM reversals WHERE tx=?", (tx,)).fetchone()
        if (credit and credit["member"] != uid) or (reversal and reversal["member"] != uid):
            raise Conflict("거래 소유자가 다릅니다.")
        if kind == "credit":
            if credit:
                if tuple(credit) != (uid, gross, reward):
                    raise Conflict("동일 거래의 금액이 다릅니다.")
                return "duplicate"
            db.execute("INSERT INTO credits(tx,member,gross,reward) VALUES(?,?,?,?)",
                       (tx, uid, gross, reward))
        else:
            previous = db.execute("SELECT tx,member FROM reversals WHERE event=?", (event,)).fetchone()
            if previous and tuple(previous) == (tx, uid):
                return "duplicate"
            if previous and previous["member"] == uid and db.execute(
                    "SELECT 1 FROM repairs WHERE event=? AND old_tx=? AND new_tx=?", (event,tx,previous["tx"])).fetchone():
                return "duplicate"
            if previous or reversal:
                raise Conflict("취소가 다른 거래에 이미 연결돼 있습니다.")
            db.execute("INSERT INTO reversals(event,tx,member) VALUES(?,?,?)", (event, tx, uid))
    return "recorded"


def link_reversal(db, event, original, evidence):
    event, original, evidence = ident(event), ident(original), ident(evidence)
    with write(db):
        r = db.execute("SELECT * FROM reversals WHERE event=?", (event,)).fetchone()
        c = db.execute("SELECT * FROM credits WHERE tx=?", (original,)).fetchone()
        if not r or not c or r["member"] != c["member"]:
            raise Conflict("동일 회원의 원거래를 확인해 주세요.")
        if r["tx"] == original:
            return
        if db.execute("SELECT 1 FROM credits WHERE tx=?", (r["tx"],)).fetchone():
            raise Conflict("이미 대조된 원거래입니다.")
        if db.execute("SELECT 1 FROM reversals WHERE tx=?", (original,)).fetchone():
            raise Conflict("대상 원거래에 이미 취소가 있습니다.")
        db.execute("INSERT INTO repairs(event,old_tx,new_tx,evidence) VALUES(?,?,?,?)",
                   (event, r["tx"], original, evidence))
        db.execute("UPDATE reversals SET tx=? WHERE event=?", (original, event))


def read_statement(stream):
    reader = csv.DictReader(stream)
    if reader.fieldnames != ["kind", "tx_id", "usd"]:
        raise Invalid("CSV 첫 줄은 kind,tx_id,usd 입니다.")
    lines = []
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise Invalid("CSV 열 수가 올바르지 않습니다.")
        lines.append((row["kind"], ident(row["tx_id"]), units(row["usd"], signed=True)))
    return lines


def reconcile(db, ref, paid_day, bank, fee, items):
    ref, paid_day = ident(ref), day(paid_day)
    items = list(items)
    keys = {(tx, kind) for kind, tx, amount in items}
    if not items or len(keys) != len(items) or fee < 0 or sum(i[2] for i in items) - fee != bank:
        raise Invalid("입금액이 거래 합계에서 수수료를 뺀 금액과 일치해야 하며 행은 고유해야 합니다.")
    with write(db):
        if db.execute("SELECT 1 FROM goodwill_funds WHERE ref=?",(ref,)).fetchone():
            raise Conflict("이 계좌 참조는 이미 운영자 자금으로 기록됐습니다.")
        previous = db.execute("SELECT day,bank,fee FROM receipts WHERE ref=?", (ref,)).fetchone()
        if previous:
            old = sorted(tuple(r) for r in db.execute("SELECT kind,tx,amount FROM lines WHERE ref=?", (ref,)))
            if tuple(previous) == (paid_day, bank, fee) and old == sorted(items):
                return "duplicate"
            raise Conflict("기존 입금 참조와 내용이 다릅니다.")
        for kind, tx, amount in items:
            row = db.execute("SELECT * FROM earnings WHERE tx=?", (ident(tx),)).fetchone()
            if not row or kind not in ("credit", "reversal"):
                raise Invalid("일치하는 원거래를 찾을 수 없습니다.")
            expected = row["gross"] if kind == "credit" else -row["gross"]
            if amount != expected or (kind == "reversal" and not row["reversed"]):
                raise Conflict("원거래 금액 또는 취소 상태가 명세와 다릅니다.")
            if kind == "reversal" and (tx, "credit") not in keys:
                if not db.execute("SELECT 1 FROM lines WHERE tx=? AND kind='credit'",(tx,)).fetchone():
                    raise Conflict("취소 정산에 해당하는 원입금이 없습니다.")
            if db.execute("SELECT 1 FROM lines WHERE tx=? AND kind=?", (tx, kind)).fetchone():
                raise Conflict("다른 입금에서 이미 정산된 거래입니다.")
        db.execute("INSERT INTO receipts VALUES(?,?,?,?)", (ref, paid_day, bank, fee))
        db.executemany("INSERT INTO lines VALUES(?,?,?,?)",
                       [(ref, tx, kind, amount) for kind, tx, amount in items])
    return "recorded"


def fund_goodwill(db, tx, ref, paid_day, amount):
    tx,ref,paid_day = ident(tx),ident(ref),day(paid_day)
    with write(db):
        old = db.execute("SELECT ref,day,capital FROM goodwill_funds WHERE tx=?",(tx,)).fetchone()
        if old and tuple(old)==(ref,paid_day,amount):
            return "duplicate"
        known = db.execute("SELECT ref FROM receipts WHERE ref=? UNION ALL SELECT ref FROM goodwill_funds WHERE ref=?",(ref,ref)).fetchone()
        row = db.execute("SELECT * FROM earnings WHERE tx=?", (tx,)).fetchone()
        if old or known or not row or row["reversed"] or row["gross"] or row["reward"] != amount or amount<=0:
            raise Conflict("게시자 수입 0인 미취소 보상과 실제 별도 자금 이체를 대조해 주세요.")
        db.execute("INSERT INTO goodwill_funds VALUES(?,?,?,?)",(tx,ref,paid_day,amount))
    return "recorded"


def balance(db, uid):
    pending, cleared = db.execute("""
        SELECT coalesce(sum(CASE WHEN cleared=0 THEN reward ELSE 0 END),0),
               coalesce(sum(CASE WHEN cleared=1 THEN reward ELSE 0 END),0)
        FROM earnings WHERE member=? AND reversed=0""", (uid,)).fetchone()
    held, paid = db.execute("""
        SELECT coalesce(sum(CASE WHEN state IN ('requested','processing') THEN amount ELSE 0 END),0),
               coalesce(sum(CASE WHEN state='paid' THEN amount ELSE 0 END),0)
        FROM withdrawals WHERE member=?""", (uid,)).fetchone()
    unmatched = db.execute("""SELECT count(*) FROM reversals r LEFT JOIN credits c ON c.tx=r.tx
                              WHERE r.member=? AND c.tx IS NULL""", (uid,)).fetchone()[0]
    return dict(pending=pending, cleared=cleared, held=held, paid=paid,
                available=cleared-held-paid, unmatched=unmatched)


def request_cashout(db, uid, email, key):
    key = ident(key)
    if len(email) > 254 or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", email):
        raise Invalid("수령용 PayPal 이메일을 확인해 주세요.")
    with write(db):
        old = db.execute("SELECT member,destination FROM withdrawals WHERE id=?", (key,)).fetchone()
        if old:
            if old["member"] != uid or (old["destination"] and old["destination"] != email):
                raise Conflict("출금 참조가 중복됩니다.")
            return key
        b = balance(db, uid)
        amount = b["available"] // CENT * CENT
        if b["held"] or b["unmatched"] or amount < MIN_CASHOUT:
            raise Conflict("정산된 잔액 $5 이상이며 보류 중인 출금·미대조 취소가 없어야 합니다.")
        db.execute("INSERT INTO withdrawals(id,member,amount,destination,state) VALUES(?,?,?,?,'requested')",
                   (key, uid, amount, email))
    return key


def payout(db, action, key, reference=None, paid_day=None):
    with write(db):
        row = db.execute("SELECT * FROM withdrawals WHERE id=?", (ident(key),)).fetchone()
        if not row:
            raise Invalid("출금 신청을 찾을 수 없습니다.")
        state = row["state"]
        if action == "prepare":
            if state != "requested":
                raise Conflict("새 출금 신청만 송금 준비할 수 있습니다. 기존 이체 내역을 확인하세요.")
            b = balance(db, row["member"])
            bank = db.execute("SELECT coalesce(sum(bank),0) FROM receipts").fetchone()[0]
            capital = db.execute("SELECT coalesce(sum(capital),0) FROM goodwill_funds").fetchone()[0]
            committed = db.execute("SELECT coalesce(sum(amount),0) FROM withdrawals WHERE state IN ('paid','processing')").fetchone()[0]
            if b["available"] < 0 or b["unmatched"] or bank+capital-committed < row["amount"]:
                raise Conflict("취소 또는 잔액 부족으로 송금 준비가 보류됐습니다.")
            db.execute("UPDATE withdrawals SET state='processing' WHERE id=?", (key,))
        elif action == "paid":
            reference, paid_day = ident(reference), day(paid_day)
            if state == "paid" and row["transfer"] == reference and row["paid_day"] == paid_day:
                return "duplicate"
            if state != "processing" or db.execute("SELECT 1 FROM withdrawals WHERE transfer=?", (reference,)).fetchone():
                raise Conflict("출금 상태 또는 외부 이체 번호가 일치하지 않습니다.")
            db.execute("UPDATE withdrawals SET state='paid',destination=NULL,transfer=?,paid_day=? WHERE id=?",
                       (reference, paid_day, key))
        elif action == "cancel":
            if state == "cancelled":
                return "duplicate"
            if state != "requested":
                raise Conflict("준비에 들어간 이체는 자동 취소할 수 없습니다.")
            db.execute("UPDATE withdrawals SET state='cancelled',destination=NULL WHERE id=?", (key,))
        elif action == "not-sent":
            reference = ident(reference)
            proof = db.execute("SELECT evidence FROM failed_transfers WHERE withdrawal=?", (key,)).fetchone()
            if state == "cancelled" and proof and proof["evidence"] == reference:
                return "duplicate"
            if state != "processing":
                raise Conflict("외부 미송금 확인은 준비 중인 이체에만 적용됩니다.")
            db.execute("INSERT INTO failed_transfers(withdrawal,evidence) VALUES(?,?)",(key,reference))
            db.execute("UPDATE withdrawals SET state='cancelled',destination=NULL WHERE id=?", (key,))
        else:
            raise Invalid("출금 명령을 확인해 주세요.")
    return "recorded"


def report(db):
    gross, rewards, reversed_count = db.execute("""
      SELECT coalesce(sum(CASE WHEN reversed=0 THEN gross ELSE 0 END),0),
             coalesce(sum(CASE WHEN reversed=0 THEN reward ELSE 0 END),0),
             coalesce(sum(reversed),0) FROM earnings""").fetchone()
    bank, fees = db.execute("SELECT coalesce(sum(bank),0),coalesce(sum(fee),0) FROM receipts").fetchone()
    capital = db.execute("SELECT coalesce(sum(capital),0) FROM goodwill_funds").fetchone()[0]
    paid = db.execute("SELECT coalesce(sum(amount),0) FROM withdrawals WHERE state='paid'").fetchone()[0]
    return dict(gross=gross, rewards=rewards, margin=gross-rewards, bank=bank, fees=fees,
                owner_capital=capital,paid=paid, cash=bank+capital-paid, reversed=reversed_count)


def channel_report(db):
    return db.execute("""
        WITH opens AS (SELECT DISTINCT member FROM launches),
        work AS (SELECT member, count(*) AS credits, sum(gross-reward) AS margin FROM earnings
                 WHERE reversed=0 GROUP BY member)
        SELECT m.channel AS channel, count(*) AS members, count(o.member) AS openers,
               coalesce(sum(w.credits),0) AS credits, coalesce(sum(w.margin),0) AS margin
        FROM members m LEFT JOIN opens o ON m.id=o.member LEFT JOIN work w ON m.id=w.member
        GROUP BY m.channel ORDER BY m.channel""").fetchall()
