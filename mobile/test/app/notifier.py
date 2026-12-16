"""Android notification bar for A.N AI, using only standard Android classes (no callbacks into Python).

Crash guard: a marker file is written before every native call and removed after it. If the app dies
inside a native call, the marker is still there on the next start, and phone notifications switch off
for good (the app then uses its in-app chime) so the app can never crash-loop.
"""
from __future__ import annotations

import os
import threading

_lock = threading.Lock()
_state = {"ok": None, "chan": False, "n": 0}


def _dir():
    d = os.getenv("FLET_APP_STORAGE_DATA") or os.path.join(os.path.expanduser("~"), ".anai-mobile")
    os.makedirs(d, exist_ok=True)
    return d


GUARD = lambda: os.path.join(_dir(), "native_call.marker")      # noqa: E731
DEAD = lambda: os.path.join(_dir(), "native_off.marker")        # noqa: E731


def available() -> bool:
    """True when the Android notification bar can be used on this phone."""
    if _state["ok"] is not None:
        return _state["ok"]
    ok = bool(os.getenv("MAIN_ACTIVITY_HOST_CLASS_NAME"))
    try:
        if os.path.exists(GUARD()):          # last run died inside a native call → never try again
            os.replace(GUARD(), DEAD())
        if os.path.exists(DEAD()):
            ok = False
    except Exception:                        # noqa: BLE001
        ok = False
    _state["ok"] = ok
    return ok


def reset():
    """Settings → 'Try phone notifications again'."""
    for p in (GUARD(), DEAD()):
        try:
            os.remove(p)
        except Exception:                    # noqa: BLE001
            pass
    _state.update(ok=None, chan=False)


def _guarded(fn):
    with _lock:
        open(GUARD(), "w").close()
        try:
            return fn()
        finally:
            try:
                os.remove(GUARD())
            except Exception:                # noqa: BLE001
                pass


def _send(title: str, text: str):
    from jnius import autoclass, cast
    act = autoclass(os.environ["MAIN_ACTIVITY_HOST_CLASS_NAME"]).mActivity
    if act is None:
        raise RuntimeError("no activity")
    ctx = act.getApplicationContext()
    String = autoclass("java.lang.String")
    cs = lambda s: cast("java.lang.CharSequence", String(s))      # noqa: E731
    Context = autoclass("android.content.Context")
    Ver = autoclass("android.os.Build$VERSION")
    NB = autoclass("android.app.Notification$Builder")
    nm = cast("android.app.NotificationManager", ctx.getSystemService(Context.NOTIFICATION_SERVICE))
    if Ver.SDK_INT >= 26 and not _state["chan"]:
        NC = autoclass("android.app.NotificationChannel")
        NMc = autoclass("android.app.NotificationManager")
        ch = NC(String("an_ai_updates"), cs("A.N AI updates"), NMc.IMPORTANCE_HIGH)
        ch.setDescription(String("New bank, BPCL and business data"))
        ch.enableVibration(True)
        nm.createNotificationChannel(ch)
        _state["chan"] = True
    if Ver.SDK_INT >= 33 and ctx.checkSelfPermission(String("android.permission.POST_NOTIFICATIONS")) != 0:
        return False                         # user has not allowed notifications
    b = NB(ctx, String("an_ai_updates")) if Ver.SDK_INT >= 26 else NB(ctx)
    b.setSmallIcon(ctx.getApplicationInfo().icon)
    b.setContentTitle(cs(title))
    b.setContentText(cs(text))
    b.setStyle(autoclass("android.app.Notification$BigTextStyle")().bigText(cs(text)))
    b.setAutoCancel(True)
    if Ver.SDK_INT < 26:
        b.setDefaults(-1)                    # sound + vibration on old phones
    intent = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName())
    if intent is not None:
        PI = autoclass("android.app.PendingIntent")
        b.setContentIntent(PI.getActivity(ctx, 0, intent, PI.FLAG_IMMUTABLE | PI.FLAG_UPDATE_CURRENT))
    _state["n"] = (_state["n"] + 1) % 1000
    nm.notify(4100 + _state["n"], b.build())
    return True


def send(title: str, text: str) -> bool:
    """Show one notification in the phone's notification bar (with the phone's sound). Never raises."""
    if not available():
        return False
    try:
        return bool(_guarded(lambda: _send(str(title)[:60], str(text)[:180] or " ")))
    except Exception:                        # noqa: BLE001 — Java error: keep the app running, use the chime
        return False


# ---- voice: read alerts aloud with Android's own Text-to-Speech (only while A.N AI is open) ----
_tts = {"obj": None, "at": 0.0}


def _tts_get():
    from jnius import autoclass
    if _tts["obj"] is None:
        act = autoclass(os.environ["MAIN_ACTIVITY_HOST_CLASS_NAME"]).mActivity
        TTS = autoclass("android.speech.tts.TextToSpeech")
        _tts["obj"] = TTS(act.getApplicationContext(), None)       # no listener: nothing calls back into Python
        import time as _t
        _tts["at"] = _t.time()
    return _tts["obj"]


def _speak(text):
    import time as _t
    from jnius import autoclass, cast
    t = _tts_get()
    String = autoclass("java.lang.String")
    Locale = autoclass("java.util.Locale")
    for _ in range(8):                                           # the engine needs a moment to start the first time
        if t.setLanguage(Locale(String("en"), String("IN"))) >= 0:
            break
        if t.setLanguage(Locale.ENGLISH) >= 0:
            break
        _t.sleep(0.6)
    t.setSpeechRate(0.95)
    r = t.speak(cast("java.lang.CharSequence", String(text)), 1, None, String("an_ai_%d" % int(_t.time())))   # 1 = QUEUE_ADD
    return r == 0


def speak(text: str) -> bool:
    """Read text aloud. Never raises; returns False where voice is not available."""
    if not text or not available():
        return False
    try:
        return bool(_guarded(lambda: _speak(str(text)[:400])))
    except Exception:                        # noqa: BLE001
        return False


def say_inr(a) -> str:
    try:
        n = int(round(abs(float(a or 0))))
    except Exception:                        # noqa: BLE001
        n = 0
    if not n:
        return "zero rupees"
    cr, n = divmod(n, 10_000_000)
    l, n = divmod(n, 100_000)
    t, n = divmod(n, 1000)
    parts = [f"{cr} crore" if cr else "", f"{l} lakh" if l else "", f"{t} thousand" if t else "", str(n) if n else ""]
    return " ".join(p for p in parts if p) + " rupees"
