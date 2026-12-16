"""A.N AI — mobile app (Python + Flet). Applications → box pages → day / month cards. Fits every phone width."""
from __future__ import annotations

import os
import re
import threading
import time
from datetime import date, datetime

import flet as ft

try:                                     # sound for notifications (Flet audio extension)
    import flet_audio as fta
except Exception:                        # noqa: BLE001
    fta = None
try:                                     # notification permission prompt (Flutter side, safe)
    import flet_permission_handler as fph
except Exception:                        # noqa: BLE001
    fph = None

import notifier

import anai_data as A
import figures as FG

BLUE, BLUE_D = "#2563EB", "#1D4ED8"
GOOD, BAD, AMBER = "#15803D", "#DC2626", "#B45309"
ICONS = {"search": ft.Icons.SEARCH, "home": ft.Icons.DASHBOARD_OUTLINED, "pump": ft.Icons.LOCAL_GAS_STATION_OUTLINED, "store": ft.Icons.STOREFRONT_OUTLINED,
         "oil": ft.Icons.WATER_DROP_OUTLINED, "rent": ft.Icons.LOCAL_SHIPPING_OUTLINED, "cash": ft.Icons.ACCOUNT_BALANCE_OUTLINED, "card": ft.Icons.CREDIT_CARD,
         "upi": ft.Icons.PHONE_ANDROID, "short": ft.Icons.PEOPLE_OUTLINE, "news": ft.Icons.FEED_OUTLINED, "swap": ft.Icons.SWAP_HORIZ, "settings": ft.Icons.SETTINGS_OUTLINED,
         "sales": ft.Icons.LOCAL_GAS_STATION_OUTLINED, "exp": ft.Icons.RECEIPT_LONG_OUTLINED, "pl": ft.Icons.SHOW_CHART, "loan": ft.Icons.PAYMENTS_OUTLINED,
         "stock": ft.Icons.INVENTORY_2_OUTLINED, "tds": ft.Icons.DESCRIPTION_OUTLINED, "rsp": ft.Icons.SELL_OUTLINED, "purch": ft.Icons.LOCAL_SHIPPING_OUTLINED,
         "mws": ft.Icons.CALENDAR_MONTH_OUTLINED, "top": ft.Icons.STAR_OUTLINE, "gst": ft.Icons.RECEIPT_OUTLINED, "ngst": ft.Icons.RECEIPT_LONG, "fuel": ft.Icons.OIL_BARREL_OUTLINED}


def main(page: ft.Page):
    page.title = "A.N AI"
    page.padding = 0
    store = A.Store()
    dark = store.s.get("theme") == "dark"
    page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
    smooth = ft.PageTransitionsTheme(android=ft.PageTransitionTheme.CUPERTINO, ios=ft.PageTransitionTheme.CUPERTINO, linux=ft.PageTransitionTheme.CUPERTINO,
                                     windows=ft.PageTransitionTheme.CUPERTINO, macos=ft.PageTransitionTheme.CUPERTINO)
    page.theme = ft.Theme(color_scheme_seed=BLUE_D, use_material3=True, page_transitions=smooth, visual_density=ft.VisualDensity.COMFORTABLE,
                          color_scheme=ft.ColorScheme(primary=BLUE_D, on_primary="#FFFFFF", surface="#FFFFFF", surface_tint="#FFFFFF"))
    page.dark_theme = ft.Theme(color_scheme_seed="#F5B041", use_material3=True, page_transitions=smooth, color_scheme=ft.ColorScheme(primary="#F5B041", on_primary="#111111"))
    if os.getenv("ANAI_PHONE"):          # preview a phone width on a computer (testing only)
        page.window.width, page.window.height = int(os.getenv("ANAI_PHONE") or 393), 850
    st = {"busy": False, "msg": "", "notes": A.load_json("notes.json", []), "unread": 0, "update": None, "q": ""}
    DET = {}

    def C():   # colours for the current theme
        d = page.theme_mode == ft.ThemeMode.DARK
        return {"box": "#1B212B" if d else "#FFFFFF", "line": "#2B3442" if d else "#E9EEF5", "title": "#F5B041" if d else BLUE_D, "sub": "#9AA4B2" if d else "#64748B",
                "bg": "#11151C" if d else "#F6F8FB", "card": "#161B23" if d else "#FFFFFF", "soft": "#1F2632" if d else "#F3F6FC", "txt": "#E5E7EB" if d else "#0F172A",
                "chip": "#232B38" if d else "#EEF3FF", "shadow": "#00000000" if d else "#120F172A", "dark": d}

    def soft_shadow():
        return ft.BoxShadow(blur_radius=22, spread_radius=-4, color=C()["shadow"], offset=ft.Offset(0, 6))

    def card_box(content, padding=14, margin=None, **kw):     # white rounded card with a soft shadow
        c = C()
        return ft.Container(content, bgcolor=c["box"], border=ft.border.all(1, c["line"]), border_radius=20, padding=padding,
                            margin=margin if margin is not None else ft.margin.only(bottom=12), shadow=soft_shadow(), **kw)

    def T(v, size=14, color=None, weight=None, lines=None, **kw):
        return ft.Text(str(v), size=size, color=color, weight=weight, max_lines=lines, overflow=ft.TextOverflow.ELLIPSIS if lines else None, **kw)

    def tone(t):
        return GOOD if t == "pos" else BAD if t == "neg" else None

    # ------------------------------------------------------------ notifications (top-right pop-ups + bell + vibration)
    haptic = ft.HapticFeedback()
    toasts = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.END)
    page.overlay.append(haptic)
    on_phone = page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)
    ding = fta.Audio(src="ding.wav", autoplay=False, volume=1.0) if (fta and on_phone) else None   # the sound extension is built into the phone app
    if ding:
        page.overlay.append(ding)
    perm = fph.PermissionHandler() if (fph and on_phone) else None
    if perm:
        page.overlay.append(perm)

    def phone_setup():
        time.sleep(3)                      # let the first screen draw before asking
        try:
            if perm and perm.check_permission(fph.PermissionType.NOTIFICATION) != fph.PermissionStatus.GRANTED:
                perm.request_permission(fph.PermissionType.NOTIFICATION, wait_timeout=120)
        except Exception:                  # noqa: BLE001
            pass

    def phone_send(n):
        return notifier.send(n["t"], n["s"])

    def chime():
        try:
            if ding:
                ding.play()
        except Exception:
            pass
    page.overlay.append(ft.Container(toasts, top=64, right=8, width=320))

    def note_text(c, x):
        if c == "txns":
            b = "SBI" if "sbi" in str(x.get("sender") or x.get("account") or "").lower() else "CUB" if re.search("cub|cityunion", str(x.get("sender") or x.get("account") or ""), re.I) else ""
            return {"t": f"{b} {'Credit' if x.get('dir') == 'cr' else 'Debit'} {A.inr(x.get('amount'), 2)}".strip(), "s": " · ".join(v for v in [A.KL.get(x.get('kind'), ''), str(x.get('desc') or '')[:50], x.get('account') or ''] if v),
                    "k": "cr" if x.get("dir") == "cr" else "dr",
                    "say": f"{b + ' ' if b else ''}{'credit' if x.get('dir') == 'cr' else 'debit'}, {notifier.say_inr(x.get('amount'))}" + (f". {A.KL.get(x.get('kind'))}" if A.KL.get(x.get('kind')) else "")}
        if c == "data":
            return dict(x)
        if c == "inv":
            return {"t": {"credit_note": "BPCL credit note mail", "cancelled": "BPCL invoice cancelled"}.get(x.get("kind"), "BPCL invoice mail"), "s": str(x.get("no") or x.get("subject") or "")[:80], "k": "", "say": "BPCL invoice"}
        return {"t": "BPCL mail needs action" if x.get("tag") == "action" else "New BPCL mail", "s": str(x.get("subject") or "")[:90], "k": "act" if x.get("tag") == "action" else "",
                "say": ("BPCL mail needs action. " if x.get("tag") == "action" else "BPCL mail. ") + re.sub(r"[^\w\s.,&-]", " ", str(x.get("subject") or ""))[:90]}

    def toast(n):
        col = GOOD if n["k"] == "cr" else BAD if n["k"] == "dr" else AMBER if n["k"] == "act" else BLUE
        box = ft.Container(ft.Column([T(n["t"], 14, weight=ft.FontWeight.BOLD, lines=1), T(n["s"], 12, C()["sub"], lines=2)], spacing=2, tight=True),
                           bgcolor=C()["card"], border=ft.border.only(left=ft.BorderSide(4, col), top=ft.BorderSide(1, C()["line"]), right=ft.BorderSide(1, C()["line"]), bottom=ft.BorderSide(1, C()["line"])),
                           border_radius=16, padding=ft.padding.symmetric(10, 12), width=300, shadow=ft.BoxShadow(blur_radius=18, color="#330F285A", offset=ft.Offset(0, 6)),
                           on_click=lambda e: (toasts.controls.remove(box) if box in toasts.controls else None, page.go(n.get("go") or "/h/btx")))
        toasts.controls.insert(0, box)
        del toasts.controls[4:]
        page.update()

        def gone():
            time.sleep(12)
            if box in toasts.controls:
                toasts.controls.remove(box)
                page.update()
        threading.Thread(target=gone, daemon=True).start()

    def notify(new):
        if not new:
            return
        sent_phone = False
        for c, x in new[:6]:
            n = dict(note_text(c, x), at=datetime.now().isoformat())
            st["notes"].insert(0, n)
            st["unread"] += 1
            toast(n)
            sent_phone = phone_send(n) or sent_phone          # notification bar, with the phone's sound
        mails = [note_text(c, x) for c, x in new if c in ("txns", "inv", "news")]
        if mails and A.load_json("voice.json", {"on": True}).get("on", True):
            lead = "You got a mail. " if len(mails) == 1 else f"You got {len(mails)} new mails. "
            txt = lead + ". ".join(m.get("say") or m["t"] for m in mails[:3]) + (f". And {len(mails) - 3} more." if len(mails) > 3 else "")
            threading.Thread(target=notifier.speak, args=(txt,), daemon=True).start()
        if len(new) > 6:
            more = {"t": f"{len(new) - 6} more updates", "s": "Open A.N AI to see them all", "k": "", "at": datetime.now().isoformat()}
            st["notes"].insert(0, more)
            phone_send(more)
        del st["notes"][40:]
        A.save_json("notes.json", st["notes"])
        if not sent_phone:
            chime()                                            # in-app sound when the notification bar is not available
        try:
            haptic.heavy_impact()
        except Exception:
            pass
        bell_badge()

    badge = ft.Container(T("", 10, "white", ft.FontWeight.BOLD), bgcolor=BAD, border_radius=9, padding=ft.padding.symmetric(0, 5), visible=False, right=2, top=2)

    def bell_badge():
        badge.visible = st["unread"] > 0
        badge.content.value = "9+" if st["unread"] > 9 else str(st["unread"])
        page.update()

    def open_bell(e=None):
        st["unread"] = 0
        bell_badge()
        items = [ft.ListTile(title=T(n["t"], 14, weight=ft.FontWeight.W_600, lines=1), subtitle=T(n["s"] + " · " + n["at"][11:16], 12, C()["sub"], lines=2), dense=True,
                             on_click=lambda e, g=n.get("go") or "/h/btx": (page.close(sheet), page.go(g))) for n in st["notes"]]
        sheet = ft.BottomSheet(ft.Container(ft.Column([ft.Row([T("Notifications", 17, weight=ft.FontWeight.BOLD), T("mail every minute · data every 10 minutes", 12, C()["sub"])], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)]
                                                      + (items or [T("No new mail transactions yet.", 13, C()["sub"])]), scroll=ft.ScrollMode.AUTO, tight=True), padding=16, height=480))
        page.open(sheet)

    # ------------------------------------------------------------ app bar
    def appbar(title):
        bell = ft.Stack([ft.IconButton(ft.Icons.NOTIFICATIONS_OUTLINED, on_click=open_bell, tooltip="Notifications"), badge], width=48, height=48)
        logo = ft.Container(T("A.N", 12, "white", ft.FontWeight.BOLD), gradient=ft.LinearGradient(colors=[BLUE, BLUE_D]), border_radius=12, width=34, height=34, alignment=ft.alignment.center,
                            on_click=lambda e: page.go("/"))
        return ft.AppBar(title=ft.Row([logo, T(title, 17, weight=ft.FontWeight.BOLD, lines=1, expand=True)], spacing=10, tight=True), title_spacing=8, center_title=False, toolbar_height=60, elevation=0, surface_tint_color=ft.Colors.TRANSPARENT,
                         bgcolor=("#161B23" if C()["dark"] else "#FFFFFF"), shadow_color="#14000000", actions=[ft.IconButton(ft.Icons.DARK_MODE_OUTLINED if page.theme_mode != ft.ThemeMode.DARK else ft.Icons.LIGHT_MODE_OUTLINED, on_click=flip_theme, tooltip="Day / night"),
                                                       bell, ft.Container(ft.FilledButton("Sync", on_click=lambda e: run_sync(), height=36, style=ft.ButtonStyle(padding=ft.padding.symmetric(0, 16), shape=ft.RoundedRectangleBorder(radius=18), bgcolor=BLUE_D)), padding=ft.padding.only(right=8))])

    def flip_theme(e):
        page.theme_mode = ft.ThemeMode.LIGHT if page.theme_mode == ft.ThemeMode.DARK else ft.ThemeMode.DARK
        store.s["theme"] = "dark" if page.theme_mode == ft.ThemeMode.DARK else "light"
        store.save_settings()
        route_change(None)

    progress = ft.ProgressBar(visible=False, height=3)
    status = T("", 12, None, lines=1)

    def view(route, title, controls, back=True):
        c = C()
        grad = None if c["dark"] else ft.BoxDecoration(gradient=ft.LinearGradient(begin=ft.alignment.top_center, end=ft.alignment.bottom_center, colors=["#EEF3FB", "#F6F8FB", "#FBFCFE"]))
        v = ft.View(route, [progress, ft.Container(status, padding=ft.padding.only(14, 4, 14, 0), visible=bool(st["msg"]))] + controls, appbar=appbar(title),
                    scroll=ft.ScrollMode.AUTO, padding=ft.padding.only(14, 0, 14, 28), bgcolor=c["bg"], decoration=grad)
        status.value = st["msg"]
        return v

    def heading(t, sub=""):
        return ft.Container(ft.Column([T(t, 23, weight=ft.FontWeight.W_800), T(sub, 12.5, C()["sub"])] if sub else [T(t, 23, weight=ft.FontWeight.W_800)], spacing=2, tight=True),
                            padding=ft.padding.only(4, 14, 4, 12))

    def banner_update():
        u = st.get("update")
        if not u:
            return []
        return [ft.Container(ft.Row([ft.Icon(ft.Icons.SYSTEM_UPDATE, color=BLUE), T(f"New version {u['version']} is ready", 13.5, weight=ft.FontWeight.W_600, expand=True, lines=2),
                                     ft.FilledButton("Update", on_click=lambda e: page.launch_url(u["url"]))], spacing=10),
                             bgcolor=C()["box"], border=ft.border.all(1, C()["line"]), border_radius=20, padding=14, margin=ft.margin.only(bottom=12), shadow=soft_shadow())]

    def signin_hint():
        if store.signed_in:
            return []
        return [ft.Container(ft.Column([T("Sign in to see your figures", 15, weight=ft.FontWeight.BOLD), T("Use the same central account as the A.N AI web version. The database keys are read after sign-in, so none are stored inside this app.", 12.5, C()["sub"]),
                                        ft.FilledButton("Open Settings", on_click=lambda e: page.go("/settings"))], spacing=8, tight=True),
                             bgcolor=C()["box"], border=ft.border.all(1, C()["line"]), border_radius=20, padding=16, margin=ft.margin.only(bottom=12), shadow=soft_shadow())]

    # ------------------------------------------------------------ tiles and boxes
    def tile(icon, title, sub, route, value=None, tone_=""):
        c = C()
        body = [ft.Container(ft.Icon(ICONS.get(icon, ft.Icons.APPS), color=c["title"], size=20), bgcolor=c["chip"], border_radius=12, width=38, height=38, alignment=ft.alignment.center),
                T(title, 13.5, c["title"], ft.FontWeight.BOLD, lines=2)]
        if value is not None:
            body.append(T(value, 19, tone(tone_), ft.FontWeight.W_800, lines=2))
        body.append(T(sub, 11.5, c["sub"], lines=3))
        box = ft.Container(ft.Column(body, spacing=6, tight=True), col={"xs": 6, "sm": 4, "md": 3}, bgcolor=c["box"], border=ft.border.all(1, c["line"]), border_radius=20,
                           padding=14, ink=True, shadow=soft_shadow(), scale=1, animate_scale=ft.Animation(140, ft.AnimationCurve.EASE_OUT))

        def press(e):
            box.scale = 0.96
            box.update()
            time.sleep(0.09)
            box.scale = 1
            box.update()
            page.go(route)
        box.on_click = press
        return box

    def apps_view():
        q = st["q"].strip().lower()
        tiles = [tile(ic, n, d, "/ask" if k == "ask" else "/settings" if k == "settings" else ("/p/" + k if k in FG.PAGES else "/h/" + k))
                 for k, n, d, ic in FG.APPS if not q or q in (n + " " + d).lower()]
        search = ft.TextField(value=st["q"], hint_text="Search applications", prefix_icon=ft.Icons.SEARCH, border_radius=18, dense=True, filled=True, bgcolor=C()["box"], border_color=C()["line"], on_change=lambda e: (st.__setitem__("q", e.control.value), route_change(None)))
        return view("/", "A.N AI", banner_update() + signin_hint() + [heading("Applications"), search, ft.Container(height=8), ft.ResponsiveRow(tiles, spacing=12, run_spacing=12)], back=False)

    def hub_view(key):
        f = FG.F(store, date.today())
        h = FG.HUBS[key](f)
        tiles = []
        for i, b in enumerate(h["boxes"]):
            r = f"/d/{key}/{i}"
            DET[r] = b["open"]
            tiles.append(tile(b["k"], b["title"], b["sub"], r, b["value"], "neg" if str(b["value"]).startswith("−") else ""))
        return view("/h/" + key, h["title"], [heading(h["title"], date.today().strftime("%A, %d %B")), ft.ResponsiveRow(tiles, spacing=12, run_spacing=12)] + errs_for(key))

    def errs_for(key):
        need = {"anp": ["station"], "osh": ["petro"], "ash": ["central"], "tkh": ["petro"], "pmh": ["station", "petro", "central"], "btx": ["central", "gmail"], "exh": ["station", "petro"], "dep": ["station", "petro"]}.get(key, [])
        out = []
        for n in need:
            e = store.errors.get(n)
            if e:
                out.append(ft.Container(T(("No internet — showing the last saved figures" if e == "offline" else e), 12.5, AMBER), padding=ft.padding.only(4, 12, 4, 0)))
        return out

    def detail_view(route, d):
        c = C()
        ctrls = [heading(d["title"], d.get("sub") or "")]
        if d["kpis"]:
            n = len(d["kpis"])
            ctrls.append(ft.ResponsiveRow([ft.Container(ft.Column([T(k[0], 11.5, c["sub"], lines=1), T(k[1], 14.5, tone(k[3] if len(k) > 3 else ""), ft.FontWeight.W_800, lines=2),
                                                                   T(k[2], 10.5, c["sub"], lines=1)], spacing=1, tight=True),
                                                         col={"xs": 4 if n == 3 else 6, "sm": 4}, bgcolor=c["box"], border=ft.border.all(1, c["line"]), border_radius=16, padding=10, shadow=soft_shadow()) for k in d["kpis"]], spacing=10, run_spacing=10))
            ctrls.append(ft.Container(height=6))
        rows = d["rows"]
        if not rows:
            ctrls.append(card_box(T(d.get("empty") or "No entries", 13.5, c["sub"])))
        for r in rows:
            amt = T(r["a"], 14, tone(r["tone"]), ft.FontWeight.W_800, lines=1, text_align=ft.TextAlign.RIGHT)
            title = ft.Column([T(r["t"], 14, weight=ft.FontWeight.BOLD, lines=2), T(r["s"], 11.5, c["sub"], lines=3)] if r["s"] else [T(r["t"], 14, weight=ft.FontWeight.BOLD, lines=2)], spacing=2, tight=True)
            kv = [ft.Container(ft.Row([T(k, 13, expand=True, lines=4), T(v, 13, weight=ft.FontWeight.W_600)] if v else [T(k, 13, expand=True)], vertical_alignment=ft.CrossAxisAlignment.START),
                               padding=ft.padding.symmetric(6, 0), border=ft.border.only(bottom=ft.BorderSide(1, c["line"]))) for k, v in r["kv"]]
            if r.get("url"):
                kv.append(ft.TextButton("Open in Gmail", icon=ft.Icons.OPEN_IN_NEW, on_click=lambda e, u=r["url"]: page.launch_url(u)))
            if kv:
                ctrls.append(ft.Container(ft.ExpansionTile(title=title, trailing=ft.Row([amt, ft.Icon(ft.Icons.EXPAND_MORE, size=18, color=c["sub"])], tight=True, spacing=2), controls=[ft.Container(ft.Column(kv, spacing=0, tight=True), bgcolor=c["soft"], padding=ft.padding.symmetric(4, 14))],
                                                           tile_padding=ft.padding.symmetric(2, 12), shape=ft.RoundedRectangleBorder(radius=18), collapsed_shape=ft.RoundedRectangleBorder(radius=18),
                                                           maintain_state=False), bgcolor=c["box"], border=ft.border.all(1, c["line"]), border_radius=18, margin=ft.margin.only(bottom=10), shadow=soft_shadow()))
            else:
                ctrls.append(card_box(ft.Row([ft.Container(title, expand=True), amt], vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=ft.padding.symmetric(12, 14), margin=ft.margin.only(bottom=10)))
        if d.get("total"):
            ctrls.append(ft.Container(ft.Row([T(d["total"][0], 14, weight=ft.FontWeight.BOLD, expand=True, lines=1), T(d["total"][1], 14, weight=ft.FontWeight.W_800)]),
                                      bgcolor=c["chip"], border_radius=16, padding=14))
        if d.get("months"):
            ctrls.append(ft.Container(T("Month-wise total", 13, c["sub"], ft.FontWeight.BOLD), padding=ft.padding.only(2, 14, 2, 4)))
            for m in d["months"]:
                ctrls.append(ft.Container(ft.Row([T(m[0], 13, expand=True), T(m[1], 13, tone(m[2] if len(m) > 2 else ""), ft.FontWeight.W_600)]), padding=ft.padding.symmetric(7, 4),
                                          border=ft.border.only(bottom=ft.BorderSide(1, c["line"]))))
        if d.get("note"):
            ctrls.append(ft.Container(T(d["note"], 12, c["sub"]), padding=ft.padding.only(2, 12, 2, 0)))
        return view(route, d["title"].split(" · ")[0], ctrls)

    def ask_view():
        f = FG.F(store, date.today())
        res = ft.Column(spacing=0)

        def go(e=None):
            rows = FG.search(f, qf.value or "")
            res.controls = [ft.Container(ft.Row([ft.Column([T(r["t"], 14, weight=ft.FontWeight.BOLD, lines=2), T(r["s"], 11.5, C()["sub"], lines=2)], spacing=2, expand=True, tight=True),
                                                 T(r["a"], 14, tone(r["tone"]), ft.FontWeight.W_800)]), bgcolor=C()["box"], border=ft.border.all(1, C()["line"]), border_radius=18, padding=14, margin=ft.margin.only(bottom=10), shadow=soft_shadow())
                            for r in rows] or [T("Nothing found. Try a name, an amount, a bank, an invoice number…", 13, C()["sub"])]
            page.update()
        qf = ft.TextField(hint_text="Name, amount, bank, invoice…", prefix_icon=ft.Icons.SEARCH, border_radius=18, autofocus=True, on_submit=go, dense=True, filled=True, bgcolor=C()["box"], border_color=C()["line"])
        return view("/ask", "Ask A.N AI", [heading("Ask A.N AI", "Search bank mails, staff loans, credit customers and invoices"), qf, ft.Container(height=8), res])

    def settings_view():
        c = C()
        em = ft.TextField(border_radius=16, label="Central account email", value=store.s.get("central_email") or "", keyboard_type=ft.KeyboardType.EMAIL, dense=True)
        pw = ft.TextField(border_radius=16, label="Password", password=True, can_reveal_password=True, dense=True)
        gu = ft.TextField(border_radius=16, label="Gmail address (optional)", value=store.s.get("gmail_user") or "", dense=True)
        gp = ft.TextField(border_radius=16, label="Gmail App Password (optional)", value=store.s.get("gmail_pass") or "", password=True, can_reveal_password=True, dense=True)
        msg = T("", 13)

        def sign(e):
            msg.value, msg.color = "Signing in…", None
            page.update()
            try:
                store.sign_in(em.value, pw.value)
                pw.value = ""
                msg.value, msg.color = "Signed in ✓ — loading your figures…", GOOD
                page.update()
                run_sync()
            except Exception as ex:  # noqa: BLE001
                msg.value, msg.color = str(ex), BAD
            page.update()

        def save_gmail(e):
            store.s["gmail_user"], store.s["gmail_pass"] = gu.value.strip(), gp.value.strip()
            store.save_settings()
            msg.value, msg.color = "Gmail saved ✓ — checked every minute", GOOD
            page.update()

        def check(e):
            msg.value = "Checking for updates…"
            page.update()
            try:
                u = A.check_update()
            except Exception:
                u = None
            st["update"] = u
            msg.value = f"Version {u['version']} is ready — tap Update" if u else f"A.N AI {A.APP_VERSION} is up to date"
            route_change(None)

        def srcline(name, label, at):
            e = store.errors.get(name)
            return ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE if not e and at else ft.Icons.ERROR_OUTLINE if e else ft.Icons.RADIO_BUTTON_UNCHECKED, color=GOOD if not e and at else AMBER, size=18),
                           T(label, 13, expand=True, lines=1), T(("offline" if e == "offline" else "problem") if e else (at[5:16].replace("T", " ") if at else "not loaded"), 12, c["sub"])], spacing=8)

        card = lambda *xs: card_box(ft.Column(list(xs), spacing=10, tight=True), padding=16)
        acct = [T(f"Signed in as {store.s.get('central_email')}", 13.5, GOOD), ft.OutlinedButton("Sign out", on_click=lambda e: (store.sign_out(), route_change(None)))] if store.signed_in else [em, pw, ft.FilledButton("Sign in", on_click=sign)]
        return view("/settings", "Settings", [heading("Settings", f"A.N AI mobile {A.APP_VERSION}"), msg,
                    card(T("Central account", 15, weight=ft.FontWeight.BOLD), T("Same sign-in as the A.N AI web version (AN CENTRAL ONE). Your password is not kept on the phone.", 12, c["sub"]), *acct),
                    card(T("Data sources", 15, weight=ft.FontWeight.BOLD), srcline("central", "Desktop data (mail, lube books)", store.app.get("at", "")), srcline("station", "A.N PETROLEUM station app", store.st.get("at", "")),
                         srcline("petro", "Petro Byte (A.N OIL SERVICES)", (store.cache.get("petro") or {}).get("at", "")), srcline("credit", "Credit Ledger", store.credit.get("at", "")),
                         *[T(f"{k}: {v}", 11.5, AMBER) for k, v in store.errors.items() if v != "offline"]),
                    card(T("Gmail every minute", 15, weight=ft.FontWeight.BOLD), T("Optional. With a Google App Password the phone reads SBI / CUB alerts and BPCL mails itself, even when the PC is off. Without it the phone uses what the desktop app has read.", 12, c["sub"]), gu, gp,
                         ft.OutlinedButton("Save Gmail", on_click=save_gmail)),
                    card(T("Notifications", 15, weight=ft.FontWeight.BOLD),
                         T("Phone notifications are on." if notifier.available() else "Phone notifications are off on this phone — the app plays its own chime instead.", 12, c["sub"]),
                         ft.Switch(label="Read new mails aloud (while A.N AI is open)", value=A.load_json("voice.json", {"on": True}).get("on", True),
                                   on_change=lambda e: A.save_json("voice.json", {"on": bool(e.control.value)})),
                         ft.Row([ft.OutlinedButton("Test voice", on_click=lambda e: threading.Thread(target=notifier.speak, args=("You got a mail. SBI credit, " + notifier.say_inr(125000) + ". Settlement, Paytm.",), daemon=True).start()),
                                 ft.OutlinedButton("Test notification", on_click=lambda e: notify([("data", {"t": "A.N AI test", "s": "Notifications are working", "k": ""})])),
                                 ft.TextButton("Try phone notifications again", on_click=lambda e: (notifier.reset(), route_change(None)))], wrap=True)),
                    card(T("Updates", 15, weight=ft.FontWeight.BOLD), T("The app checks for a new version when it opens and every 6 hours.", 12, c["sub"]), ft.OutlinedButton("Check for updates", on_click=check))])

    # ------------------------------------------------------------ routing
    def build(route):
        if route.startswith("/h/") and route[3:] in FG.HUBS:
            return hub_view(route[3:])
        if route.startswith("/d/"):
            fn = DET.get(route)
            if not fn:
                hub_view(route.split("/")[2])
                fn = DET.get(route)
            return detail_view(route, fn() if fn else FG.wait("Not found", "Go back and open the box again."))
        if route.startswith("/p/") and route[3:] in FG.PAGES:
            return detail_view(route, FG.PAGES[route[3:]](FG.F(store, date.today())))
        if route == "/ask":
            return ask_view()
        if route == "/settings":
            return settings_view()
        return apps_view()

    def stack_for(route):
        parts = ["/"]
        if route.startswith("/d/"):
            parts.append("/h/" + route.split("/")[2])
        if route != "/":
            parts.append(route)
        return parts

    gen = {"n": 0}

    def route_change(e):
        r = page.route or "/"
        try:
            want = stack_for(r)
            if e is None and page.views and [v.route for v in page.views] == want:
                gen["n"] += 1              # data / theme changed → rebuild only the page on screen; pages behind it when you go back
                v = build(want[-1])
                v._gen = gen["n"]
                page.views[-1] = v
                page.update()
                return
            keep = 0
            for v, p in zip(page.views, want):
                if v.route == p and getattr(v, "_gen", -1) == gen["n"]:
                    keep += 1
                else:
                    break
            if keep == len(want) == len(page.views):
                keep -= 1                  # same page asked again → refresh it
            del page.views[keep:]
            for p in want[keep:]:
                v = build(p)
                v._gen = gen["n"]
                page.views.append(v)
        except Exception as ex:  # noqa: BLE001 — never leave a blank screen
            page.views.clear()
            page.views.append(view(r, "A.N AI", [heading("Something went wrong"), T(str(ex)[:300], 13, BAD), ft.FilledButton("Back to Applications", on_click=lambda e: page.go("/"))]))
        page.update()

    def view_pop(e):
        if len(page.views) > 1:
            page.views.pop()
            page.go(page.views[-1].route)

    page.on_route_change = route_change
    page.on_view_pop = view_pop

    # ------------------------------------------------------------ syncing, every-minute mail check, update check
    def set_busy(on, msg=""):
        st["busy"], st["msg"] = on, msg
        progress.visible = on
        status.value = msg
        if status.parent:
            status.parent.visible = bool(msg)
        page.update()

    def run_sync(quiet=False):
        if st["busy"]:
            return

        def job():
            before = store.snapshot()
            if not quiet:
                set_busy(True, "Syncing…")
            last = {"t": 0.0}

            def arrived(name):                     # redraw as soon as a source arrives (at most twice a second), never while typing
                if time.time() - last["t"] > 0.5 and (page.route or "/") not in ("/settings", "/ask"):
                    last["t"] = time.time()
                    route_change(None)
            try:
                store.sync_all(lambda t: set_busy(True, t), arrived)
            finally:
                bad = [k for k, v in store.errors.items() if v and v != "offline"]
                off = [k for k, v in store.errors.items() if v == "offline"]
                set_busy(False, ("No internet — showing the last saved figures" if off else "") or (("Some sources had a problem — see Settings") if bad else ""))
                try:
                    notify([("data", x) for x in store.changes(before, store.snapshot())])
                except Exception:
                    pass
                route_change(None)
        threading.Thread(target=job, daemon=True).start()

    def minute_loop():
        time.sleep(20)
        while True:
            try:
                if not st["busy"]:
                    new = store.quick_mail()
                    if new:
                        notify(new)
                        if (page.route or "/").startswith(("/h/btx", "/d/btx", "/h/pmh", "/p/news")):
                            route_change(None)
            except Exception:
                pass
            time.sleep(60)

    def data_loop():                      # station, Petro Byte and Credit Ledger every 10 minutes while the app is open
        while True:
            time.sleep(600)
            try:
                if store.signed_in and not st["busy"]:
                    run_sync(quiet=True)
            except Exception:
                pass

    def update_loop():
        while True:
            try:
                u = A.check_update()
                if u and (not st["update"] or st["update"]["version"] != u["version"]):
                    st["update"] = u
                    if (page.route or "/") == "/":
                        route_change(None)
            except Exception:
                pass
            time.sleep(6 * 3600)

    page.go(os.getenv("ANAI_ROUTE") or page.route or "/")
    route_change(None)
    if store.signed_in:
        run_sync()
    threading.Thread(target=phone_setup, daemon=True).start()
    threading.Thread(target=minute_loop, daemon=True).start()
    threading.Thread(target=data_loop, daemon=True).start()
    threading.Thread(target=update_loop, daemon=True).start()

    def selftest():                       # emulator test only (not in the real app)
        time.sleep(60)
        notify([("txns", {"dir": "cr", "amount": 125000, "kind": "settle_paytm", "desc": "NEFT PAYTM", "account": "SBI ..0158", "sender": "cbsalerts.sbi"})])
        time.sleep(8)
        notify([("data", {"t": "A.N PETROLEUM · 2 new entries", "s": "sales today", "k": ""})])
    threading.Thread(target=selftest, daemon=True).start()


if __name__ == "__main__":
    ft.app(target=main, assets_dir="assets")
