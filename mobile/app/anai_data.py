"""A.N AI mobile — data layer (reads only, never writes to the A.N Group's systems).

Sources
  * Central account (Firebase "AN CENTRAL ONE"): sign in once with the owner's email + password.
      - private/webkeys -> the station / Credit Ledger database keys (so no key is inside the app)
      - appstore/*      -> what the A.N AI desktop app has read: bank-alert mails (SBI, CUB), BPCL invoice,
                           news and price mails, Paytm payment mails, Nayara lube books, settings
  * A.N PETROLEUM station app  — Supabase sync_records (read only, keys from webkeys)
  * A.N OIL SERVICES Petro Byte — Firebase an-oil-services (read only, never the users list)
  * Credit Ledger              — Supabase app_sync "ledger" row only (never the users row)
  * Gmail (optional)           — IMAP with a Google App Password, for mail checks while the PC is off
Everything is saved on the phone, so the app opens with the last figures when there is no internet.
"""
from __future__ import annotations

import email
import email.policy
import email.utils
import imaplib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

APP_VERSION = "3.4.1"
UPDATE_URL = "https://raw.githubusercontent.com/anoilgroup/an-ai-releases/main/mobile/latest.json"
RAW_BASE = "https://raw.githubusercontent.com/anoilgroup/an-ai-releases/main/"

CENTRAL = {"apiKey": "AIzaSyCZvbheWipS5FH03ed5uyvm4Y7nG5PZSmk", "projectId": "an-central-one"}
PETRO_FB = {"apiKey": "AIzaSyBgdHQBfKvekQvJx_rDXaUaDKUGuV_NnA8", "projectId": "an-oil-services"}
STATION_ID, CREDIT_ID = "dibrptidphmsrjslldpk", "kjpogexyiobefuewatev"

DEFAULTS = {"central_email": "", "central_rt": "", "keys": {}, "gmail_user": "", "gmail_pass": "", "theme": "light"}


class Offline(Exception):
    pass


# ---------------------------------------------------------------- storage
def storage_dir() -> str:
    d = os.getenv("FLET_APP_STORAGE_DATA") or os.path.join(os.path.expanduser("~"), ".anai-mobile")
    os.makedirs(d, exist_ok=True)
    return d


def load_json(name, default):
    try:
        with open(os.path.join(storage_dir(), name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(name, value):
    p = os.path.join(storage_dir(), name)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)


# ---------------------------------------------------------------- small helpers
def num(v) -> float:
    try:
        if v is None or v == "":
            return 0.0
        return float(str(v).replace(",", "").replace("₹", "").strip())
    except Exception:
        return 0.0


def day_of(v) -> str:
    s = str(v or "")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return s[:10]
    m = re.match(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", s)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else ""


def http_json(url, headers=None, body=None, method=None, timeout=90, tries=3):
    """JSON over HTTPS. Asks for gzip (10x smaller on a phone connection) and retries a dropped or slow download."""
    import gzip
    import http.client
    import socket
    data = json.dumps(body).encode() if body is not None else None
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"))
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        req.add_header("Accept-Encoding", "gzip")
        if data:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                txt = raw.decode("utf-8", "replace")
                return r.status, (json.loads(txt) if txt.strip() else None)
        except urllib.error.HTTPError as e:
            raw = e.read()
            if (e.headers.get("Content-Encoding") or "").lower() == "gzip":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            txt = raw.decode("utf-8", "replace")
            try:
                return e.code, json.loads(txt)
            except Exception:
                return e.code, txt
        except (http.client.IncompleteRead, ConnectionError, socket.timeout, TimeoutError, urllib.error.URLError, OSError, EOFError, ValueError) as e:
            last = e
            if attempt < tries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
    raise Offline("Connection too slow or dropped — try Sync again") from last


def inr(n, dec=0) -> str:
    n = float(n or 0)
    neg = n < 0
    n = abs(n)
    whole = int(round(n)) if dec == 0 else int(n)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    if dec:
        s += f"{n - int(n):.{dec}f}"[1:]
    return ("−" if neg else "") + "₹ " + s


def _ind(n) -> str:
    s = str(abs(int(n)))
    if len(s) > 3:
        s = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", s[:-3]) + "," + s[-3:]
    return ("−" if n < 0 else "") + s


def fmt_n(x) -> str:
    return _ind(round(num(x)))


# ---------------------------------------------------------------- central (AN CENTRAL ONE)
def central_signin(email_, password):
    st, j = http_json("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=" + CENTRAL["apiKey"],
                      body={"email": email_.strip(), "password": password, "returnSecureToken": True})
    if st >= 300:
        msg = ((j or {}).get("error") or {}).get("message", "Sign-in failed") if isinstance(j, dict) else "Sign-in failed"
        raise RuntimeError(msg.replace("_", " ").capitalize())
    return j["idToken"], j["refreshToken"]


_tok = {"id": "", "exp": 0.0}


def central_token(s):
    if _tok["id"] and time.time() < _tok["exp"] - 120:
        return _tok["id"]
    if not s.get("central_rt"):
        raise RuntimeError("Sign in to the central account in Settings")
    req = urllib.request.Request("https://securetoken.googleapis.com/v1/token?key=" + CENTRAL["apiKey"],
                                 data=urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": s["central_rt"]}).encode())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            j = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError("Central sign-in expired — sign in again in Settings") from e
    except (urllib.error.URLError, OSError) as e:
        raise Offline("No internet connection") from e
    _tok["id"], _tok["exp"] = j["id_token"], time.time() + int(j.get("expires_in", 3600))
    s["central_rt"] = j.get("refresh_token", s["central_rt"])
    return _tok["id"]


def fs_val(v):
    if not isinstance(v, dict):
        return None
    for k in ("stringValue", "booleanValue", "timestampValue"):
        if k in v:
            return v[k]
    if "integerValue" in v:
        return int(v["integerValue"])
    if "doubleValue" in v:
        return v["doubleValue"]
    if "nullValue" in v:
        return None
    if "mapValue" in v:
        return {k: fs_val(x) for k, x in (v["mapValue"].get("fields") or {}).items()}
    if "arrayValue" in v:
        return [fs_val(x) for x in (v["arrayValue"].get("values") or [])]
    return None


def fs_doc(d):
    return {k: fs_val(v) for k, v in (d.get("fields") or {}).items()}


def central_base():
    return f"https://firestore.googleapis.com/v1/projects/{CENTRAL['projectId']}/databases/(default)/documents"


def central_keys(s):
    st, j = http_json(central_base() + "/private/webkeys", {"Authorization": "Bearer " + central_token(s)})
    if st == 404:
        raise RuntimeError("The desktop app has not sent the database keys yet — open A.N AI on the PC with Central copy on")
    if st >= 300:
        raise RuntimeError(f"Central keys not readable ({st})")
    return json.loads(fs_doc(j).get("json") or "{}")


def central_store(s, known: dict):
    """appstore/<col>__pN chunks written by the desktop app. Only changed chunks are downloaded.
    known = {doc_id: syncedAt}. Returns (cols_changed: {col: object}, known)."""
    H = {"Authorization": "Bearer " + central_token(s)}
    metas, tok = [], ""
    while True:
        q = "/appstore?pageSize=200&mask.fieldPaths=col&mask.fieldPaths=part&mask.fieldPaths=syncedAt" + ("&pageToken=" + urllib.parse.quote(tok) if tok else "")
        st, j = http_json(central_base() + q, H)
        if st >= 300:
            raise RuntimeError(f"Central store not readable ({st})")
        metas += (j or {}).get("documents", [])
        tok = (j or {}).get("nextPageToken")
        if not tok:
            break
    byc, changed = {}, set()
    for d in metas:
        f = fs_doc(d)
        did = d["name"].split("/")[-1]
        c = f.get("col")
        if not c:
            continue
        byc.setdefault(c, []).append((int(f.get("part") or 1), did, f.get("syncedAt") or ""))
        if known.get(did) != (f.get("syncedAt") or ""):
            changed.add(c)
    def fetch(did):
        st, j = http_json(central_base() + "/appstore/" + urllib.parse.quote(did), H)
        return fs_doc(j).get("json") if st < 300 else None
    out = {}
    jobs = [(c, sorted(byc[c])) for c in changed]
    with ThreadPoolExecutor(max_workers=8) as ex:
        got = {did: t for did, t in zip([d for _, ps in jobs for _, d, _ in ps], ex.map(fetch, [d for _, ps in jobs for _, d, _ in ps]))}
    for c, parts in jobs:
        if any(got.get(d) is None for _, d, _ in parts):
            continue
        try:
            out[c] = json.loads("".join(got[d] for _, d, _ in parts))
            for _, d, at in parts:
                known[d] = at
        except Exception:
            pass
    return out, known


# ---------------------------------------------------------------- Supabase (read only)
def sb_rows(project_id, key, path):
    out, start = [], 0
    while True:
        st, rows = http_json(f"https://{project_id}.supabase.co/rest/v1/{path}",
                             {"apikey": key, "Authorization": "Bearer " + key, "Range": f"{start}-{start + 999}", "Range-Unit": "items"})
        if st >= 300:
            raise RuntimeError(f"Station database {st}: {str(rows)[:120]}")
        out += rows or []
        if not rows or len(rows) < 1000:
            return out
        start += 1000


ROWSEL = ("select=c:collection,id:record_id,d:payload->>date,pump:payload->>pump,f:payload->>fuel,m:payload->>mode,t:payload->>type,"
          "a:payload->>amount,q:payload->>qty,cat:payload->>category,nar:payload->>narration,emp:payload->>employee,"
          "cust:payload->>customer,item:payload->>item,inv:payload->>invoice,tx:payload->>taxableValue,rate:payload->>rate")


def station_month(key, month):
    """All station entries of one month (sales, payments, expenses, staff, credit, purchases)."""
    y, m = int(month[:4]), int(month[5:7])
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).isoformat()
    return sb_rows(STATION_ID, key, f"sync_records?{ROWSEL}&collection=in.(sales,shiftPayments,expenses,payments,creditFeedings,purchases)"
                                     f"&payload->>date=gte.{month}-01&payload->>date=lte.{last}")


def station_meta(key, frm, to):
    k = key
    Q = {
        "gone": "sync_records?select=rid:payload->>recordId&collection=eq.deletedBatches",
        "tanks": "sync_records?select=name:payload->>name,fuel:payload->>fuel,stock:payload->>currentStock,cap:payload->>capacity&collection=eq.tanks",
        "items": "sync_records?select=name:payload->>name,group:payload->>group,stock:payload->>stock,purchase:payload->>purchase&collection=eq.items",
        "banks": "sync_records?select=id:record_id,name:payload->>name,number:payload->>number,hidden:payload->>hidden&collection=eq.bankAccounts",
        "bdep": ("sync_records?select=id:record_id,d:payload->>date,ts:payload->>at,day:payload->>dayCash,carry:payload->>carryIn,"
                 "bank:payload->>bankDeposit,vak:payload->>vakDeposit,vakW:payload->>vakWithdrawal,hol:payload->>holiday,deps:payload->deposits"
                 f"&collection=eq.bankDeposits&payload->>date=gte.{frm}&payload->>date=lte.{to}"),
        "loanp": ("sync_records?select=id:record_id,emp:payload->>employee,d:payload->>date,t:payload->>type,a:payload->>amount,"
                  "skip:payload->skip,tg:payload->>target,ts:payload->>at&collection=eq.payments&payload->>type=imatch.^(loan|recover|adjust|set)"),
        "lsal": "sync_records?select=emp:payload->>employee,d:payload->>toDate,d2:payload->>date,lc:payload->>loanClose,ln:payload->>loanNew&collection=eq.salary",
        "lastp": f"sync_records?select=item:payload->>item,d:payload->>date,rate:payload->>rate&collection=eq.purchases&payload->>date=lte.{to}&order=payload->>date.desc&limit=40",
        "live": "sync_records?select=p:payload&collection=eq.bpclLive&order=updated_at.desc&limit=1",
    }
    with ThreadPoolExecutor(max_workers=len(Q)) as ex:          # all at once, not one after another
        res = dict(zip(Q, ex.map(lambda q: sb_rows(STATION_ID, k, q), Q.values())))
    meta = {n: v for n, v in res.items() if n != "live"}
    meta["gone"] = [r.get("rid") for r in res["gone"]]
    meta["live"] = res["live"][0]["p"] if res["live"] else None
    for b in meta["banks"]:
        b["last4"] = re.sub(r"\D", "", str(b.pop("number", "") or ""))[-4:]   # keep only the last 4 digits on the phone
    return meta


def credit_outstanding(key):
    r = sb_rows(CREDIT_ID, key, "app_sync?select=payload&id=eq.ledger")        # only the ledger row, never users
    by = {}
    for e in ((r[0]["payload"] if r else None) or []):
        c = e.get("customer") or "—"
        o = by.setdefault(c, {"c": c, "bal": 0.0, "last": ""})
        o["bal"] += num(e.get("amount")) - num(e.get("received"))
        if (e.get("date") or "") > o["last"]:
            o["last"] = e.get("date") or ""
    return sorted([o for o in by.values() if abs(o["bal"]) > 0.5], key=lambda o: -o["bal"])


# ---------------------------------------------------------------- Petro Byte (Firebase, anonymous read)
def fb_anon_token(cache):
    t = cache.get("pb_tok") or {}
    if t.get("id") and time.time() < t.get("exp", 0) - 120:
        return t["id"]
    if t.get("rt"):
        req = urllib.request.Request("https://securetoken.googleapis.com/v1/token?key=" + PETRO_FB["apiKey"],
                                     data=urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": t["rt"]}).encode())
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read().decode())
            cache["pb_tok"] = {"id": j["id_token"], "rt": j["refresh_token"], "exp": time.time() + int(j["expires_in"])}
            return j["id_token"]
        except urllib.error.HTTPError:
            pass
        except (urllib.error.URLError, OSError) as e:
            raise Offline("No internet connection") from e
    st, j = http_json("https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=" + PETRO_FB["apiKey"], body={"returnSecureToken": True})
    if st >= 300:
        raise RuntimeError("Petro Byte sign-in failed")
    cache["pb_tok"] = {"id": j["idToken"], "rt": j["refreshToken"], "exp": time.time() + int(j["expiresIn"])}
    return j["idToken"]


PB_KEYS = ["shiftClose", "atmLoadings", "atmWithdrawals", "bankDeposits", "tanks", "rates", "empLedger", "assets", "tankerRents",
           "empMaster", "tankerDrivers", "decants", "salSlipManual", "savedFeeds"]  # never "users"


def petro_data(cache):
    tok = fb_anon_token(cache)
    base = f"https://firestore.googleapis.com/v1/projects/{PETRO_FB['projectId']}/databases/(default)/documents/"
    H = {"Authorization": "Bearer " + tok}

    def get(path):
        st, j = http_json(base + path, H)
        return j if st < 300 else None

    man = get("anoil_ledger_manifest/main")
    if not man:
        raise RuntimeError("Petro Byte has not synced to the cloud yet")
    m = fs_doc(man)
    old = cache.get("petro") or {}
    if old.get("exported") and old.get("exported") == m.get("exported"):
        return old
    def one(k):
        part = get("anoil_ledger_parts/" + urllib.parse.quote(k))
        if not part:
            return k, None
        p = fs_doc(part)
        if not p.get("chunked"):
            return k, p.get("v")
        n = int(p.get("chunkCount") or 0)
        with ThreadPoolExecutor(max_workers=8) as ex:
            parts = list(ex.map(lambda i: get(f"anoil_ledger_parts/{urllib.parse.quote(k)}/chunks/{i}"), range(n)))
        arr = []
        for c in parts:
            if c:
                arr += fs_doc(c).get("v") or []
        return k, arr
    keys = [k for k in (m.get("keys") or []) if k in PB_KEYS]
    with ThreadPoolExecutor(max_workers=8) as ex:          # every part at the same time
        data = {k: v for k, v in ex.map(one, keys) if v is not None}
    if isinstance(data.get("empMaster"), list):     # names, wage, balance only — no phone or address
        data["empMaster"] = [{"name": e.get("name"), "wage": e.get("wage"), "balance": e.get("balance")} for e in data["empMaster"] if isinstance(e, dict)]
    out = {"exported": m.get("exported"), "data": data, "at": datetime.now().isoformat()}
    cache["petro"] = out
    return out


# ---------------------------------------------------------------- Gmail over IMAP (optional, App Password)
MON = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}
CUB = re.compile(r"(CCOD Account|Current Account|Savings|SB Account|OD Account|Account)\s*No\.?\s*(X*\d+)\s+(credited|debited)\s+with\s+INR\s*([\d,]+(?:\.\d+)?)\s+towards\s+([\s\S]+?)\s+on\s+(\d{2})-([A-Z]{3})-(\d{4})\.?\s*(?:Avl\s*Bal\s*(-?[\d,]+(?:\.\d+)?)(?=\s+[A-Za-z]))?", re.I)
KL = {"settle_paytm": "Settlement · Paytm", "settle_mobikwik": "Settlement · MobiKwik", "settle_pinelabs": "Settlement · Pine Labs",
      "settle_cubqr": "Settlement · CUB QR", "deposit_cash": "Cash deposit", "deposit_vakrangee": "Vakrangee credit",
      "purchase_bpcl": "Paid to BPCL", "expense_gst": "GST", "withdrawal": "Cash withdrawal (ATM / self cheque)",
      "transfer": "Own account transfer", "credit_other": "Other credit", "expense_other": "Other debit",
      "expense_salary": "Salary", "expense_power": "Electricity"}


def classify(desc, cr):
    d = (desc or "").upper()
    if cr:
        for pat, k in [("PAYTM", "settle_paytm"), ("MOBIKWIK", "settle_mobikwik"), (r"PINE\s*LABS", "settle_pinelabs"), ("VAKRANGEE", "deposit_vakrangee"),
                       (r"CASH\s*DEP", "deposit_cash"), (r"UPI|QR|BHARATPE", "settle_cubqr"), (r"ONL TRF:\s*(CA|OD|SB|LOAN)\b", "transfer")]:
            if re.search(pat, d):
                return k
        return "credit_other"
    for pat, k in [(r"BHARAT\s*P|BPCL", "purchase_bpcl"), ("GST", "expense_gst"), (r"CHEQUE:\s*SELF|ATM|CASH\s*W", "withdrawal"), (r"ONL TRF:\s*(CA|OD|SB|LOAN)\b", "transfer")]:
        if re.search(pat, d):
            return k
    return "expense_other"


def parse_cub(text, mid, when):
    x = CUB.search(re.sub(r"\s+", " ", text or ""))
    if not x:
        return None
    cr = x.group(3).lower() == "credited"
    desc = x.group(5).rstrip(":").strip()
    return {"id": mid, "date": f"{x.group(8)}-{MON[x.group(7).upper()]:02d}-{x.group(6)}", "time": when[11:19], "dir": "cr" if cr else "dr",
            "amount": num(x.group(4)), "desc": desc, "kind": classify(desc, cr),
            "account": x.group(1).split(" ")[0].upper() + " ··" + x.group(2)[-4:].replace("X", ""),
            "balance": num(x.group(9)) if x.group(9) else None, "sender": "cubalert@cityunionbank.org"}


def parse_sbi(text, mid, when):
    t = re.sub(r"\s+", " ", text or "")
    if re.search(r"\bhold\b|cheque book|opened|scrutiny|OTP", t, re.I):
        return None
    ac = re.search(r"A/?C(?:\s*no\.?)?\s*:?\s*(X*\d{3,})", t, re.I)
    dm = re.search(r"\b(debit(?:ed)?|credit(?:ed)?)\b", t, re.I)
    dt = re.search(r"\bon\s+(\d{1,2})[/\-](\d{1,2})[/\-](\d{2,4})", t, re.I)
    if not (ac and dm and dt):
        return None
    am = re.search(r"(?:INR|Rs\.?)\s*([\d,]+(?:\.\d+)?)", t[dm.start():], re.I)
    if not am:
        return None
    bl = re.search(r"Avl\.?\s*Bal\.?\s*(?:INR|Rs\.?)?\s*(-?[\d,]+(?:\.\d+)?)", t, re.I)
    y = dt.group(3) if len(dt.group(3)) == 4 else "20" + dt.group(3)
    cr = not dm.group(1).lower().startswith("debit")
    desc = t[dt.end(): bl.start() if bl else None].strip(" .-:") or "transaction"
    digits = re.sub(r"\D", "", ac.group(1))
    return {"id": mid, "date": f"{y}-{int(dt.group(2)):02d}-{int(dt.group(1)):02d}", "time": when[11:19], "dir": "cr" if cr else "dr",
            "amount": num(am.group(1)), "desc": "SBI " + desc, "kind": classify(desc, cr), "account": "SBI ··" + digits[-4:],
            "balance": num(bl.group(1)) if bl else None, "sender": "cbsalerts.sbi@alerts.sbi.bank.in"}


def _text_of(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                return part.get_content()
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                return re.sub(r"<[^>]+>", " ", part.get_content())
        return ""
    body = msg.get_content() if msg.get_content_maintype() == "text" else ""
    return re.sub(r"<[^>]+>", " ", body) if msg.get_content_subtype() == "html" else body


def gmail_check(s, mail, days=1):
    """Read new bank alerts and BPCL mails from Gmail. Returns the new items (for notifications)."""
    if not s.get("gmail_user") or not s.get("gmail_pass"):
        return []
    try:
        M = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=40)
    except Exception as e:
        raise Offline("No internet connection") from e
    new = []
    try:
        try:
            M.login(s["gmail_user"], s["gmail_pass"].replace(" ", ""))
        except imaplib.IMAP4.error as e:
            raise RuntimeError("Gmail sign-in failed — check the address and App Password") from e
        M.select('"[Gmail]/All Mail"', readonly=True)
        after = (date.today() - timedelta(days=days)).strftime("%Y/%m/%d")
        for query, kind in [(f"from:cubalert@cityunionbank.org after:{after}", "cub"), (f"from:cbsalerts.sbi@alerts.sbi.bank.in after:{after}", "sbi"),
                            (f"from:invoice@bharatpetroleum.in after:{after}", "inv"),
                            (f"from:bharatpetroleum.in -from:noreply@bharatpetroleum.in -from:invoice@bharatpetroleum.in after:{after}", "news")]:
            typ, data = M.uid("SEARCH", "X-GM-RAW", '"' + query + '"')
            uids = (data[0] or b"").split()[-120:]
            for i in range(0, len(uids), 40):
                typ, resp = M.uid("FETCH", b",".join(uids[i:i + 40]), "(X-GM-MSGID X-GM-THRID BODY.PEEK[])")
                for item in resp:
                    if not isinstance(item, tuple):
                        continue
                    head = item[0].decode(errors="ignore")
                    gm = re.search(r"X-GM-MSGID (\d+)", head)
                    th = re.search(r"X-GM-THRID (\d+)", head)
                    mid = format(int(gm.group(1)), "x") if gm else ""
                    msg = email.message_from_bytes(item[1], policy=email.policy.default)
                    try:
                        when = email.utils.parsedate_to_datetime(msg["date"]).astimezone().isoformat()
                    except Exception:
                        when = datetime.now().isoformat()
                    sj = str(msg["subject"] or "")
                    if kind in ("cub", "sbi"):
                        if mid in mail["txns"]:
                            continue
                        t = (parse_cub if kind == "cub" else parse_sbi)(_text_of(msg), mid, when)
                        if t:
                            mail["txns"][mid] = t
                            new.append(("txns", t))
                    elif kind == "inv":
                        if mid in mail["inv"]:
                            continue
                        mm = re.search(r"(F[IC]IN\w+|\b\d{8,}\b)", sj)
                        no = mm.group(1) if mm else sj
                        k = "cancelled" if re.search("cancel", sj, re.I) else "credit_note" if str(no).startswith("FCIN") else "invoice" if str(no).startswith("FIIN") else "copy"
                        mail["inv"][mid] = {"id": mid, "date": when[:10], "no": str(no)[:40], "kind": k, "subject": sj[:140]}
                        new.append(("inv", mail["inv"][mid]))
                    else:
                        key = format(int(th.group(1)), "x") if th else mid
                        if key in mail["news"]:
                            continue
                        txt = sj + " " + re.sub(r"\s+", " ", _text_of(msg))[:300]
                        tag = "action" if re.search(r"error|fail|reject|pending|not yet|discrepan|short", txt, re.I) else "service" if re.search(r"notification|closed|complaint|ticket", sj, re.I) else "info"
                        mail["news"][key] = {"id": key, "date": when[:10], "subject": sj[:160], "from": str(msg["from"] or "")[:80], "snippet": txt[len(sj):][:220].strip(), "tag": tag,
                                             "url": "https://mail.google.com/mail/u/0/#all/" + key, "count": 1}
                        new.append(("news", mail["news"][key]))
    finally:
        try:
            M.logout()
        except Exception:
            pass
    return new


# ---------------------------------------------------------------- update check
def newer(a, b):
    pa = [int(x) for x in re.findall(r"\d+", a or "0")][:3]
    pb = [int(x) for x in re.findall(r"\d+", b or "0")][:3]
    return pa > pb


def check_update():
    st, j = http_json(UPDATE_URL + "?t=" + str(int(time.time())), timeout=20)
    if st < 300 and isinstance(j, dict) and newer(j.get("version"), APP_VERSION):
        url = j.get("apk") or ""
        return {"version": j.get("version"), "notes": j.get("notes") or "", "url": url if url.startswith("http") else RAW_BASE + url}
    return None


# ---------------------------------------------------------------- the store kept on the phone
class Store:
    def __init__(self):
        self.s = dict(DEFAULTS, **load_json("settings.json", {}))
        self.cache = load_json("cache.json", {})
        self.st = load_json("station.json", {"months": {}, "meta": {}, "at": ""})
        self.app = load_json("app.json", {"cols": {}, "known": {}, "at": ""})
        self.mail = load_json("mail.json", {"txns": {}, "inv": {}, "news": {}})
        self.credit = load_json("credit.json", {"rows": [], "at": ""})
        self.errors = {}
        self.lock = threading.RLock()

    # ---------------- saving
    def save_settings(self):
        save_json("settings.json", self.s)

    def save(self):
        with self.lock:
            save_json("cache.json", self.cache)
            save_json("station.json", self.st)
            save_json("app.json", self.app)
            save_json("mail.json", self.mail)
            save_json("credit.json", self.credit)
            self.save_settings()

    @property
    def signed_in(self):
        return bool(self.s.get("central_rt"))

    def sign_in(self, email_, password):
        _, rt = central_signin(email_, password)
        self.s["central_email"], self.s["central_rt"] = email_.strip().lower(), rt
        _tok["id"] = ""
        self.s["keys"] = central_keys(self.s)
        self.save_settings()

    def sign_out(self):
        self.s["central_rt"], self.s["keys"] = "", {}
        _tok["id"] = ""
        self.save_settings()

    def key(self, pid):
        k = (self.s.get("keys") or {}).get(pid) or {}
        return k.get("key") or ""

    # ---------------- syncing
    def _run(self, name, fn):
        try:
            fn()
            self.errors.pop(name, None)
        except Offline:
            self.errors[name] = "offline"
        except Exception as e:  # noqa: BLE001 — keep going, show the message
            self.errors[name] = str(e)[:160]

    def sync_station(self, months_back=12, on_step=lambda: None):
        key = self.key(STATION_ID)
        if not key:
            raise RuntimeError("No station database key — sign in to the central account")
        today = date.today()
        ms, y, m = [], today.year, today.month
        for _ in range(months_back + 1):
            ms.append(f"{y}-{m:02d}")
            m -= 1
            if not m:
                y, m = y - 1, 12
        with ThreadPoolExecutor(max_workers=3) as ex:            # this month, last month and the lists — together
            fm = ex.submit(station_meta, key, ms[-1] + "-01", today.isoformat())
            recent = dict(zip(ms[:2], ex.map(lambda mo: station_month(key, mo), ms[:2])))
            meta = fm.result()
        with self.lock:
            self.st["months"].update(recent)
            self.st["meta"] = meta
            self.st["at"] = datetime.now().isoformat()
        on_step()                                                 # show this month straight away
        older = [mo for mo in ms[2:] if mo not in self.st["months"]]
        if older:                                                 # older months only once, 4 at a time
            with ThreadPoolExecutor(max_workers=4) as ex:
                got = dict(zip(older, ex.map(lambda mo: station_month(key, mo), older)))
            with self.lock:
                self.st["months"].update(got)
        with self.lock:
            for mo in list(self.st["months"]):
                if mo not in ms:
                    del self.st["months"][mo]

    def sync_petro(self):
        petro_data(self.cache)

    def sync_credit(self):
        key = self.key(CREDIT_ID)
        if key:
            self.credit = {"rows": credit_outstanding(key), "at": datetime.now().isoformat()}

    def sync_central(self):
        """Pull what the desktop app has read (mail, lube books, settings). Returns new mail items."""
        before = {c: set((self.app["cols"].get(c) or {}).keys()) for c in ("txns", "inv", "news")}
        cols, known = central_store(self.s, self.app.get("known") or {})
        self.app["cols"].update(cols)
        self.app["known"] = known
        self.app["at"] = datetime.now().isoformat()
        if self.app["at"] and not self.s.get("keys"):
            self.s["keys"] = central_keys(self.s)
        new = []
        for c in ("txns", "inv", "news"):
            for k, v in (self.app["cols"].get(c) or {}).items():
                if k not in before[c] and before[c]:
                    new.append((c, v))
        return new

    def snapshot(self):
        """Small fingerprint of what is loaded, to tell what is new after a sync."""
        today = date.today().isoformat()
        rows = self.station_rows()
        pb = self.pb()
        def pbn(k):
            v = pb.get(k)
            return len(v) if isinstance(v, list) else 0
        return {"st_ids": {r.get("id") for r in rows},
                "st_today": sum(num(r.get("a")) for r in rows if r.get("d") == today and r.get("c") == "sales"),
                "pb": {k: pbn(k) for k in ("shiftClose", "bankDeposits", "assets", "tankerRents", "empLedger", "decants")},
                "pb_rows": pb.get("shiftClose") if isinstance(pb.get("shiftClose"), list) else [],
                "credit": round(sum(o.get("bal", 0) for o in self.credit.get("rows") or [])),
                "lubes": len(self.app["cols"].get("lubes") or {})}

    def changes(self, a, b):
        """Short notes about data that arrived between two snapshots."""
        out = []
        if a["st_ids"] and b["st_ids"] - a["st_ids"]:
            new = [r for r in self.station_rows() if r.get("id") in (b["st_ids"] - a["st_ids"])]
            kinds = {"sales": "sales", "shiftPayments": "UPI/card", "expenses": "expenses", "payments": "staff", "creditFeedings": "credit", "purchases": "purchase"}
            cnt = {}
            for r in new:
                cnt[kinds.get(r.get("c"), r.get("c"))] = cnt.get(kinds.get(r.get("c"), r.get("c")), 0) + 1
            out.append({"t": f"A.N PETROLEUM · {len(new)} new entr{'y' if len(new) == 1 else 'ies'}",
                        "s": ", ".join(f"{v} {k}" for k, v in cnt.items()) + (f" · today's sales {inr(b['st_today'])}" if b["st_today"] else ""), "k": "", "go": "/h/anp"})
        if any(a["pb"].values()):
            names = {"shiftClose": "shift closing", "bankDeposits": "cash deposit", "assets": "expense", "tankerRents": "tanker rent", "empLedger": "staff entry", "decants": "tanker load"}
            parts = [f"{b['pb'][k] - a['pb'][k]} {names[k]}{'' if b['pb'][k] - a['pb'][k] == 1 else 's'}" for k in names if b["pb"][k] > a["pb"][k]]
            if parts:
                last = b["pb_rows"][-1] if b["pb"]["shiftClose"] > a["pb"]["shiftClose"] and b["pb_rows"] else None
                extra = f" · last shift {last.get('name') or ''} {inr(num(last.get('amtMS')) + num(last.get('amtHSD')))}".rstrip() if isinstance(last, dict) else ""
                out.append({"t": "A.N OIL SERVICES · Petro Byte updated", "s": ", ".join(parts) + extra, "k": "", "go": "/h/osh"})
        if a["credit"] and b["credit"] != a["credit"]:
            out.append({"t": "Credit outstanding changed", "s": f"Now {inr(b['credit'])} ({'+' if b['credit'] > a['credit'] else '−'}{inr(abs(b['credit'] - a['credit']))})",
                        "k": "dr" if b["credit"] > a["credit"] else "cr", "go": "/p/credit"})
        if a["lubes"] and b["lubes"] > a["lubes"]:
            out.append({"t": "Nayara lube books updated", "s": f"{b['lubes'] - a['lubes']} new book month(s)", "k": "", "go": "/h/ash"})
        return out

    def sync_all(self, progress=lambda t: None, on_done=lambda name: None):
        """All sources at the same time; the screen is refreshed as each one arrives."""
        labels = {"central": "mail & lube books", "station": "A.N PETROLEUM", "petro": "Petro Byte", "credit": "Credit Ledger", "gmail": "Gmail"}
        pending = set(labels)
        plock = threading.Lock()

        def tell():
            progress("Loading " + ", ".join(labels[n] for n in labels if n in pending) + "…" if pending else "")

        def job(name, fn):
            self._run(name, fn)
            with plock:
                pending.discard(name)
            try:
                self.save()
            except Exception:
                pass
            tell()
            on_done(name)
        tell()
        fns = {"central": self.sync_central, "station": lambda: self.sync_station(on_step=lambda: on_done("station")), "petro": self.sync_petro,
               "credit": self.sync_credit, "gmail": lambda: gmail_check(self.s, self.mail, 7)}
        ts = [threading.Thread(target=job, args=(n, f), daemon=True) for n, f in fns.items()]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

    def quick_mail(self):
        """The every-minute check: desktop data + Gmail (if an App Password is set). Returns new items."""
        new = []

        def a():
            new.extend(self.sync_central())

        def b():
            new.extend(gmail_check(self.s, self.mail, 1))
        if self.signed_in:
            self._run("central", a)
        self._run("gmail", b)
        if new:
            self.save()
        return new

    # ---------------- merged views used by the figures
    def txns(self):
        out = dict(self.app["cols"].get("txns") or {})
        for k, v in (self.mail.get("txns") or {}).items():
            out.setdefault(k, v)
        return [t for t in out.values() if isinstance(t, dict) and t.get("date")]

    def col(self, name):
        out = dict(self.app["cols"].get(name) or {})
        for k, v in (self.mail.get(name) or {}).items():
            out.setdefault(k, v)
        return [v for v in out.values() if isinstance(v, dict)]

    def config(self):
        c = self.app["cols"].get("config") or {}
        return c.get("main") if isinstance(c.get("main"), dict) else {}

    def pb(self):
        return ((self.cache.get("petro") or {}).get("data")) or {}

    def station_rows(self):
        gone = set((self.st.get("meta") or {}).get("gone") or [])
        rows = []
        for mo in self.st.get("months", {}).values():
            rows += [r for r in mo if r.get("id") not in gone and re.match(r"^\d{4}-\d{2}-\d{2}$", r.get("d") or "")]
        return rows
