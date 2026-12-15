"""A.N AI mobile — figures. Same rules as the A.N AI desktop app.

Every page is plain data the screen draws:
  hub    -> {"title", "sub", "boxes": [Box]}
  detail -> {"title", "sub", "kpis": [(label, value, sub, tone)], "rows": [Row], "total": (label, value), "months": [(label, value, tone)], "note", "empty"}
  Row    -> {"t": title, "s": subtitle, "a": amount, "tone": "pos"/"neg"/"", "kv": [(left, right)]}
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta

from anai_data import KL, day_of, fmt_n, inr, num

COMM_DEFAULT = {"ms": 4.40, "hsd": 3.00}
NOE = "No entries"


# ---------------------------------------------------------------- formatting
def rs(x):
    return inr(x)


def rs2(x):
    return inr(x, 2)


def L(x):
    return fmt_n(x) + " L"


def mname(m):
    return date(int(m[:4]), int(m[5:7]), 1).strftime("%B %Y")


def dname(d):
    try:
        return date.fromisoformat(d).strftime("%a, %d %b")
    except Exception:
        return d


def plural(n, w, many=None):
    return f"{n} {w if n == 1 else (many or w + 's')}"


def box(key, title, value, sub, open_):
    return {"k": key, "title": title, "value": value, "sub": sub, "open": open_}


def row(t, s="", a="", tone="", kv=None):
    return {"t": t, "s": s, "a": a, "tone": tone, "kv": kv or []}


def detail(title, sub="", kpis=None, rows=None, total=None, months=None, note="", empty="No entries"):
    return {"title": title, "sub": sub, "kpis": kpis or [], "rows": rows or [], "total": total, "months": months or [], "note": note, "empty": empty}


def wait(title, msg):
    return detail(title, "", empty=msg)


def is_fuel(f):
    return bool(re.match(r"^(MS|HSD|XP)\b", f or "", re.I) or re.search("petrol|diesel", f or "", re.I))


def fk(f):
    return "hsd" if re.search("HSD|diesel", f or "", re.I) else "ms"


class F:
    """All figures for one date (sel)."""

    def __init__(self, store, sel: date):
        self.S, self.sel = store, sel
        self.today = date.today().isoformat()
        self.mk = sel.isoformat()[:7]
        self.sel_s = sel.isoformat()
        self.rows = store.station_rows()
        self.meta = store.st.get("meta") or {}
        self.pb = store.pb()
        self.cfg = store.config()
        self.T = store.txns()
        self.has_sb = bool(self.rows or self.meta)
        self.has_pb = bool(self.pb)

    # ------------------------------------------------ calendars
    def mdays(self, m=None):
        m = m or self.mk
        d = date(int(m[:4]), int(m[5:7]), 1)
        out = []
        while d.isoformat()[:7] == m and d.isoformat() <= self.sel_s:
            out.append(d.isoformat())
            d += timedelta(days=1)
        return out

    def months12(self):
        out, y, m = [], self.sel.year, self.sel.month
        for _ in range(12):
            out.append(f"{y}-{m:02d}")
            m -= 1
            if not m:
                y, m = y - 1, 12
        return out

    def comm(self, k):
        mg = self.cfg.get("margins") or {}
        v = num(mg.get(k))
        return v if v > 0 else COMM_DEFAULT[k]

    def os_margin(self):
        mg = self.cfg.get("margins") or {}
        g = lambda k, f: num(mg[k]) if mg.get(k) not in (None, "") else f
        return {"ms": g("os_ms", self.comm("ms")), "hsd": g("os_hsd", self.comm("hsd"))}

    # ------------------------------------------------ A.N PETROLEUM station
    def sb(self, c):
        return [r for r in self.rows if r.get("c") == c]

    def rsp_price(self, k, d):
        best = None
        for r in self.S.col("rsp"):
            if r.get("date") and r["date"] <= d and isinstance(r.get(k), dict) and num(r[k].get("rsp")) > 0:
                if not best or r["date"] > best["date"]:
                    best = r
        return num(best[k]["rsp"]) if best else None

    def sale_val(self, r):
        if is_fuel(r.get("f")) and num(r.get("q")) > 0:
            p = self.rsp_price(fk(r.get("f")), r["d"])
            if p:
                return round(num(r["q"]) * p, 2)
        return num(r.get("a"))

    def station(self, days):
        days = set(days)
        S = [r for r in self.sb("sales") if r["d"] in days]
        P = [r for r in self.sb("shiftPayments") if r["d"] in days]
        E = [r for r in self.sb("expenses") if r["d"] in days]
        C = [r for r in self.sb("creditFeedings") if r["d"] in days]
        fuel = [r for r in S if is_fuel(r.get("f"))]
        lube = [r for r in S if not is_fuel(r.get("f"))]
        pumps = {}
        for r in fuel:
            o = pumps.setdefault(r.get("pump") or "Other", {"sale": 0, "upi": 0, "card": 0, "other": 0, "l": 0})
            o["sale"] += self.sale_val(r)
            o["l"] += num(r.get("q"))
        for r in P:
            o = pumps.setdefault(r.get("pump") or "Other", {"sale": 0, "upi": 0, "card": 0, "other": 0, "l": 0})
            t = r.get("t") or ""
            o["upi" if re.search("upi", t, re.I) else "card" if re.search("card", t, re.I) else "other"] += num(r.get("a"))
        fa = sum(self.sale_val(r) for r in fuel)
        dig = sum(num(r.get("a")) for r in P)
        shx = sum(num(r.get("a")) for r in E if re.search("shift|employee", r.get("cat") or "", re.I))
        cr = sum(num(r.get("a")) for r in C)
        lc = sum(num(r.get("a")) for r in lube if re.search("cash", r.get("m") or "", re.I))
        return {"has": bool(S or P), "fuel": fa, "lube": sum(num(r.get("a")) for r in lube),
                "msL": sum(num(r.get("q")) for r in fuel if fk(r.get("f")) == "ms"), "hsdL": sum(num(r.get("q")) for r in fuel if fk(r.get("f")) == "hsd"),
                "digital": dig, "cash": fa - dig - shx - cr + lc, "pumps": pumps}

    def anp_loans(self):
        L_ = self.meta.get("loanp") or []
        S = {}
        for x in self.meta.get("lsal") or []:
            d = x.get("d") or x.get("d2") or ""
            if x.get("emp") and (x["emp"] not in S or d > (S[x["emp"]].get("d") or "")):
                S[x["emp"]] = dict(x, d=d)
        skip = set()
        for x in L_:
            if re.search("reset", x.get("t") or "", re.I) and isinstance(x.get("skip"), list):
                skip.update(x["skip"])
        out = []
        for emp in {x.get("emp") for x in L_ if x.get("emp")} | set(S):
            s = S.get(emp)
            resets = sorted([x for x in L_ if x.get("emp") == emp and re.search("reset", x.get("t") or "", re.I) and x.get("tg") not in (None, "")],
                            key=lambda x: str(x.get("d", "")) + str(x.get("ts") or ""))
            rs_ = resets[-1] if resets else None
            sd, bal, in_slip = (s or {}).get("d") or "", num((s or {}).get("lc")), num((s or {}).get("ln"))
            frm = lambda x, sd=sd: (x.get("d") or "") > sd
            if rs_ and (not s or str(s.get("d")) <= str(rs_.get("d"))):
                bal, in_slip, rd = num(rs_["tg"]), 0, rs_.get("d") or ""
                frm = lambda x, rd=rd: (x.get("d") or "") >= rd
            for x in sorted([x for x in L_ if x.get("emp") == emp and frm(x) and x.get("id") not in skip and not re.search("reset", x.get("t") or "", re.I)], key=lambda x: x.get("d") or ""):
                a, t = num(x.get("a")), x.get("t") or ""
                if re.match("set", t, re.I):
                    bal = a
                elif re.match("adjust", t, re.I):
                    bal += a
                elif re.match("loan", t, re.I):
                    if in_slip > 0 and abs(abs(a) - in_slip) < 1:
                        in_slip = 0
                        continue
                    bal += abs(a)
                elif re.search("recover", t, re.I):
                    bal -= abs(a)
            if bal >= 1:
                out.append({"emp": emp, "bal": bal})
        return sorted(out, key=lambda x: -x["bal"])

    def lastp_cost(self, k):
        lp = sorted([p for p in self.meta.get("lastp") or [] if num(p.get("rate")) > 0 and is_fuel(p.get("item"))], key=lambda p: p.get("d") or "", reverse=True)
        p = next((p for p in lp if fk(p.get("item")) == k), None)
        return num(p["rate"]) if p else None

    def anp_fuel_stock(self):
        live = self.meta.get("live") or {}
        ms = hsd = None
        src = ""
        tabs = live.get("tables") if isinstance(live, dict) else None
        if isinstance(tabs, list) and tabs and isinstance(tabs[0], dict) and tabs[0].get("rows"):
            for r in tabs[0]["rows"]:
                if r.get("h") or not r.get("c"):
                    continue
                v = num(str(r["c"][4]).replace(",", ""))
                if re.search("EBMS|MS", str(r["c"][0]), re.I):
                    ms = (ms or 0) + v
                elif re.search("HSD", str(r["c"][0]), re.I):
                    hsd = (hsd or 0) + v
            src = "BPCL live tanks"
        elif self.meta.get("tanks"):
            for t in self.meta["tanks"]:
                if fk(t.get("fuel")) == "ms":
                    ms = (ms or 0) + num(t.get("stock"))
                else:
                    hsd = (hsd or 0) + num(t.get("stock"))
            src = "station app"
        if ms is None and hsd is None:
            return None
        cm, ch = self.lastp_cost("ms"), self.lastp_cost("hsd")
        return {"ms": ms or 0, "hsd": hsd or 0, "value": (ms or 0) * (cm or 0) + (hsd or 0) * (ch or 0), "src": src, "cm": cm, "ch": ch}

    def anp_lubes(self):
        it = [i for i in self.meta.get("items") or [] if not is_fuel(i.get("name")) and num(i.get("stock")) > 0]
        return sorted([{"name": i.get("name"), "qty": num(i.get("stock")), "rate": num(i.get("purchase")), "value": num(i.get("stock")) * num(i.get("purchase"))} for i in it], key=lambda x: -x["value"])

    def bdep(self):
        by = {}
        for r in self.meta.get("bdep") or []:
            if r.get("d") and (r["d"] not in by or str(r.get("ts") or "") > str(by[r["d"]].get("ts") or "")):
                by[r["d"]] = r
        return sorted(by.values(), key=lambda r: r["d"])

    # ------------------------------------------------ Petro Byte
    def pba(self, k):
        v = self.pb.get(k)
        return v if isinstance(v, list) else []

    def pb_sc(self):
        out = []
        for x in self.pba("shiftClose"):
            d = day_of(x.get("date"))
            if d:
                out.append({"d": d, "ms": num(x.get("qtyMS")), "hsd": num(x.get("qtyHSD")), "a": (num(x.get("amtMS")) + num(x.get("amtHSD"))) or num(x.get("meterSale")),
                            "pump": x.get("pump") or "", "shift": x.get("shift") or "", "name": x.get("name") or "", "short": num(x.get("short")),
                            "upi": num(x.get("upi")), "card": num(x.get("card"))})
        return out

    def pb_shorts(self):
        out = [{"d": r["d"], "name": r["name"], "short": r["short"]} for r in self.pb_sc() if r["short"] > 0]
        for r in self.pba("savedFeeds"):
            d = day_of(r.get("date"))
            if d and num(r.get("short")) > 0:
                out.append({"d": d, "name": str(r.get("name") or "Unknown").strip(), "short": num(r.get("short"))})
        return out

    def tanker_of(self, x):
        if not isinstance(x, dict):
            return ""
        t = " ".join(str(x.get(k) or "") for k in ("head", "note", "type", "emp", "info", "ref", "account", "acct", "ledger", "person", "tanker", "source")).lower()
        td = self.pb.get("tankerDrivers") if isinstance(self.pb.get("tankerDrivers"), dict) else {}

        def names(r):
            o = td.get(r) or {}
            return [str(v).lower().strip() for v in [o.get("current")] + list(o.get("history") or []) if v and len(str(v).strip()) > 2]

        def hit(rs_):
            return any(re.search(r"\b" + re.escape(n) + r"\b", t) for r in rs_ for n in names(r))
        if re.search(r"syristi|srishti|siristi|13\s*kl", t) or hit(["k13driver", "k13cleaner"]):
            return "13 KL"
        if re.search(r"22\s*kl", t) or hit(["k22driver", "k22cleaner"]):
            return "22 KL"
        if re.search(r"20\s*kl", t) or hit(["k20driver", "k20cleaner"]):
            return "20 KL"
        if re.match(r"^other tanker expenses?$", str(x.get("head") or "").strip(), re.I) and not re.search(r"a\.?\s*n\.?\s*oil", t):
            return "13 KL"
        return "Tanker" if re.search("tanker|driver|cleaner|syristi", t) else ""

    def pb_exp(self):
        return [{"d": day_of(a.get("date")), "head": a.get("head") or "Expense", "note": a.get("note") or "", "amount": num(a.get("amount")),
                 "tanker": self.tanker_of(a), "person": a.get("person") or ""} for a in self.pba("assets") if isinstance(a, dict) and a.get("type") == "Expense" and day_of(a.get("date"))]

    def pb_staff(self):
        return [{"d": day_of(r.get("date")), "emp": r.get("emp"), "raw": r.get("type") or "", "amount": num(r.get("given")) or num(r.get("recd")),
                 "given": num(r.get("given")), "recd": num(r.get("recd")), "note": r.get("note") or ""}
                for r in self.pba("empLedger") if isinstance(r, dict) and not r.get("info") and not re.search("short", r.get("type") or "", re.I) and day_of(r.get("date"))]

    def pb_loans(self):
        if not self.has_pb:
            return []
        led = self.pba("empLedger")
        man = self.pb.get("salSlipManual") if isinstance(self.pb.get("salSlipManual"), dict) else {}
        names = {e.get("name") for e in self.pba("empMaster") if isinstance(e, dict) and e.get("name")}
        names |= {x.get("emp") for x in led if isinstance(x, dict) and x.get("type") == "Loan" and x.get("emp")}
        names |= {k.split("|")[0] for k in man if k.split("|")[0]}
        out = []
        for n in names:
            given = [(day_of(x.get("date"))[:7], num(x.get("given"))) for x in led if isinstance(x, dict) and x.get("emp") == n and x.get("type") == "Loan"]
            slips = [(k[len(n) + 1:], num((man[k] or {}).get("loanAmount")), num((man[k] or {}).get("loanBalance")) if num((man[k] or {}).get("loanBalance")) > 0 else None)
                     for k in man if k.startswith(n + "|")]
            months = sorted({g[0] for g in given} | {s[0] for s in slips if s[1] > 0 or s[2] is not None} - {""})
            run = 0.0
            for m in months:
                cp = next((s[2] for s in slips if s[0] == m), None)
                if cp is not None:
                    run = cp
                else:
                    run += sum(a for mm, a in given if mm == m) - sum(s[1] for s in slips if s[0] == m)
            if run >= 1:
                out.append({"emp": n, "bal": run})
        return sorted(out, key=lambda x: -x["bal"])

    def pb_rate(self):
        r = sorted([r for r in self.pba("rates") if isinstance(r, dict) and r.get("date")], key=lambda r: day_of(r["date"]), reverse=True)
        return r[0] if r else None

    def os_fuel_stock(self):
        tk = self.pba("tanks")
        if not tk:
            return None
        a = sum(num(t.get("stock")) for t in tk if not re.search("HSD|diesel", t.get("product") or "", re.I))
        b = sum(num(t.get("stock")) for t in tk if re.search("HSD|diesel", t.get("product") or "", re.I))
        rt, om = self.pb_rate() or {}, self.os_margin()
        pm = num(rt.get("ms")) - om["ms"] if num(rt.get("ms")) else (self.lastp_cost("ms") or 0)
        ph = num(rt.get("hsd")) - om["hsd"] if num(rt.get("hsd")) else (self.lastp_cost("hsd") or 0)
        return {"ms": a, "hsd": b, "value": a * pm + b * ph, "src": "Petro Byte", "tanks": tk}

    # ------------------------------------------------ Nayara dashboard lube books (from the desktop app)
    def lube_docs(self, book):
        lu = self.S.app["cols"].get("lubes") or {}
        return [d for d in lu.values() if isinstance(d, dict) and d.get("book") == book]

    def lube_stock(self, book):
        st = (self.S.app["cols"].get("lubes") or {}).get("STOCK") or {}
        it = [i for i in st.get("items") or [] if i.get("book") == book and num(i.get("stock")) > 0]
        return sorted([{"name": i.get("name"), "qty": num(i.get("stock")), "rate": num(i.get("cost")), "value": num(i.get("stock")) * num(i.get("cost"))} for i in it], key=lambda x: -x["value"])

    # ------------------------------------------------ bank mails
    def tx_bank(self, t):
        if t.get("bank"):
            return t["bank"]
        x = (str(t.get("sender") or "") + " " + str(t.get("account") or "")).lower()
        return "PNB" if "pnb" in x else "Paytm" if "paytm" in x else "SBI" if "sbi" in x else "CUB" if re.search("cityunion|cub", x) else ""

    def tx_co(self, t):
        if t.get("box") == 2:
            return "A.N OIL SERVICES"
        if t.get("company"):
            return t["company"]
        d = re.sub(r"\D", "", str(t.get("account") or ""))
        if len(d) < 2:
            return ""
        b = next((b for b in self.meta.get("banks") or [] if str(b.get("last4") or "").endswith(d[-4:])), None)
        return ("A.N ASSOCIATES (LUBRICANTS)" if re.search("ASSOC", b.get("name") or "", re.I) else "A.N PETROLEUM") if b else ""


# ================================================================== HUBS
def month_fallback(rows_d, mk):
    if any(d.startswith(mk) for d in rows_d):
        return mk
    older = sorted({d[:7] for d in rows_d if d[:7] < mk})
    return older[-1] if older else mk


def lab(m, mk):
    return "This month" if m == mk else mname(m) + " (latest entries)"


# ---------------- Executive summary
def hub_exh(f: F):
    fo, fb = f.os_fuel_stock(), f.anp_fuel_stock()
    asso, nay = f.lube_stock("A.N ASSOCIATES"), f.lube_stock("NAYARA")
    ex = exec_months(f)
    cur = ex.get(f.mk, {})
    prof = sum(v["sale"] - v["cost"] - v["exp"] for v in cur.values())
    exps = sum(v["cost"] if c == "Tanker" else v["exp"] for c, v in cur.items())
    la, lp = f.anp_loans(), f.pb_loans()
    lt = sum(x["bal"] for x in la) + sum(x["bal"] for x in lp)
    LT = [t for t in loan_txns(f) if t["date"].startswith(f.mk) and t.get("dir") != "cr"]
    tk = tanker_rows(f)
    r20 = sum(r["amount"] for r in tk[0] if r["d"].startswith(f.mk) and r["tk"] in ("20 KL", "22 KL"))
    e20 = sum(e["amount"] for e in tk[1] if e["d"].startswith(f.mk) and e["tk"] in ("20 KL", "22 KL"))
    return {"title": "Executive summary", "boxes": [
        box("stock", "NAYARA MS / HSD value", rs(fo["value"]) if fo else NOE, f"Today · MS {L(fo['ms'])} · HSD {L(fo['hsd'])}" if fo else "Petro Byte tanks not loaded", lambda: ex_fuel(f, "OS")),
        box("stock", "BPCL MS / HSD stock value", rs(fb["value"]) if fb else NOE, f"Today · MS {L(fb['ms'])} · HSD {L(fb['hsd'])}" if fb else "station tanks not loaded", lambda: ex_fuel(f, "ANP")),
        box("oil", "A.N ASSOCIATE stock value", rs(sum(i["value"] for i in asso)) if asso else NOE, plural(len(asso), "item") + " · stock × cost" if asso else "Nayara dashboard stock not loaded", lambda: lube_list(f, "A.N ASSOCIATES", "A.N ASSOCIATE stock value")),
        box("oil", "NAYARA lubes value", rs(sum(i["value"] for i in nay)) if nay else NOE, plural(len(nay), "item") + " · stock × cost" if nay else "Nayara dashboard stock not loaded", lambda: lube_list(f, "NAYARA", "NAYARA lubes value")),
        box("pl", "Total profit of all business", rs(prof) if cur else NOE, "This month · all businesses, less expenses", lambda: ex_profit(f)),
        box("exp", "Total expenses of all business", rs(exps) if cur else NOE, "This month · station, Petro Byte, tanker", lambda: ex_expenses(f)),
        box("loan", "Employee loan BPCL & NAYARA", rs(lt), f"BPCL {rs(sum(x['bal'] for x in la))} · NAYARA {rs(sum(x['bal'] for x in lp))}", lambda: ex_loans(f)),
        box("tds", "Loan / interest", rs(sum(num(t['amount']) for t in LT)) if LT else NOE, "This month · interest / EMI paid" if LT else "no loan or interest bank mail", lambda: ex_loan_months(f)),
        box("rent", "Tanker profit 20/22 KL", rs(r20 - e20) if (r20 or e20) else NOE, f"This month · rent {rs(r20)} − expenses {rs(e20)}", lambda: tk_profit(f)),
    ]}


def exec_months(f: F):
    """{month: {business: {sale, cost, exp}}} for the last 12 months."""
    out = defaultdict(lambda: defaultdict(lambda: {"sale": 0.0, "cost": 0.0, "exp": 0.0}))
    for r in f.sb("sales"):
        m = r["d"][:7]
        if is_fuel(r.get("f")):
            o = out[m]["A.N PETROLEUM"]
            v = f.sale_val(r)
            o["sale"] += v
            o["cost"] += v - num(r.get("q")) * f.comm(fk(r.get("f")))
        else:
            o = out[m]["A.N PETROLEUM"]
            o["sale"] += num(r.get("a"))
            price = {str(i.get("name") or "").strip(): num(i.get("purchase")) for i in f.meta.get("items") or []}
            o["cost"] += num(r.get("q")) * price.get(str(r.get("item") or r.get("f") or "").strip(), 0)
    for r in f.sb("expenses"):
        out[r["d"][:7]]["A.N PETROLEUM"]["exp"] += num(r.get("a"))
    om = f.os_margin()
    for r in f.pb_sc():
        o = out[r["d"][:7]]["A.N OIL SERVICES"]
        o["sale"] += r["a"]
        o["cost"] += r["a"] - (r["ms"] * om["ms"] + r["hsd"] * om["hsd"])
    for e in f.pb_exp():
        if e["tanker"]:
            out[e["d"][:7]]["Tanker"]["cost"] += e["amount"]
        else:
            out[e["d"][:7]]["A.N OIL SERVICES"]["exp"] += e["amount"]
    for r in tanker_rows(f)[0]:
        out[r["d"][:7]]["Tanker"]["sale"] += r["amount"]
    for d in f.lube_docs("A.N ASSOCIATES"):
        for r in d.get("rows") or []:
            o = out[str(r.get("d") or d.get("month") or "")[:7]]["A.N ASSOCIATES (LUBRICANTS)"]
            o["sale"] += num(r.get("amt"))
            o["cost"] += num(r.get("cost"))
    for d in f.lube_docs("NAYARA"):
        for r in d.get("rows") or []:
            o = out[str(r.get("d") or d.get("month") or "")[:7]]["A.N OIL SERVICES"]
            o["sale"] += num(r.get("amt"))
            o["cost"] += num(r.get("cost"))
    return out


BIZ = [("A.N PETROLEUM", "BPCL"), ("A.N OIL SERVICES", "Nayara"), ("A.N ASSOCIATES (LUBRICANTS)", "Lubes"), ("Tanker", "Tanker")]


def ex_profit(f: F):
    ex = exec_months(f)
    rows, tot = [], 0.0
    for m in f.months12():
        o = ex.get(m)
        if not o:
            rows.append(row(mname(m), NOE, "—"))
            continue
        p = {c: v["sale"] - v["cost"] - v["exp"] for c, v in o.items()}
        t = sum(p.values())
        tot += t
        rows.append(row(mname(m), " · ".join(f"{s} {rs(p[c])}" for c, s in BIZ if c in p), rs(t), "neg" if t < 0 else "pos",
                        [(f"{s} · sales {rs(o[c]['sale'])}", rs(p[c])) for c, s in BIZ if c in o]))
    return detail("Total profit of all business", "Last 12 months · sales − cost − expenses · tap a month",
                  [("Profit · 12 months", rs(tot), "loss" if tot < 0 else "profit", "neg" if tot < 0 else "pos")], rows, ("Total · 12 months", rs(tot)),
                  note="BPCL = litres × commission + station lubes · Nayara = litres × margin + NAYARA lubes · Lubes = A.N ASSOCIATES · Tanker = rent − tanker expenses.")


def ex_expenses(f: F):
    ex = exec_months(f)
    rows, tot = [], 0.0
    for m in f.months12():
        o = ex.get(m) or {}
        v = {"BPCL": o.get("A.N PETROLEUM", {}).get("exp", 0), "Nayara": o.get("A.N OIL SERVICES", {}).get("exp", 0), "Tanker": o.get("Tanker", {}).get("cost", 0)}
        t = sum(v.values())
        tot += t
        rows.append(row(mname(m), " · ".join(f"{k} {rs(a)}" for k, a in v.items() if a) or NOE, rs(t) if t else "—", "neg" if t else "", [(k, rs(a)) for k, a in v.items()]))
    return detail("Total expenses of all business", "Last 12 months · tap a month", [("Expenses · 12 months", rs(tot), "all businesses", "neg")], rows, ("Total", rs(tot)))


def ex_fuel(f: F, which):
    if which == "ANP":
        r = f.anp_fuel_stock()
        if not r:
            return wait("BPCL MS / HSD stock value", "No entries — the station app tanks are not loaded yet. Press Sync.")
        rows = [row(t.get("name") or "Tank", t.get("fuel") or "", L(t.get("stock"))) for t in f.meta.get("tanks") or []]
        return detail("BPCL MS / HSD stock value", f"Today · from {r['src']} · at tanker purchase rate",
                      [("Stock value", rs(r["value"]), "A.N PETROLEUM", ""), ("MS", L(r["ms"]), "litres", ""), ("HSD", L(r["hsd"]), "litres", "")], rows,
                      note="Stock is a today figure — past month-end tank stock is not kept, so there is no month-wise history.")
    r = f.os_fuel_stock()
    if not r:
        return wait("NAYARA MS / HSD value", "No entries — Petro Byte tanks are not loaded yet. Press Sync.")
    rows = [row(t.get("name") or "Tank", t.get("product") or "", L(t.get("stock")), kv=[("Capacity", L(t.get("cap")))] if t.get("cap") else []) for t in r["tanks"]]
    return detail("NAYARA MS / HSD value", "Today · from Petro Byte · at selling price less margin",
                  [("Stock value", rs(r["value"]), "A.N OIL SERVICES", ""), ("MS", L(r["ms"]), "litres", ""), ("HSD", L(r["hsd"]), "litres", "")], rows,
                  note="Stock is a today figure — past month-end tank stock is not kept, so there is no month-wise history.")


def lube_list(f: F, book, title):
    it = f.lube_stock(book)
    if not it:
        return wait(title, "No entries — the Nayara dashboard stock is not loaded yet. Open A.N AI on the PC and press Sync.")
    t = sum(i["value"] for i in it)
    return detail(title, "Stock today × cost · from the Nayara dashboard", [("Stock value", rs(t), plural(len(it), "item"), "")],
                  [row(i["name"], f"{fmt_n(i['qty'])} × {rs2(i['rate'])}", rs(i["value"])) for i in it], ("Total", rs(t)))


def ex_loans(f: F):
    A = [dict(x, co="BPCL") for x in f.anp_loans()] + [dict(x, co="NAYARA") for x in f.pb_loans()]
    A.sort(key=lambda x: -x["bal"])
    t = sum(x["bal"] for x in A)
    return detail("Employee loan BPCL & NAYARA", "Loan balance today · same as the station app and Petro Byte",
                  [("Total", rs(t), plural(len(A), "staff", "staff"), "neg"), ("BPCL", rs(sum(x['bal'] for x in A if x['co'] == 'BPCL')), "A.N PETROLEUM", ""),
                   ("NAYARA", rs(sum(x['bal'] for x in A if x['co'] == 'NAYARA')), "A.N OIL SERVICES", "")],
                  [row(x["emp"], x["co"], rs(x["bal"]), "neg") for x in A], ("Total", rs(t)), empty="No staff owe a loan.")


def loan_txns(f: F):
    return [t for t in f.T if t.get("kind") != "purchase_bpcl" and not str(t.get("kind") or "").startswith("settle_")
            and re.search(r"interest|\bint\b|int\.|loan|emi|edfs|od\s*chg|penal", (t.get("desc") or "") + " " + (t.get("subject") or ""), re.I)]


def ex_loan_months(f: F):
    X = loan_txns(f)
    rows, tot = [], 0.0
    for m in f.months12():
        x = sorted([t for t in X if t["date"].startswith(m)], key=lambda t: t["date"], reverse=True)
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        dr = sum(num(t["amount"]) for t in x if t.get("dir") != "cr")
        cr = sum(num(t["amount"]) for t in x if t.get("dir") == "cr")
        tot += dr
        rows.append(row(mname(m), plural(len(x), "entry", "entries") + (f" · received {rs(cr)}" if cr else ""), rs(dr) if dr else "—", "neg" if dr else "",
                        [(f"{dname(t['date'])} · {str(t.get('desc') or '')[:40]}", ("+" if t.get("dir") == "cr" else "−") + rs2(t["amount"])) for t in x]))
    return detail("Loan / interest", "Bank alert mails that mention interest, loan, EMI or EDFS · last 12 months",
                  [("Paid · 12 months", rs(tot), "interest / loan debits", "neg")], rows,
                  note="Read from SBI and CUB alert mails. A loan or interest your bank sends no alert mail for will not show here.")


# ---------------- A.N PETROLEUM
def hub_anp(f: F):
    md = f.mdays()
    stm = f.station(md)
    dep = sum(num(r.get("bank")) for r in f.bdep() if r["d"] in md)
    exp = sum(num(r.get("a")) for r in f.sb("expenses") if r["d"] in md)
    com = stm["msL"] * f.comm("ms") + stm["hsdL"] * f.comm("hsd")
    loans = f.anp_loans()
    sh = [r for r in f.sb("payments") if r["d"] in md]
    shT = lambda p: sum(num(r.get("a")) for r in sh if re.search(p, r.get("t") or "", re.I))
    oil = sum(i["value"] for i in f.anp_lubes())
    fs = f.anp_fuel_stock() or {"ms": 0, "hsd": 0, "value": 0}
    pur = [r for r in f.sb("purchases") if r["d"] in md and is_fuel(r.get("item"))]
    tds = sum(num(r.get("tx")) or num(r.get("a")) for r in pur) * 0.001
    rsp = sorted([r for r in f.S.col("rsp") if r.get("date") and r["date"] <= f.sel_s], key=lambda r: r["date"], reverse=True)
    rsp = rsp[0] if rsp else None
    w = (lambda x: x) if f.has_sb else (lambda x: "…")
    return {"title": "A.N Petroleum (BPCL)", "boxes": [
        box("cash", "Cash deposit", w(rs(dep)), "Total this month", lambda: anp_cash(f)),
        box("sales", "Sales", w(rs(stm["fuel"] + stm["lube"])), f"MS {L(stm['msL'])} · HSD {L(stm['hsdL'])} · Total {L(stm['msL'] + stm['hsdL'])}", lambda: anp_sales(f)),
        box("exp", "Expenses", w(rs(exp)), "Total this month", lambda: anp_exp(f)),
        box("pl", "Profit / Loss", w(rs(com)), f"Commission ₹{f.comm('ms'):.2f} MS · ₹{f.comm('hsd'):.2f} HSD per L", lambda: anp_profit(f)),
        box("loan", "Employee loan", w(rs(sum(x['bal'] for x in loans))), plural(len(loans), "staff member") + " owe a loan", lambda: loan_list(f, "ANP")),
        box("short", "Shortage / Beta / Food", w(rs(shT("shortage") + shT("beta") + shT("food"))), f"Shortage {rs(shT('shortage'))} · Beta {rs(shT('beta'))} · Food {rs(shT('food'))}", lambda: anp_short(f)),
        box("oil", "Oil stock details", w(rs(oil) if oil else "—"), "Lubes at the station, at cost", lambda: anp_oil(f)),
        box("stock", "Total stock value", w(rs(fs["value"] + oil)), f"Petrol {L(fs['ms'])} · Diesel {L(fs['hsd'])} + oil", lambda: anp_stock(f)),
        box("tds", "TDS payment", w(rs2(tds)), f"0.1% on {plural(len(pur), 'fuel invoice')}", lambda: anp_tds(f)),
        box("rsp", "RSP details", f"₹{num((rsp.get('ms') or {}).get('rsp')):.2f} / ₹{num((rsp.get('hsd') or {}).get('rsp')):.2f}" if rsp else "—", f"Petrol / Diesel · from {dname(rsp['date'])}" if rsp else "no BPCL price mail yet", lambda: rsp_list(f)),
        box("purch", "Purchase month-wise", w(rs(sum(num(r.get('a')) for r in pur))), f"{plural(len(pur), 'fuel load')} · {L(sum(num(r.get('q')) for r in pur))}", lambda: anp_purch(f)),
        box("mws", "Month-wise sales", w(rs(stm["fuel"] + stm["lube"])), f"Petrol {L(stm['msL'])} · Diesel {L(stm['hsdL'])}", lambda: anp_months(f)),
    ]}


def need_sb(f, title):
    return None if f.has_sb else wait(title, "Station figures are not loaded yet — sign in to the central account in Settings, then press Sync.")


def anp_cash(f: F):
    w = need_sb(f, "Cash deposit · A.N Petroleum")
    if w:
        return w
    md = set(f.mdays())
    cmp_, other = dep_compare(f, md)
    other = [t for t in other if t["co"] == "A.N PETROLEUM"]
    R = [r for r in f.bdep() if r["d"] in md][::-1]
    rows, tB, tBank = [], 0.0, 0.0
    for r in R:
        c = next((e for e in cmp_ if e["d"] == r["d"] and e["kind"] == "deposit_cash" and e["co"] == "A.N PETROLEUM"), None)
        bank = sum(num(x["amount"]) for x in (c or {}).get("bank", []))
        has = bool(c and c["bank"])
        diff = round(bank - num(r.get("bank")), 2)
        pend = not has and (date.fromisoformat(r["d"]) + timedelta(days=2)).isoformat() >= f.today
        stt = ("No deposit · carried forward" if not num(r.get("bank")) else "Waiting for bank" if pend else "Not in bank mails" if not has
               else "✓ Matched" if abs(diff) < 1 else ("Short " if diff < 0 else "Extra ") + rs(abs(diff)))
        tB += num(r.get("bank"))
        tBank += bank
        kv = [("Day cash", rs2(r.get("day"))), ("+ Brought forward", rs2(r.get("carry"))), ("− Vakrangee deposit", rs2(r.get("vak"))), ("Cash to bank", rs2(r.get("bank"))),
              ("In bank (mail)", rs2(bank) if has else "—")] + [("  slip " + dname(x["date"]), rs2(x["amount"])) for x in (c or {}).get("bank", [])] + [("Status", stt)]
        rows.append(row(dname(r["d"]), stt, rs(r.get("bank")), "neg" if ("Short" in stt or "Not in" in stt) else "pos" if "Matched" in stt else "", kv))
    return detail("Cash deposit · A.N Petroleum", mname(f.mk) + " · each day's cash is matched with the next day's bank slips · tap a day",
                  [("Deposited", rs(tB), plural(len(R), "day"), ""), ("In bank", rs(tBank), "matched slips", ""), ("Difference", rs(tBank - tB), "bank − deposited", "neg" if abs(tBank - tB) >= 1 else "")],
                  rows, ("Total", rs(tB)), [(f"Other cash slip · {dname(t['date'])}", rs2(t["amount"]), "") for t in other],
                  note="Each day's cash is deposited the next banking day (up to 4 days for Sundays and holidays). Slips that add up to the sheet amount are matched; the rest are listed as other cash slips.",
                  empty="No cash deposit sheet saved in the station app this month.")


def dep_best(c, amt):
    """The deposit slips that add up exactly (or closest) to the sheet amount — one deposit is often split into slips."""
    from itertools import combinations
    c = c[:14]
    best, bd = [], float("inf")
    for k in range(1, len(c) + 1):
        for combo in combinations(c, k):
            d = abs(sum(num(t["amount"]) for t in combo) - amt)
            if d < bd - 0.5:
                best, bd = list(combo), d
        if bd < 0.5:
            break
    return best, bd


def dep_compare(f: F, dates):
    """Cash of day D is deposited the next banking day: an A.N PETROLEUM sheet day D is matched with cash-deposit credits from D+1
    (Petro Byte deposit date: from D), up to 4 days later for Sundays and holidays."""
    allc = [t for t in f.T if t.get("dir") == "cr"]
    used, out = set(), []
    last = max(dates) if dates else f.sel_s
    entries = []
    for r in f.bdep():
        if r["d"] <= last:
            if num(r.get("bank")):
                entries.append({"co": "A.N PETROLEUM", "d": r["d"], "kind": "deposit_cash", "amt": num(r.get("bank")), "lag": 1})
            if num(r.get("vak")):
                entries.append({"co": "A.N PETROLEUM", "d": r["d"], "kind": "deposit_vakrangee", "amt": num(r.get("vak")), "lag": 1})
    pbd = defaultdict(float)
    for r in f.pba("bankDeposits"):
        d = day_of(r.get("date"))
        if d and d <= last:
            pbd[d] += num(r.get("depositAmt"))
    entries += [{"co": "A.N OIL SERVICES", "d": d, "kind": "deposit_cash", "amt": a, "lag": 0} for d, a in pbd.items() if a]
    entries.sort(key=lambda e: e["d"])
    for e in entries:
        lo = (date.fromisoformat(e["d"]) + timedelta(days=e["lag"])).isoformat()
        hi = (date.fromisoformat(e["d"]) + timedelta(days=4)).isoformat()
        win = sorted([t for t in allc if t.get("kind") == e["kind"] and f.tx_co(t) == e["co"] and t.get("id") not in used and lo <= t["date"] <= hi],
                     key=lambda t: t["date"] + str(t.get("time") or ""))
        days = sorted({t["date"] for t in win})
        tol = max(500, e["amt"] * 0.03)
        got = []
        for k, d in enumerate(days):
            b1, d1 = dep_best([t for t in win if t["date"] == d], e["amt"])
            if d1 <= tol:
                got = b1
                break
            two = [t for t in win if d <= t["date"] <= days[min(k + 1, len(days) - 1)]]
            b2, d2 = dep_best(two, e["amt"])
            if d2 <= tol:
                got = b2
                break
        used.update(t.get("id") for t in got)
        if e["d"] in dates:
            out.append(dict(e, bank=got))
    first = min(dates) if dates else f.sel_s
    nxt = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
    other = [dict(t, co=f.tx_co(t)) for t in allc if t.get("kind") == "deposit_cash" and t.get("id") not in used and first <= t["date"] <= nxt]
    return out, other


def anp_sales(f: F):
    w = need_sb(f, "Sales · A.N Petroleum")
    if w:
        return w
    rows, tm, th, ta = [], 0.0, 0.0, 0.0
    for d in reversed(f.mdays()):
        st = f.station([d])
        if not st["has"]:
            continue
        tm += st["msL"]
        th += st["hsdL"]
        ta += st["fuel"] + st["lube"]
        kv = [(f"{p} · {L(o['l'])}", rs(o["sale"])) for p, o in sorted(st["pumps"].items()) if o["sale"] or o["l"]]
        kv += [("UPI / card", rs(st["digital"])), ("Lubes", rs(st["lube"])), ("Cash", rs(st["cash"]))]
        rows.append(row(dname(d), f"MS {L(st['msL'])} · HSD {L(st['hsdL'])}", rs(st["fuel"] + st["lube"]), "", kv))
    return detail("Sales · A.N Petroleum", mname(f.mk) + " · day by day · tap a day for each pump",
                  [("Sales", rs(ta), plural(len(rows), "day"), ""), ("Petrol", L(tm), "litres", ""), ("Diesel", L(th), "litres", "")], rows, ("Total", rs(ta)),
                  empty="No shift entries this month.")


def anp_exp(f: F):
    w = need_sb(f, "Expenses · A.N Petroleum")
    if w:
        return w
    md = set(f.mdays())
    E = [r for r in f.sb("expenses") if r["d"] in md]
    by = defaultdict(list)
    for r in E:
        by[r["d"]].append(r)
    rows, t = [], 0.0
    for d in sorted(by, reverse=True):
        a = sum(num(r.get("a")) for r in by[d])
        t += a
        rows.append(row(dname(d), plural(len(by[d]), "entry", "entries"), rs(a), "", [(" · ".join(x for x in [r.get("cat") or "Other", r.get("nar") or "", r.get("emp") or ""] if x), rs(r.get("a"))) for r in by[d]]))
    return detail("Expenses · A.N Petroleum", mname(f.mk) + " · tap a day for each expense", [("Expenses", rs(t), plural(len(rows), "day"), "neg")], rows, ("Total", rs(t)),
                  empty="No expenses entered this month.")


def anp_profit(f: F):
    w = need_sb(f, "Profit / Loss · A.N Petroleum")
    if w:
        return w
    rm, rh = f.comm("ms"), f.comm("hsd")
    rows, t, tm, th = [], 0.0, 0.0, 0.0
    for d in reversed(f.mdays()):
        st = f.station([d])
        if not st["has"]:
            continue
        v = st["msL"] * rm + st["hsdL"] * rh
        t += v
        tm += st["msL"]
        th += st["hsdL"]
        rows.append(row(dname(d), f"MS {L(st['msL'])} · HSD {L(st['hsdL'])}", rs(v), "pos",
                        [(f"Petrol {L(st['msL'])} × ₹{rm:.2f}", rs(st["msL"] * rm)), (f"Diesel {L(st['hsdL'])} × ₹{rh:.2f}", rs(st["hsdL"] * rh))]))
    return detail("Profit / Loss · A.N Petroleum", f"Commission = litres × ₹{rm:.2f} petrol, ₹{rh:.2f} diesel",
                  [("Commission", rs(t), plural(len(rows), "day"), "pos"), ("Petrol", L(tm), f"× ₹{rm:.2f}", ""), ("Diesel", L(th), f"× ₹{rh:.2f}", "")], rows, ("Total", rs(t)),
                  empty="No sales this month.")


def loan_list(f: F, co):
    if co == "ANP":
        L_ = f.anp_loans()
        P = f.meta.get("loanp") or []
        rows = [row(x["emp"], plural(len([p for p in P if p.get("emp") == x["emp"]]), "entry", "entries"), rs(x["bal"]), "neg",
                    [(f"{dname(p.get('d') or '')} · {p.get('t')}", ("−" if re.search('recover', p.get('t') or '', re.I) else "+") + rs(p.get("a")))
                     for p in sorted([p for p in P if p.get("emp") == x["emp"] and not re.search("reset", p.get("t") or "", re.I)], key=lambda p: p.get("d") or "", reverse=True)[:20]])
                for x in L_]
        title, sub = "Employee loan · A.N Petroleum", "Balance today · same as the station app's Loan Balance page"
    else:
        L_ = f.pb_loans()
        S = f.pb_staff()
        rows = [row(x["emp"], "", rs(x["bal"]), "neg", [(f"{dname(r['d'])} · {r['raw']}", ("−" + rs(r["recd"])) if r["recd"] else "+" + rs(r["given"]))
                                                       for r in sorted([r for r in S if r["emp"] == x["emp"] and re.search("loan", r["raw"], re.I)], key=lambda r: r["d"], reverse=True)[:20]])
                for x in L_]
        title, sub = "Employee loan · A.N Oil Services", "Balance today · same as Petro Byte's Employee Loan Balance"
    t = sum(x["bal"] for x in L_)
    return detail(title, sub + " · tap a name", [("Total loan balance", rs(t), plural(len(L_), "staff member"), "neg")], rows, ("Total", rs(t)), empty="No staff owe a loan.")


def anp_short(f: F):
    w = need_sb(f, "Shortage / Beta / Food · A.N Petroleum")
    if w:
        return w
    md = set(f.mdays())
    S = [r for r in f.sb("payments") if r["d"] in md and re.search("shortage|beta|food", r.get("t") or "", re.I)]
    by = defaultdict(list)
    for r in S:
        by[r["d"]].append(r)
    T = {"s": 0.0, "b": 0.0, "f": 0.0}
    rows = []
    for d in sorted(by, reverse=True):
        x = by[d]
        g = lambda p: sum(num(r.get("a")) for r in x if re.search(p, r.get("t") or "", re.I))
        s_, b_, f_ = g("shortage"), g("beta"), g("food")
        T["s"] += s_
        T["b"] += b_
        T["f"] += f_
        rows.append(row(dname(d), f"Shortage {rs(s_)} · Beta {rs(b_)} · Food {rs(f_)}", rs(s_ + b_ + f_), "neg" if s_ else "",
                        [(f"{r.get('emp') or '—'} · {r.get('t')}", rs(r.get("a"))) for r in x]))
    return detail("Shortage / Beta / Food · A.N Petroleum", mname(f.mk) + " · tap a day for each staff member",
                  [("Shortage", rs(T["s"]), "this month", "neg"), ("Beta", rs(T["b"]), "this month", ""), ("Food", rs(T["f"]), "this month", "")], rows,
                  ("Total", rs(sum(T.values()))), empty="No shortage, beta or food this month.")


def anp_oil(f: F):
    it = f.anp_lubes()
    t = sum(i["value"] for i in it)
    return detail("Oil stock details · A.N Petroleum", "Lube stock at the station today · quantity × purchase price", [("Oil stock value", rs(t), plural(len(it), "item"), "")],
                  [row(i["name"], f"{fmt_n(i['qty'])} × {rs2(i['rate'])}", rs(i["value"])) for i in it], ("Total", rs(t)), empty="No lube stock in the station app.")


def anp_stock(f: F):
    fs = f.anp_fuel_stock()
    lu = f.anp_lubes()
    rows, t = [], 0.0
    if fs:
        for n, q, r in (("Petrol", fs["ms"], fs["cm"]), ("Diesel", fs["hsd"], fs["ch"])):
            v = q * (r or 0)
            t += v
            rows.append(row(n, f"{L(q)} × {rs2(r) if r else '—'}", rs(v)))
    lv = sum(i["value"] for i in lu)
    t += lv
    rows.append(row("Lubes", plural(len(lu), "item"), rs(lv), "", [(i["name"], rs(i["value"])) for i in lu[:40]]))
    return detail("Total stock value · A.N Petroleum", "Today · fuel at the last tanker purchase rate", [("Total stock value", rs(t), "fuel + lubes", "")], rows, ("Total", rs(t)))


def anp_tds(f: F):
    P = [r for r in f.sb("purchases") if is_fuel(r.get("item"))]
    base = lambda r: num(r.get("tx")) or num(r.get("a"))
    rows, tt = [], 0.0
    for m in f.months12():
        x = sorted([r for r in P if r["d"].startswith(m)], key=lambda r: r["d"], reverse=True)
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        b = sum(base(r) for r in x)
        tt += b * 0.001
        rows.append(row(mname(m), f"{plural(len(x), 'invoice')} · {rs(b)}", rs2(b * 0.001), "", [(f"{dname(r['d'])} · {r.get('inv') or '—'}", rs2(base(r) * 0.001)) for r in x]))
    return detail("TDS payment · A.N Petroleum", "TDS @0.1% on fuel purchases · tap a month for each invoice", [("TDS · 12 months", rs2(tt), "on fuel purchases", "")], rows, ("Total", rs2(tt)))


def rsp_list(f: F):
    R = sorted([r for r in f.S.col("rsp") if r.get("date")], key=lambda r: r["date"], reverse=True)
    v = lambda r, k, x: f"₹{num((r.get(k) or {}).get(x)):,.2f}" if num((r.get(k) or {}).get(x)) else "—"
    return detail("RSP details · BPCL", "From the BPCL price (RSP) mails · newest first",
                  [("Petrol RSP", v(R[0], "ms", "rsp"), "from " + dname(R[0]["date"]), ""), ("Diesel RSP", v(R[0], "hsd", "rsp"), "from " + dname(R[0]["date"]), "")] if R else [],
                  [row(dname(r["date"]), f"Petrol {v(r, 'ms', 'rsp')} · Diesel {v(r, 'hsd', 'rsp')}", "", "",
                       [("Petrol invoice / KL", v(r, "ms", "inv")), ("Diesel invoice / KL", v(r, "hsd", "inv"))]) for r in R[:60]],
                  empty="No BPCL price mail read yet.")


def anp_purch(f: F):
    P = [r for r in f.sb("purchases") if is_fuel(r.get("item"))]
    rows, tA = [], 0.0
    for m in f.months12():
        x = sorted([r for r in P if r["d"].startswith(m)], key=lambda r: r["d"], reverse=True)
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        a = sum(num(r.get("a")) for r in x)
        tA += a
        ms = sum(num(r.get("q")) for r in x if fk(r.get("item")) == "ms")
        hs = sum(num(r.get("q")) for r in x if fk(r.get("item")) == "hsd")
        rows.append(row(mname(m), f"{plural(len(x), 'load')} · Petrol {L(ms)} · Diesel {L(hs)}", rs(a), "",
                        [(f"{dname(r['d'])} · {r.get('item')} {L(r.get('q'))} · {r.get('inv') or ''}", rs(r.get("a"))) for r in x]))
    return detail("Purchase month-wise · A.N Petroleum", "Fuel purchases (tanker loads) · last 12 months", [("Purchases · 12 months", rs(tA), "fuel", "")], rows, ("Total", rs(tA)))


def anp_months(f: F):
    rows, tA = [], 0.0
    for m in f.months12():
        days = sorted({r["d"] for r in f.sb("sales") if r["d"].startswith(m)}, reverse=True)
        if not days:
            rows.append(row(mname(m), NOE, "—"))
            continue
        st = f.station(days)
        a = st["fuel"] + st["lube"]
        tA += a
        rows.append(row(mname(m), f"Petrol {L(st['msL'])} · Diesel {L(st['hsdL'])} · Lubes {rs(st['lube'])}", rs(a), "",
                        [(dname(d), rs(f.station([d])["fuel"] + f.station([d])["lube"])) for d in days]))
    return detail("Month-wise sales · A.N Petroleum", "Last 12 months · tap a month for each day", [("Sales · 12 months", rs(tA), "", "")], rows, ("Total", rs(tA)))


# ---------------- A.N OIL SERVICES (Petro Byte)
def hub_osh(f: F):
    md = set(f.mdays())
    sc = [r for r in f.pb_sc() if r["d"] in md]
    ms, hs, sale = sum(r["ms"] for r in sc), sum(r["hsd"] for r in sc), sum(r["a"] for r in sc)
    om = f.os_margin()
    dep = sum(num(r.get("depositAmt")) for r in f.pba("bankDeposits") if day_of(r.get("date")) in md)
    exp = sum(e["amount"] for e in f.pb_exp() if e["d"] in md and not e["tanker"])
    loans = f.pb_loans()
    shorts = sum(r["short"] for r in f.pb_shorts() if r["d"] in md)
    st = [r for r in f.pb_staff() if r["d"] in md]
    beta = sum(r["amount"] for r in st if re.search("beta", r["raw"], re.I))
    food = sum(r["amount"] for r in st if re.search("food", r["raw"], re.I))
    nay = f.lube_stock("NAYARA")
    oil = sum(i["value"] for i in nay)
    fs = f.os_fuel_stock() or {"ms": 0, "hsd": 0, "value": 0}
    dc = [x for x in f.pba("decants") if day_of(x.get("date"))[:7] == f.mk and day_of(x.get("date")) <= f.sel_s]
    basic = sum(num(x.get("basicValue")) for x in dc)
    rt = f.pb_rate()
    w = (lambda x: x) if f.has_pb else (lambda x: "…")
    return {"title": "A.N Oil Services (Nayara)", "boxes": [
        box("cash", "Cash deposit", w(rs(dep)), "Total this month", lambda: os_cash(f)),
        box("sales", "Sales", w(rs(sale)), f"MS {L(ms)} · HSD {L(hs)} · Total {L(ms + hs)}", lambda: os_sales(f)),
        box("exp", "Expenses", w(rs(exp)), "Total this month", lambda: os_exp(f)),
        box("pl", "Profit / Loss", w(rs(ms * om["ms"] + hs * om["hsd"])), f"Margin ₹{om['ms']:.2f} MS · ₹{om['hsd']:.2f} HSD per L", lambda: os_profit(f)),
        box("loan", "Employee loan", w(rs(sum(x['bal'] for x in loans))), plural(len(loans), "staff member") + " owe a loan", lambda: loan_list(f, "OS")),
        box("short", "Shortage / Beta / Food", w(rs(shorts + beta + food)), f"Shortage {rs(shorts)} · Beta {rs(beta)} · Food {rs(food)}", lambda: os_short(f)),
        box("oil", "Oil stock details", rs(oil) if oil else "—", "Nayara lubes, at cost", lambda: lube_list(f, "NAYARA", "Oil stock details · A.N Oil Services")),
        box("stock", "Total stock value", w(rs(fs["value"] + oil)), f"MS {L(fs['ms'])} · HSD {L(fs['hsd'])} + oil", lambda: os_stock(f)),
        box("tds", "TDS payment", w(rs2(basic * 0.001)), f"0.1% on {plural(len(dc), 'tanker load')}", lambda: os_tds(f)),
        box("rsp", "RSP details", f"₹{num(rt.get('ms')):.2f} / ₹{num(rt.get('hsd')):.2f}" if rt else "—", f"MS / HSD · from {dname(day_of(rt.get('date')))}" if rt else "no Nayara rate yet", lambda: os_rsp(f)),
        box("purch", "Purchase month-wise", w(rs(basic)), f"{plural(len(dc), 'tanker load')} · {L(sum(num(x.get('received')) for x in dc))}", lambda: os_purch(f)),
        box("mws", "Month-wise sales", w(rs(sale)), f"MS {L(ms)} · HSD {L(hs)}", lambda: os_months(f)),
    ]}


def need_pb(f, title):
    return None if f.has_pb else wait(title, "Petro Byte figures are not loaded yet — press Sync.")


def os_cash(f: F):
    w = need_pb(f, "Cash deposit · A.N Oil Services")
    if w:
        return w
    md = set(f.mdays())
    cmp_ = [e for e in dep_compare(f, md)[0] if e["co"] == "A.N OIL SERVICES"]
    by = defaultdict(list)
    for r in f.pba("bankDeposits"):
        d = day_of(r.get("date"))
        if d in md and num(r.get("depositAmt")):
            by[d].append(r)
    rows, tB, tBank = [], 0.0, 0.0
    for d in sorted(by, reverse=True):
        a = sum(num(r.get("depositAmt")) for r in by[d])
        c = next((e for e in cmp_ if e["d"] == d), None)
        bank = sum(num(x["amount"]) for x in (c or {}).get("bank", []))
        has = bool(c and c["bank"])
        diff = round(bank - a, 2)
        pend = not has and (date.fromisoformat(d) + timedelta(days=2)).isoformat() >= f.today
        stt = "Waiting for bank" if pend else "Not in bank mails" if not has else "✓ Matched" if abs(diff) < 1 else ("Short " if diff < 0 else "Extra ") + rs(abs(diff))
        tB += a
        tBank += bank
        rows.append(row(dname(d), stt, rs(a), "neg" if ("Short" in stt or "Not in" in stt) else "pos" if "Matched" in stt else "",
                        [(r.get("note") or r.get("bank") or "Cash deposit", rs(r.get("depositAmt"))) for r in by[d]] + [("In bank (mail)", rs(bank) if has else "—")]))
    return detail("Cash deposit · A.N Oil Services", mname(f.mk) + " · Petro Byte vs bank mails · tap a day",
                  [("Deposited", rs(tB), plural(len(rows), "day"), ""), ("In bank", rs(tBank), "from bank mails", ""), ("Difference", rs(tBank - tB), "bank − deposited", "neg" if abs(tBank - tB) >= 1 else "")],
                  rows, ("Total", rs(tB)), empty="No cash deposit in Petro Byte this month.")


def os_sales(f: F):
    w = need_pb(f, "Sales · A.N Oil Services")
    if w:
        return w
    md = set(f.mdays())
    by = defaultdict(list)
    for r in f.pb_sc():
        if r["d"] in md:
            by[r["d"]].append(r)
    rows, tm, th, ta = [], 0.0, 0.0, 0.0
    for d in sorted(by, reverse=True):
        x = by[d]
        m, h, a = sum(r["ms"] for r in x), sum(r["hsd"] for r in x), sum(r["a"] for r in x)
        tm += m
        th += h
        ta += a
        rows.append(row(dname(d), f"MS {L(m)} · HSD {L(h)}", rs(a), "", [(" · ".join(v for v in [r["pump"], r["shift"], r["name"]] if v) or "Shift", rs(r["a"])) for r in x]))
    return detail("Sales · A.N Oil Services", mname(f.mk) + " · tap a day for each shift",
                  [("Sales", rs(ta), plural(len(rows), "day"), ""), ("MS", L(tm), "litres", ""), ("HSD", L(th), "litres", "")], rows, ("Total", rs(ta)),
                  empty="No shift closings in Petro Byte this month.")


def os_exp(f: F):
    w = need_pb(f, "Expenses · A.N Oil Services")
    if w:
        return w
    md = set(f.mdays())
    by = defaultdict(list)
    for e in f.pb_exp():
        if e["d"] in md and not e["tanker"]:
            by[e["d"]].append(e)
    rows, t = [], 0.0
    for d in sorted(by, reverse=True):
        a = sum(e["amount"] for e in by[d])
        t += a
        rows.append(row(dname(d), plural(len(by[d]), "entry", "entries"), rs(a), "", [(" · ".join(v for v in [e["head"], e["note"], e["person"]] if v), rs(e["amount"])) for e in by[d]]))
    return detail("Expenses · A.N Oil Services", mname(f.mk) + " · tanker costs are on the Tanker page", [("Expenses", rs(t), plural(len(rows), "day"), "neg")], rows, ("Total", rs(t)),
                  empty="No expenses in Petro Byte this month.")


def os_profit(f: F):
    w = need_pb(f, "Profit / Loss · A.N Oil Services")
    if w:
        return w
    om = f.os_margin()
    md = set(f.mdays())
    by = defaultdict(lambda: {"ms": 0.0, "hsd": 0.0})
    for r in f.pb_sc():
        if r["d"] in md:
            by[r["d"]]["ms"] += r["ms"]
            by[r["d"]]["hsd"] += r["hsd"]
    rows, t = [], 0.0
    for d in sorted(by, reverse=True):
        o = by[d]
        v = o["ms"] * om["ms"] + o["hsd"] * om["hsd"]
        t += v
        rows.append(row(dname(d), f"MS {L(o['ms'])} · HSD {L(o['hsd'])}", rs(v), "pos", [(f"MS {L(o['ms'])} × ₹{om['ms']:.2f}", rs(o["ms"] * om["ms"])), (f"HSD {L(o['hsd'])} × ₹{om['hsd']:.2f}", rs(o["hsd"] * om["hsd"]))]))
    return detail("Profit / Loss · A.N Oil Services", "Litres × margin per litre", [("Profit", rs(t), plural(len(rows), "day"), "pos")], rows, ("Total", rs(t)), empty="No sales this month.")


def os_short(f: F):
    w = need_pb(f, "Shortage / Beta / Food · A.N Oil Services")
    if w:
        return w
    md = set(f.mdays())
    sh = [r for r in f.pb_shorts() if r["d"] in md]
    st = [r for r in f.pb_staff() if r["d"] in md and re.search("beta|food", r["raw"], re.I)]
    days = sorted({r["d"] for r in sh} | {r["d"] for r in st}, reverse=True)
    T = {"s": 0.0, "b": 0.0, "f": 0.0}
    rows = []
    for d in days:
        s_ = sum(r["short"] for r in sh if r["d"] == d)
        b_ = sum(r["amount"] for r in st if r["d"] == d and re.search("beta", r["raw"], re.I))
        f_ = sum(r["amount"] for r in st if r["d"] == d and re.search("food", r["raw"], re.I))
        T["s"] += s_
        T["b"] += b_
        T["f"] += f_
        kv = [(f"{r['name']} · shortage", rs(r["short"])) for r in sh if r["d"] == d] + [(f"{r['emp']} · {r['raw']}", rs(r["amount"])) for r in st if r["d"] == d]
        rows.append(row(dname(d), f"Shortage {rs(s_)} · Beta {rs(b_)} · Food {rs(f_)}", rs(s_ + b_ + f_), "neg" if s_ else "", kv))
    return detail("Shortage / Beta / Food · A.N Oil Services", mname(f.mk) + " · tap a day for each staff member",
                  [("Shortage", rs(T["s"]), "this month", "neg"), ("Beta", rs(T["b"]), "this month", ""), ("Food", rs(T["f"]), "this month", "")], rows,
                  ("Total", rs(sum(T.values()))), empty="No shortage, beta or food this month.")


def os_stock(f: F):
    fs = f.os_fuel_stock()
    nay = f.lube_stock("NAYARA")
    rows, t = [], 0.0
    if fs:
        t += fs["value"]
        rows.append(row("MS + HSD", f"{L(fs['ms'])} + {L(fs['hsd'])}", rs(fs["value"]), "", [(f"{x.get('name') or 'Tank'} · {x.get('product') or ''}", L(x.get("stock"))) for x in fs["tanks"]]))
    lv = sum(i["value"] for i in nay)
    t += lv
    rows.append(row("Nayara lubes", plural(len(nay), "item"), rs(lv), "", [(i["name"], rs(i["value"])) for i in nay[:40]]))
    return detail("Total stock value · A.N Oil Services", "Today · fuel at selling price less margin", [("Total stock value", rs(t), "fuel + lubes", "")], rows, ("Total", rs(t)))


def decant_rows(f):
    return [{"d": day_of(x.get("date")), "q": num(x.get("received")), "b": num(x.get("basicValue")), "inv": x.get("invoice") or x.get("invoiceNo") or x.get("inv") or "", "p": x.get("product") or ""}
            for x in f.pba("decants") if day_of(x.get("date"))]


def os_tds(f: F):
    D = decant_rows(f)
    rows, tt = [], 0.0
    for m in f.months12():
        x = sorted([r for r in D if r["d"].startswith(m)], key=lambda r: r["d"], reverse=True)
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        b = sum(r["b"] for r in x)
        tt += b * 0.001
        rows.append(row(mname(m), f"{plural(len(x), 'load')} · {rs(b)}", rs2(b * 0.001), "", [(f"{dname(r['d'])} · {r['inv'] or '—'}", rs2(r["b"] * 0.001)) for r in x]))
    return detail("TDS payment · A.N Oil Services", "TDS @0.1% on the basic value of each Nayara tanker load", [("TDS · 12 months", rs2(tt), "", "")], rows, ("Total", rs2(tt)))


def os_rsp(f: F):
    R = sorted([r for r in f.pba("rates") if isinstance(r, dict) and r.get("date")], key=lambda r: day_of(r["date"]), reverse=True)
    return detail("RSP details · Nayara", "Nayara selling price from Petro Byte · newest first",
                  [("MS", f"₹{num(R[0].get('ms')):.2f}", "from " + dname(day_of(R[0]['date'])), ""), ("HSD", f"₹{num(R[0].get('hsd')):.2f}", "", "")] if R else [],
                  [row(dname(day_of(r["date"])), f"MS ₹{num(r.get('ms')):.2f} · HSD ₹{num(r.get('hsd')):.2f}") for r in R[:60]], empty="No Nayara rate saved in Petro Byte.")


def os_purch(f: F):
    D = decant_rows(f)
    rows, tB = [], 0.0
    for m in f.months12():
        x = sorted([r for r in D if r["d"].startswith(m)], key=lambda r: r["d"], reverse=True)
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        b = sum(r["b"] for r in x)
        tB += b
        rows.append(row(mname(m), f"{plural(len(x), 'load')} · {L(sum(r['q'] for r in x))}", rs(b), "", [(f"{dname(r['d'])} · {r['p']} {L(r['q'])} · {r['inv']}", rs(r["b"])) for r in x]))
    return detail("Purchase month-wise · A.N Oil Services", "Nayara tanker loads · last 12 months", [("Purchases · 12 months", rs(tB), "", "")], rows, ("Total", rs(tB)))


def os_months(f: F):
    S = f.pb_sc()
    rows, tA = [], 0.0
    for m in f.months12():
        x = [r for r in S if r["d"].startswith(m)]
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        a = sum(r["a"] for r in x)
        tA += a
        by = defaultdict(float)
        for r in x:
            by[r["d"]] += r["a"]
        rows.append(row(mname(m), f"MS {L(sum(r['ms'] for r in x))} · HSD {L(sum(r['hsd'] for r in x))}", rs(a), "", [(dname(d), rs(v)) for d, v in sorted(by.items(), reverse=True)]))
    return detail("Month-wise sales · A.N Oil Services", "Last 12 months · tap a month for each day", [("Sales · 12 months", rs(tA), "", "")], rows, ("Total", rs(tA)))


# ---------------- A.N ASSOCIATES (Lubricants)
def as_rows(f):
    out = []
    for d in f.lube_docs("A.N ASSOCIATES"):
        for r in d.get("rows") or []:
            out.append(dict(r, m=str(r.get("d") or d.get("month") or "")[:7]))
    return out


def as_purch(f):
    out = []
    for d in f.lube_docs("A.N ASSOCIATES"):
        for r in d.get("purch") or []:
            out.append(dict(r, m=str(r.get("d") or d.get("month") or "")[:7]))
    return out


def by_item(rows):
    o = {}
    for r in rows:
        x = o.setdefault(r.get("item") or "—", {"item": r.get("item") or "—", "qty": 0.0, "amt": 0.0, "cost": 0.0})
        x["qty"] += num(r.get("qty"))
        x["amt"] += num(r.get("amt"))
        x["cost"] += num(r.get("cost"))
    return sorted(o.values(), key=lambda x: -x["amt"])


def hub_ash(f: F):
    R0 = as_rows(f)
    mk = month_fallback([r["m"] + "-01" for r in R0 if r["m"]], f.mk)
    ML = lab(mk, f.mk)
    R = [r for r in R0 if r["m"] == mk]
    P = [r for r in as_purch(f) if r["m"] == mk]
    sale, cost = sum(num(r.get("amt")) for r in R), sum(num(r.get("cost")) for r in R)
    top = (by_item(R) or [None])[0]
    gk = any(r.get("gst") in (True, False) for r in R)
    has = bool(f.lube_docs("A.N ASSOCIATES"))
    w = (lambda x: x) if has else (lambda x: NOE)
    return {"title": "A.N Associates (Lubricants)", "boxes": [
        box("mws", "Sales month-wise", w(rs(sale)), f"{ML} · {fmt_n(sum(num(r.get('qty')) for r in R))} units", lambda: as_months(f, "sale")),
        box("purch", "Purchase month-wise", rs(sum(num(r.get('amt')) for r in P)) if P else NOE, f"{ML} · {plural(len(P), 'purchase line')}" if P else "no purchase in " + mname(mk), lambda: as_months(f, "purch")),
        box("pl", "Profit / Loss", w(rs(sale - cost)), f"{ML} · sales {rs(sale)} − cost {rs(cost)}", lambda: as_months(f, "pl")),
        box("top", "Top sales product", top["item"] if top else NOE, f"{ML} · {rs(top['amt'])} · {fmt_n(top['qty'])} units" if top else "no sales in " + mname(mk), lambda: as_top(f, mk)),
        box("gst", "GST sales value", rs(sum(num(r.get('amt')) for r in R if r.get('gst') is True)) if gk else NOE, ML + " · GST items" if gk else "GST flags not loaded yet", lambda: as_gst(f, True)),
        box("ngst", "NON-GST sales value", rs(sum(num(r.get('amt')) for r in R if r.get('gst') is False)) if gk else NOE, ML + " · non-GST items" if gk else "GST flags not loaded yet", lambda: as_gst(f, False)),
    ]}


def as_months(f: F, what):
    R, P = as_rows(f), as_purch(f)
    title = {"sale": "Sales month-wise", "purch": "Purchase month-wise", "pl": "Profit / Loss"}[what] + " · A.N Associates"
    if not f.lube_docs("A.N ASSOCIATES"):
        return wait(title, "No A.N ASSOCIATES lube book loaded yet — open A.N AI on the PC (Nayara dashboard sign-in) and press Sync.")
    rows, tot = [], 0.0
    for m in f.months12():
        x = [r for r in (P if what == "purch" else R) if r["m"] == m]
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        if what == "pl":
            v = sum(num(r.get("amt")) - num(r.get("cost")) for r in x)
            kv = [(i["item"], rs(i["amt"] - i["cost"])) for i in by_item(x)]
            sub = f"sales {rs(sum(num(r.get('amt')) for r in x))} − cost {rs(sum(num(r.get('cost')) for r in x))}"
        else:
            v = sum(num(r.get("amt")) for r in x)
            kv = [(f"{i['item']} · {fmt_n(i['qty'])}", rs(i["amt"])) for i in by_item(x)]
            sub = plural(len(x), "line")
        tot += v
        rows.append(row(mname(m), sub, rs(v), "neg" if v < 0 else "", kv))
    return detail(title, "Last 12 months · tap a month for each product", [("12 months", rs(tot), "", "")], rows, ("Total", rs(tot)))


def as_top(f: F, mk):
    x = [r for r in as_rows(f) if r["m"] == mk]
    L_ = by_item(x)
    t = sum(i["amt"] for i in L_)
    return detail("Top sales product · A.N Associates", mname(mk) + " · products by sale value",
                  [("Top product", L_[0]["item"], rs(L_[0]["amt"]), "")] if L_ else [],
                  [row(f"{n + 1}. {i['item']}", f"{fmt_n(i['qty'])} units · {round(i['amt'] / t * 100) if t else 0}%", rs(i["amt"])) for n, i in enumerate(L_)], ("Total", rs(t)), empty="No sales.")


def as_gst(f: F, g):
    title = ("GST" if g else "NON-GST") + " sales value · A.N Associates"
    R = as_rows(f)
    if not any(r.get("gst") in (True, False) for r in R):
        return wait(title, "GST flags are not loaded yet — press Sync in the A.N AI desktop app (version 2.55 or later).")
    rows, t = [], 0.0
    for m in f.months12():
        x = [r for r in R if r["m"] == m and r.get("gst") is g]
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        a = sum(num(r.get("amt")) for r in x)
        t += a
        rows.append(row(mname(m), plural(len(by_item(x)), "product"), rs(a), "", [(i["item"], rs(i["amt"])) for i in by_item(x)]))
    return detail(title, "Last 12 months · tap a month for each product", [("12 months", rs(t), "", "")], rows, ("Total", rs(t)))


# ---------------- A.N TANKER
TKS = ["20 KL", "22 KL", "13 KL"]


def tk_name(k):
    return "13 KL (Syristi)" if k == "13 KL" else k


def tanker_rows(f: F):
    rent = [{"d": day_of(r.get("date")), "tk": f.tanker_of({"tanker": r.get("tanker")}) or str(r.get("tanker") or ""), "from": r.get("from") or "", "to": r.get("to") or r.get("destination") or "",
             "driver": r.get("driver") or "", "amount": num(r.get("amount"))} for r in f.pba("tankerRents") if isinstance(r, dict) and day_of(r.get("date"))]
    exp = [dict(e, tk=e["tanker"]) for e in f.pb_exp() if e["tanker"]]
    for r in f.pba("empLedger"):
        if isinstance(r, dict) and not r.get("info") and num(r.get("given")) > 0 and f.tanker_of(r) == "13 KL" and not re.search("short", r.get("type") or "", re.I):
            exp.append({"d": day_of(r.get("date")), "head": r.get("type") or "Staff", "note": r.get("note") or "", "amount": num(r.get("given")), "tk": "13 KL", "person": r.get("emp") or ""})
    return rent, [e for e in exp if e["d"]]


def is_fuel_exp(e):
    return bool(re.search(r"diesel|hsd|fuel|ad\s*-?blue|\bdef\b|urea", (e.get("head") or "") + " " + (e.get("note") or ""), re.I))


def hub_tkh(f: F):
    R, E = tanker_rows(f)
    mk = f.mk
    r = lambda ks: sum(x["amount"] for x in R if x["d"].startswith(mk) and x["tk"] in ks)
    n = lambda ks: len([x for x in R if x["d"].startswith(mk) and x["tk"] in ks])
    e = lambda ks: sum(x["amount"] for x in E if x["d"].startswith(mk) and x["tk"] in ks)
    fu = lambda ks: sum(x["amount"] for x in E if x["d"].startswith(mk) and x["tk"] in ks and is_fuel_exp(x))
    w = (lambda x: x) if f.has_pb else (lambda x: "…")
    B = []
    for k in TKS:
        B.append(box("rent", tk_name(k) + " load rent", w(rs(r([k]))), "This month · " + plural(n([k]), "trip"), lambda k=k: tk_rent(f, k)))
    for k in TKS:
        B.append(box("exp", tk_name(k) + " all expenses", w(rs(e([k]))), "This month", lambda k=k: tk_exp(f, k)))
    B.append(box("pl", "20 / 22 KL profit", w(rs(r(["20 KL", "22 KL"]) - e(["20 KL", "22 KL"]))), f"Rent {rs(r(['20 KL', '22 KL']))} − expenses {rs(e(['20 KL', '22 KL']))}", lambda: tk_profit(f)))
    B.append(box("fuel", "20 & 22 KL Diesel / AdBlue purchase", w(rs(fu(["20 KL", "22 KL"]))), "This month · tanker expense report", lambda: tk_fuel(f, ["20 KL", "22 KL"])))
    B.append(box("fuel", "13 KL Diesel / AdBlue purchase", w(rs(fu(["13 KL"]))), "This month · tanker expense report", lambda: tk_fuel(f, ["13 KL"])))
    return {"title": "A.N Tanker", "boxes": B}


def _months_detail(f, title, sub, items, kpi_label, tone, kvf, subf):
    rows, tot = [], 0.0
    for m in f.months12():
        x = sorted([i for i in items if i["d"].startswith(m)], key=lambda i: i["d"], reverse=True)
        if not x:
            rows.append(row(mname(m), NOE, "—"))
            continue
        a = sum(i["amount"] for i in x)
        tot += a
        rows.append(row(mname(m), subf(x), rs(a), tone, [kvf(i) for i in x]))
    return detail(title, sub, [(kpi_label, rs(tot), "12 months", tone)], rows, ("Total", rs(tot)))


def tk_rent(f: F, k):
    if not f.has_pb:
        return wait(tk_name(k) + " load rent", "Petro Byte figures are not loaded yet — press Sync.")
    R, _ = tanker_rows(f)
    return _months_detail(f, tk_name(k) + " load rent", "Rent received · last 12 months · tap a month for each trip", [x for x in R if x["tk"] == k], "Rent", "pos",
                          lambda i: (f"{dname(i['d'])} · {' → '.join(v for v in [i['from'], i['to']] if v) or '—'} · {i['driver']}", rs(i["amount"])), lambda x: plural(len(x), "trip"))


def tk_exp(f: F, k):
    if not f.has_pb:
        return wait(tk_name(k) + " all expenses", "Petro Byte figures are not loaded yet — press Sync.")
    _, E = tanker_rows(f)
    return _months_detail(f, tk_name(k) + " all expenses", "Tanker expense report · last 12 months", [x for x in E if x["tk"] == k], "Expenses", "neg",
                          lambda i: (f"{dname(i['d'])} · {i['head']} {i.get('note') or ''}".strip(), rs(i["amount"])), lambda x: plural(len(x), "entry", "entries"))


def tk_fuel(f: F, ks):
    title = ("20 & 22 KL" if len(ks) > 1 else "13 KL") + " Diesel / AdBlue purchase"
    if not f.has_pb:
        return wait(title, "Petro Byte figures are not loaded yet — press Sync.")
    _, E = tanker_rows(f)
    kind = lambda e: "AdBlue" if re.search(r"ad\s*-?blue|\bdef\b|urea", e["head"] + " " + (e.get("note") or ""), re.I) else "Diesel"
    return _months_detail(f, title, "Diesel and AdBlue in the tanker expense report", [x for x in E if x["tk"] in ks and is_fuel_exp(x)], "Diesel + AdBlue", "",
                          lambda i: (f"{dname(i['d'])} · {i['tk']} · {kind(i)}", rs(i["amount"])),
                          lambda x: f"Diesel {rs(sum(i['amount'] for i in x if kind(i) == 'Diesel'))} · AdBlue {rs(sum(i['amount'] for i in x if kind(i) == 'AdBlue'))}")


def tk_profit(f: F):
    if not f.has_pb:
        return wait("20 / 22 KL profit", "Petro Byte figures are not loaded yet — press Sync.")
    R, E = tanker_rows(f)
    K = ["20 KL", "22 KL"]
    rows, tr, te = [], 0.0, 0.0
    for m in f.months12():
        per = [(k, sum(x["amount"] for x in R if x["tk"] == k and x["d"].startswith(m)), sum(x["amount"] for x in E if x["tk"] == k and x["d"].startswith(m))) for k in K]
        r_, e_ = sum(p[1] for p in per), sum(p[2] for p in per)
        if not r_ and not e_:
            rows.append(row(mname(m), NOE, "—"))
            continue
        tr += r_
        te += e_
        rows.append(row(mname(m), f"Rent {rs(r_)} · expenses {rs(e_)}", rs(r_ - e_), "neg" if r_ < e_ else "pos", [(f"{k} · rent {rs(a)} − exp {rs(b)}", rs(a - b)) for k, a, b in per]))
    return detail("20 / 22 KL profit", "Rent received − all expenses · last 12 months",
                  [("Profit · 12 months", rs(tr - te), "", "neg" if tr < te else "pos"), ("Rent", rs(tr), "20 + 22 KL", ""), ("Expenses", rs(te), "20 + 22 KL", "neg")], rows, ("Total", rs(tr - te)),
                  note="Expenses count on the day paid and rent on the day of the trip, so one month can show a loss.")


# ---------------- Pump UPI / CARD
SETK = [("settle_paytm", "Paytm"), ("settle_mobikwik", "MobiKwik"), ("settle_pinelabs", "Pine Labs"), ("settle_cubqr", "CUB QR")]


def pm_bpcl(f, kind):
    return [{"d": r["d"], "who": r.get("pump") or "—", "sub": " ".join(v for v in [r.get("m"), r.get("t")] if v), "a": num(r.get("a"))}
            for r in f.sb("shiftPayments") if re.search("upi" if kind == "upi" else "card", r.get("t") or "", re.I)]


def pm_nay(f, kind):
    return [{"d": r["d"], "who": r["pump"] or "—", "sub": " · ".join(v for v in [r["shift"], r["name"]] if v), "a": r[kind]} for r in f.pb_sc() if r[kind]]


def pm_settle(f):
    return [{"d": t["date"], "co": f.tx_co(t), "kind": t.get("kind"), "a": num(t.get("amount")), "acct": t.get("account") or "", "desc": t.get("desc") or ""}
            for t in f.T if t.get("dir") == "cr" and str(t.get("kind") or "").startswith("settle_")]


def hub_pmh(f: F):
    def tot(rows):
        m = month_fallback([r["d"] for r in rows], f.mk)
        x = [r for r in rows if r["d"].startswith(m)]
        return m, sum(r["a"] for r in x), len({r["d"] for r in x})
    B = []
    for key, title, rows, co in (("upi", "BPCL UPI settlement details", pm_bpcl(f, "upi"), "A.N PETROLEUM"), ("card", "BPCL CARD settlement details", pm_bpcl(f, "card"), "A.N PETROLEUM"),
                                 ("upi", "NAYARA UPI settlement details", pm_nay(f, "upi"), "A.N OIL SERVICES"), ("card", "NAYARA CARD settlement details", pm_nay(f, "card"), "A.N OIL SERVICES")):
        m, a, n = tot(rows)
        B.append(box(key, title, rs(a), f"{lab(m, f.mk)} · {plural(n, 'day')} · {co}", lambda title=title, rows=rows: pm_daily(f, title, rows)))
    S = pm_settle(f)
    sm = month_fallback([r["d"] for r in S], f.mk)
    sx = [r for r in S if r["d"].startswith(sm)]
    B.append(box("tds", "Bank settlement", rs(sum(r["a"] for r in sx)), f"{lab(sm, f.mk)} · {plural(len(sx), 'credit')} · Paytm, MobiKwik, Pine Labs, CUB QR", lambda: pm_bank(f)))
    sh = sum(r - e for _, _, e, r in shortage_days(f))
    B.append(box("short", "Shortage", rs(sh), "This month · settlement received − previous day's UPI + card", lambda: pm_short(f)))
    return {"title": "Pump UPI/CARD Transaction", "boxes": B}


def pm_daily(f, title, rows):
    m = month_fallback([r["d"] for r in rows], f.mk)
    x = [r for r in rows if r["d"].startswith(m)]
    by = defaultdict(list)
    for r in x:
        by[r["d"]].append(r)
    R, t = [], 0.0
    for d in sorted(by, reverse=True):
        a = sum(r["a"] for r in by[d])
        t += a
        R.append(row(dname(d), plural(len(by[d]), "entry", "entries"), rs(a), "", [(f"{r['who']} · {r['sub']}".strip(" ·"), rs(r["a"])) for r in by[d]]))
    months = [(mname(q), rs(sum(r["a"] for r in rows if r["d"].startswith(q))), "") for q in f.months12() if any(r["d"].startswith(q) for r in rows)]
    return detail(title, mname(m) + " · day by day · tap a day for each pump", [(lab(m, f.mk), rs(t), plural(len(R), "day"), "")], R, ("Total", rs(t)), months, empty="No entries.")


def pm_bank(f):
    S = pm_settle(f)
    m = month_fallback([r["d"] for r in S], f.mk)
    x = [r for r in S if r["d"].startswith(m)]
    by = defaultdict(list)
    for r in x:
        by[r["d"]].append(r)
    R, t = [], 0.0
    for d in sorted(by, reverse=True):
        a = sum(r["a"] for r in by[d])
        t += a
        R.append(row(dname(d), " · ".join(f"{n} {rs(sum(r['a'] for r in by[d] if r['kind'] == k))}" for k, n in SETK if any(r["kind"] == k for r in by[d])), rs(a), "pos",
                     [(f"{r['co'] or 'Not assigned'} · {KL.get(r['kind'], r['kind'])} · {r['acct']}", rs(r["a"])) for r in by[d]]))
    months = [(mname(q), rs(sum(r["a"] for r in S if r["d"].startswith(q))), "") for q in f.months12() if any(r["d"].startswith(q) for r in S)]
    return detail("Bank settlement", mname(m) + " · credited in the bank · tap a day",
                  [(lab(m, f.mk), rs(t), plural(len(R), "day"), "pos")] + [(c, rs(sum(r["a"] for r in x if r["co"] == c)), "settlements", "") for c in ("A.N PETROLEUM", "A.N OIL SERVICES")],
                  R, ("Total", rs(t)), months, empty="No settlement credit mails yet.")


def shortage_days(f):
    P = defaultdict(float)
    for r in pm_bpcl(f, "upi") + pm_bpcl(f, "card"):
        P[("A.N PETROLEUM", r["d"])] += r["a"]
    for r in pm_nay(f, "upi") + pm_nay(f, "card"):
        P[("A.N OIL SERVICES", r["d"])] += r["a"]
    S = pm_settle(f)
    out = []
    for d in f.mdays():
        if d >= f.today:
            continue
        prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
        for c in ("A.N PETROLEUM", "A.N OIL SERVICES"):
            e = P.get((c, prev), 0.0)
            r = sum(s["a"] for s in S if s["co"] == c and s["d"] == d)
            if e or r:
                out.append((d, c, e, r))
    return out


def pm_short(f):
    D = shortage_days(f)
    rows = []
    for d in sorted({x[0] for x in D}, reverse=True):
        x = [y for y in D if y[0] == d]
        e, r = sum(y[2] for y in x), sum(y[3] for y in x)
        rows.append(row(dname(d), f"Expected {rs(e)} · received {rs(r)}", rs(r - e), "neg" if r - e < -0.5 else "pos" if r - e > 0.5 else "",
                        [(("BPCL" if c == "A.N PETROLEUM" else "NAYARA") + f" · expected {rs(a)} · got {rs(b)}", rs(b - a)) for _, c, a, b in x]))
    T = {c: sum(r - e for _, cc, e, r in D if cc == c) for c in ("A.N PETROLEUM", "A.N OIL SERVICES")}
    t = sum(T.values())
    return detail("Shortage · Pump UPI/CARD", mname(f.mk) + " · settlement received vs previous day's UPI + card · today is left out (settles tomorrow)",
                  [("Difference", rs(t), "short" if t < -0.5 else "no shortage", "neg" if t < -0.5 else "pos"), ("BPCL", rs(T["A.N PETROLEUM"]), "", "neg" if T["A.N PETROLEUM"] < -0.5 else ""),
                   ("NAYARA", rs(T["A.N OIL SERVICES"]), "", "neg" if T["A.N OIL SERVICES"] < -0.5 else "")], rows, ("Total", rs(t)),
                  note="Minus means less money came into the bank than the UPI + card taken the day before. Weekend settlements arrive together — watch the month total.")


# ---------------- BPCL Transaction (Mail)
BX = {"pnb": ("PNB transactions", lambda f, t: f.tx_bank(t) == "PNB"), "sbi": ("SBI transactions", lambda f, t: f.tx_bank(t) == "SBI"), "cub": ("CUB transactions", lambda f, t: f.tx_bank(t) == "CUB"),
      "paytm": ("Paytm transaction", lambda f, t: t.get("kind") == "settle_paytm"), "mobikwik": ("MobiKwik transaction", lambda f, t: t.get("kind") == "settle_mobikwik"),
      "all": ("All transactions in one", lambda f, t: True), "other": ("Others transaction", lambda f, t: t.get("kind") in ("credit_other", "expense_other", "transfer") or t.get("kind") not in KL)}


def hub_btx(f: F):
    B = []
    for k, (title, flt) in BX.items():
        a = [t for t in f.T if flt(f, t)]
        m = month_fallback([t["date"] for t in a], f.mk)
        x = [t for t in a if t["date"].startswith(m)]
        cr = sum(num(t["amount"]) for t in x if t.get("dir") == "cr")
        dr = sum(num(t["amount"]) for t in x if t.get("dir") != "cr")
        B.append(box("upi" if k in ("paytm", "mobikwik") else "cash", title, "Cr " + rs(cr), f"{lab(m, f.mk)} · Dr {rs(dr)} · {plural(len(x), 'transaction')}", lambda k=k: bx_table(f, k)))
    news = f.S.col("news")
    act = [n for n in news if n.get("tag") == "action" and str(n.get("date") or "") >= (f.sel - timedelta(days=30)).isoformat()]
    inv = [v for v in f.S.col("inv") if str(v.get("date") or "").startswith(f.mk)]
    ni = len([v for v in inv if re.match(r"^\d{8,}$", str(v.get("no") or ""))])
    B.append(box("short", "Mail follow up", plural(len(act), "need action", "need action"), f"Last 30 days · {len(news)} BPCL mails", lambda: bx_follow(f)))
    B.append(box("gst", "Invoice mail indication", plural(ni, "invoice"), f"This month · {plural(len([v for v in inv if v.get('kind') == 'credit_note']), 'credit note')} · {len([v for v in inv if v.get('kind') == 'cancelled'])} cancelled", lambda: bx_invoices(f)))
    pnb = B.pop(0)                                     # PNB (A.N OIL SERVICES mailbox) goes in the 9th box
    B.append(pnb)
    return {"title": "BPCL Transaction (Mail)", "boxes": B}


def bx_table(f, k):
    title, flt = BX[k]
    a = [t for t in f.T if flt(f, t)]
    if not a:
        return wait(title, "No transaction mails yet — they appear here within a minute of the mail arriving.")
    m = month_fallback([t["date"] for t in a], f.mk)
    x = [t for t in a if t["date"].startswith(m)]
    rows, tc, td = [], 0.0, 0.0
    for d in sorted({t["date"] for t in x}, reverse=True):
        y = sorted([t for t in x if t["date"] == d], key=lambda t: str(t.get("time") or ""), reverse=True)
        cr = sum(num(t["amount"]) for t in y if t.get("dir") == "cr")
        dr = sum(num(t["amount"]) for t in y if t.get("dir") != "cr")
        tc += cr
        td += dr
        rows.append(row(dname(d), f"Cr {rs(cr)} · Dr {rs(dr)}", plural(len(y), "txn"), "",
                        [(f"{str(t.get('time') or '')[:5]} {f.tx_bank(t)} {t.get('account') or ''} · {KL.get(t.get('kind'), t.get('kind') or '')} · {str(t.get('desc') or '')[:40]}".strip(),
                          ("+" if t.get("dir") == "cr" else "−") + rs2(t["amount"])) for t in y]))
    months = []
    for q in f.months12():
        y = [t for t in a if t["date"].startswith(q)]
        if y:
            cr = sum(num(t["amount"]) for t in y if t.get("dir") == "cr")
            dr = sum(num(t["amount"]) for t in y if t.get("dir") != "cr")
            months.append((mname(q), f"Cr {rs(cr)} · Dr {rs(dr)}", ""))
    return detail(title, mname(m) + " · from bank alert mails · tap a day",
                  [("Credit", rs(tc), "money in", "pos"), ("Debit", rs(td), "money out", "neg"), ("Net", rs(tc - td), plural(len(x), "transaction"), "neg" if tc < td else "pos")],
                  rows, ("Net", rs(tc - td)), months)


def bx_follow(f):
    N = sorted(f.S.col("news"), key=lambda n: str(n.get("date") or ""), reverse=True)
    lab_ = {"action": "Needs action", "service": "Service / ticket", "info": "Information"}
    return detail("Mail follow up", "BPCL mails (not price or invoice mails) · newest first · tap a mail",
                  [("Need action · 30 days", str(len([n for n in N if n.get("tag") == "action" and str(n.get("date") or "") >= (f.sel - timedelta(days=30)).isoformat()])), "", "neg"), ("All BPCL mails", str(len(N)), "", "")],
                  [dict(row(n.get("subject") or "(no subject)", f"{dname(n.get('date') or '')} · {lab_.get(n.get('tag'), 'Information')}", "", "neg" if n.get("tag") == "action" else "",
                            [(str(n.get("snippet") or "")[:220], "")]), url=n.get("url") or "") for n in N[:150]], empty="No BPCL mails read yet.")


def bx_invoices(f):
    pu = defaultdict(list)
    for r in f.sb("purchases"):
        if r.get("inv"):
            pu[str(r["inv"]).strip()].append(r)
    out = []
    for v in f.S.col("inv"):
        no = str(v.get("no") or "").strip()
        if not v.get("date"):
            continue
        if v.get("kind") == "cancelled":
            out.append({"d": v["date"], "t": "Invoice cancelled", "ref": "see mail", "dr": None, "cr": None})
        elif v.get("kind") == "credit_note":
            out.append({"d": v["date"], "t": "Credit note", "ref": no, "dr": None, "cr": None, "pdf": True})
        elif re.match(r"^\d{8,}$", no):
            m = pu.get(no)
            out.append({"d": v["date"], "t": "BPCL invoice" + (" · " + ", ".join(sorted({p.get("item") or "" for p in m})) if m else ""), "ref": no, "dr": sum(num(p.get("a")) for p in m) if m else None, "cr": None, "pdf": not m})
    for t in f.T:
        if t.get("kind") == "purchase_bpcl":
            out.append({"d": t["date"], "t": "Paid to BPCL" if t.get("dir") != "cr" else "Refund from BPCL", "ref": str(t.get("desc") or "")[:50], "dr": None, "cr": num(t["amount"])})
    rows, tD, tC = [], 0.0, 0.0
    for m in f.months12():
        x = sorted([o for o in out if o["d"].startswith(m)], key=lambda o: o["d"], reverse=True)
        if not x:
            continue
        d = sum(o["dr"] or 0 for o in x)
        c = sum(o["cr"] or 0 for o in x)
        tD += d
        tC += c
        rows.append(row(mname(m), f"Debit {rs(d)} · Credit {rs(c)}", rs(c - d), "neg" if c < d else "pos",
                        [(f"{dname(o['d'])} · {o['t']} · {o['ref']}", ("−" + rs(o["dr"])) if o["dr"] else ("+" + rs(o["cr"])) if o["cr"] else ("in PDF" if o.get("pdf") else "—")) for o in x]))
    return detail("Invoice mail indication", "Debit = BPCL invoices (invoice mails) · Credit = payments to BPCL (bank mails) · tap a month",
                  [("Debit · 12 months", rs(tD), "BPCL invoices", "neg"), ("Credit · 12 months", rs(tC), "payments", "pos")], rows, ("Net", rs(tC - tD)),
                  note="Invoice amounts come from the station purchase with the same invoice number; others show “in PDF”.", empty="No BPCL invoice or payment mails yet.")


# ---------------- other applications
def hub_dep(f: F):
    md = set(f.mdays())
    a = sum(num(r.get("bank")) + num(r.get("vak")) for r in f.bdep() if r["d"] in md)
    o = sum(num(r.get("depositAmt")) for r in f.pba("bankDeposits") if day_of(r.get("date")) in md)
    vk = [t for t in f.T if t.get("kind") in ("deposit_vakrangee", "withdrawal") and t["date"][:7] == f.mk]
    return {"title": "Bank deposits", "boxes": [
        box("cash", "A.N PETROLEUM cash deposit check", rs(a), "This month · cash + Vakrangee vs bank mails", lambda: anp_cash(f)),
        box("cash", "A.N OIL SERVICES cash deposit check", rs(o), "This month · Petro Byte vs bank mails", lambda: os_cash(f)),
        box("upi", "Vakrangee ATM", rs(sum(num(t['amount']) for t in vk if t.get('dir') == 'cr')), f"This month · credited · withdrawn {rs(sum(num(t['amount']) for t in vk if t.get('dir') != 'cr'))}", lambda: vak(f)),
    ]}


def vak(f):
    X = [t for t in f.T if t.get("kind") in ("deposit_vakrangee", "withdrawal")]
    rows = []
    for d in sorted({t["date"] for t in X if t["date"][:7] == f.mk}, reverse=True):
        y = [t for t in X if t["date"] == d]
        cr = sum(num(t["amount"]) for t in y if t.get("dir") == "cr")
        dr = sum(num(t["amount"]) for t in y if t.get("dir") != "cr")
        rows.append(row(dname(d), f"Withdrawn {rs(dr)}", rs(cr), "", [(f"{KL.get(t.get('kind'), '')} · {str(t.get('desc') or '')[:40]}", ("+" if t.get("dir") == "cr" else "−") + rs(t["amount"])) for t in y]))
    m = [t for t in X if t["date"][:7] == f.mk]
    return detail("Vakrangee ATM", mname(f.mk) + " · cash withdrawn to load the ATM vs Vakrangee credits (bank mails)",
                  [("Withdrawn", rs(sum(num(t['amount']) for t in m if t.get('dir') != 'cr')), "self cheque / ATM", "neg"), ("Credited", rs(sum(num(t['amount']) for t in m if t.get('dir') == 'cr')), "by Vakrangee", "pos")],
                  rows, empty="No Vakrangee or withdrawal mails this month.")


def credit_page(f: F):
    O = f.S.credit.get("rows") or []
    t = sum(o["bal"] for o in O)
    return detail("Credit outstanding", "A.N OIL SERVICES · from the Credit Ledger app",
                  [("Total due", rs2(t), plural(len(O), "customer"), "neg")],
                  [row(o["c"], "Last entry " + (dname(o["last"]) if o.get("last") else "—"), rs2(o["bal"]), "neg" if o["bal"] > 0 else "pos") for o in O], ("Total", rs2(t)),
                  empty="Credit Ledger not loaded yet — sign in to the central account and press Sync.")


def staff_page(f: F):
    mk = f.mk
    R = defaultdict(lambda: {"co": "", "Shortage": 0.0, "Advance": 0.0, "Loan": 0.0})
    for r in f.sb("payments"):
        if r["d"].startswith(mk) and r.get("emp"):
            o = R[(r["emp"], "BPCL")]
            o["co"] = "BPCL"
            t = r.get("t") or ""
            k = "Shortage" if re.search("short", t, re.I) else "Advance" if re.search("advance", t, re.I) else "Loan" if re.match("loan", t, re.I) else None
            if k:
                o[k] += abs(num(r.get("a")))
    for r in f.pb_shorts():
        if r["d"].startswith(mk):
            R[(r["name"], "NAYARA")]["co"] = "NAYARA"
            R[(r["name"], "NAYARA")]["Shortage"] += r["short"]
    for r in f.pb_staff():
        if r["d"].startswith(mk) and r["emp"]:
            o = R[(r["emp"], "NAYARA")]
            o["co"] = "NAYARA"
            if re.search("advance", r["raw"], re.I):
                o["Advance"] += r["amount"]
            elif re.search("loan", r["raw"], re.I):
                o["Loan"] += r["given"]
    bal = {("BPCL", x["emp"]): x["bal"] for x in f.anp_loans()}
    bal.update({("NAYARA", x["emp"]): x["bal"] for x in f.pb_loans()})
    for (co, e), b in bal.items():
        R[(e, co)]["co"] = co
    rows = []
    for (e, co), o in sorted(R.items(), key=lambda kv: -(kv[1]["Shortage"] + kv[1]["Advance"])):
        b = bal.get((co, e), 0)
        rows.append(row(e, f"{co} · shortage {rs(o['Shortage'])} · advance {rs(o['Advance'])}", rs(b) if b else "—", "neg" if b else "",
                        [("Shortage", rs(o["Shortage"])), ("Advance", rs(o["Advance"])), ("Loan given", rs(o["Loan"])), ("Loan balance", rs(b))]))
    return detail("Staff shortage", mname(mk) + " · shortage, advance, loan given and loan balance · tap a name",
                  [("Shortage", rs(sum(o["Shortage"] for o in R.values())), "this month", "neg"), ("Loan balance", rs(sum(bal.values())), "today", "neg")], rows, empty="No staff entries this month.")


def news_page(f: F):
    N = sorted(f.S.col("news"), key=lambda n: str(n.get("date") or ""), reverse=True)
    R = sorted([r for r in f.S.col("rsp") if r.get("date")], key=lambda r: r["date"], reverse=True)
    kp = []
    if R:
        r = R[0]
        for k, n in (("ms", "Petrol"), ("hsd", "Diesel")):
            if isinstance(r.get(k), dict):
                kp.append((n + " price", f"₹{num(r[k].get('rsp')):.2f}", f"margin ₹{num(r[k].get('rsp')) - num(r[k].get('inv')) / 1000:.2f}/L", ""))
    lab_ = {"action": "Needs action", "service": "Service / ticket", "info": "Information"}
    return detail("BPCL news", "BPCL mails that need attention, newest first · today's selling price", kp,
                  [dict(row(n.get("subject") or "(no subject)", f"{dname(n.get('date') or '')} · {lab_.get(n.get('tag'), 'Information')}", "", "neg" if n.get("tag") == "action" else "",
                            [(str(n.get("snippet") or "")[:220], "")]), url=n.get("url") or "") for n in N[:100]], empty="No BPCL mails read yet.")


def search(f: F, q):
    q = q.strip().lower()
    if not q:
        return []
    out = []
    for t in f.T:
        s = " ".join(str(t.get(k) or "") for k in ("desc", "account", "kind", "date")).lower() + " " + KL.get(t.get("kind"), "").lower() + " " + str(num(t.get("amount")))
        if all(w in s for w in q.split()):
            out.append(row(f"{f.tx_bank(t)} {KL.get(t.get('kind'), '')}".strip(), f"{dname(t['date'])} · {str(t.get('desc') or '')[:50]}", ("+" if t.get("dir") == "cr" else "−") + rs2(t["amount"])))
    for x in f.anp_loans():
        if q in x["emp"].lower():
            out.append(row(x["emp"], "BPCL loan balance", rs(x["bal"]), "neg"))
    for x in f.pb_loans():
        if q in x["emp"].lower():
            out.append(row(x["emp"], "NAYARA loan balance", rs(x["bal"]), "neg"))
    for o in f.S.credit.get("rows") or []:
        if q in o["c"].lower():
            out.append(row(o["c"], "Credit outstanding · A.N OIL SERVICES", rs2(o["bal"]), "neg"))
    for v in f.S.col("inv"):
        if q in str(v.get("no") or "").lower():
            out.append(row("BPCL invoice mail", f"{dname(v.get('date') or '')} · {v.get('no')}", v.get("kind") or ""))
    return out[:120]


HUBS = {"exh": hub_exh, "anp": hub_anp, "osh": hub_osh, "ash": hub_ash, "tkh": hub_tkh, "dep": hub_dep, "pmh": hub_pmh, "btx": hub_btx}
PAGES = {"credit": credit_page, "staff": staff_page, "news": news_page}
APPS = [("ask", "Ask A.N AI", "Search all your books", "search"), ("exh", "Executive summary", "Stock, profit, loans", "home"),
        ("anp", "A.N Petroleum (BPCL)", "Shifts, commission, tanks", "pump"), ("osh", "A.N Oil Services (Nayara)", "Petro Byte · credit ledger", "store"),
        ("ash", "A.N Associates (Lubricants)", "Lube stock and profit", "oil"), ("tkh", "A.N Tanker", "Rent, expenses, profit", "rent"),
        ("dep", "Bank deposits", "Cash deposit check", "cash"), ("credit", "Credit outstanding", "Customer balances", "card"),
        ("pmh", "Pump UPI/CARD Transaction", "BPCL & Nayara UPI / card", "upi"), ("staff", "Staff shortage", "Shortage, advance, loan", "short"),
        ("news", "BPCL news", "Alerts and selling price", "news"), ("btx", "BPCL Transaction (Mail)", "Credit & debit from mail", "swap"),
        ("settings", "Settings", "Sign-in, Gmail, updates", "settings")]
