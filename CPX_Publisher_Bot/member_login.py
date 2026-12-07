"""Server-side single sign-on for existing members of one trusted website."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time

import ledger as L


def make_ticket(secret, existing_id, channel):
    """Call only on the host server, after authenticating the member."""
    raw = json.dumps([L.ident(existing_id),L.ident(channel),int(time.time())+120,secrets.token_hex(16)],
                     separators=(",",":")).encode()
    payload = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    mac = hmac.new(bytes.fromhex(secret),payload.encode(),hashlib.sha256).hexdigest()
    return payload + "." + mac


def consume(db, secret, ticket):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,900}\.[0-9a-f]{64}",ticket):
        raise PermissionError
    payload, signature = ticket.split(".")
    expected = hmac.new(bytes.fromhex(secret),payload.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):
        raise PermissionError
    try:
        existing, channel, expires, nonce = json.loads(base64.urlsafe_b64decode(payload+"==="))
    except (ValueError,TypeError) as exc:
        raise PermissionError from exc
    now = int(time.time())
    if type(expires) is not int or not now < expires <= now+120 or not isinstance(nonce,str) or not re.fullmatch("[0-9a-f]{32}",nonce):
        raise PermissionError
    L.ident(existing)
    L.ident(channel)
    with L.write(db):
        db.execute("DELETE FROM sso_used WHERE expires<=?",(now,))
        used = db.execute("INSERT OR IGNORE INTO sso_used VALUES(?,?)",(nonce,expires))
        if used.rowcount != 1:
            raise PermissionError
        uid,_ = L.existing_member(db,existing,channel)
        return L.session(db,uid)
