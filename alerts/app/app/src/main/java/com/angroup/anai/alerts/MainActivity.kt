package com.angroup.anai.alerts

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : Activity() {
    private lateinit var s: Store
    private lateinit var root: LinearLayout
    private val navy = Color.parseColor("#0B3B8C"); private val sub = Color.parseColor("#64748B"); private val line = Color.parseColor("#E5E7EB")

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        s = Store(this)
        Notify.channel(this)
        Checker.schedule(this)
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 7)
        val sv = ScrollView(this).apply { setBackgroundColor(Color.parseColor("#F4F5FB")); isFillViewport = true }
        root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(20), dp(16), dp(40)) }
        sv.addView(root); setContentView(sv)
        draw()
    }

    override fun onResume() { super.onResume(); if (::root.isInitialized) draw() }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun tv(t: String, size: Float = 14f, color: Int = Color.parseColor("#0F172A"), bold: Boolean = false) = TextView(this).apply {
        text = t; textSize = size; setTextColor(color); if (bold) typeface = Typeface.DEFAULT_BOLD; setPadding(0, dp(2), 0, dp(2)) }
    private fun card(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(14), dp(12), dp(14), dp(12))
        background = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = dp(16).toFloat(); setStroke(dp(1), line) }
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(12) }
    }
    private fun btn(t: String, primary: Boolean = false, f: () -> Unit) = Button(this).apply {
        text = t; isAllCaps = false; textSize = 14f; setTextColor(if (primary) Color.WHITE else navy)
        background = GradientDrawable().apply { setColor(if (primary) navy else Color.parseColor("#EEF2FF")); cornerRadius = dp(12).toFloat() }
        setOnClickListener { f() }
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { rightMargin = dp(8); topMargin = dp(6) }
    }
    private fun input(hint: String, value: String = "", pass: Boolean = false) = EditText(this).apply {
        this.hint = hint; setText(value); textSize = 14f; setSingleLine()
        inputType = if (pass) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
    }
    private fun row(vararg v: View) = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; v.forEach { addView(it) } }
    private fun bg(work: () -> String, done: (String) -> Unit) = Thread { val r = try { work() } catch (e: Exception) { "✗ " + (e.message ?: e.javaClass.simpleName) }; runOnUiThread { done(r) } }.start()

    private fun draw() {
        root.removeAllViews()
        root.addView(tv("A.N AI Alerts", 24f, navy, true))
        root.addView(tv("Bank credits, invoices, credit ledger and station entries — checked in the background, even when this app is closed.", 13f, sub))

        // ---- status
        val c0 = card(); root.addView(c0)
        val last = s.get("last_check").toLongOrNull()
        c0.addView(tv(if (last != null) "Last check: " + SimpleDateFormat("d MMM, h:mm a", Locale("en", "IN")).format(Date(last)) else "Not checked yet", 15f, bold = true))
        c0.addView(tv("Checks about every ${s.everyMin} minutes in the background (Android picks the exact moment).", 12.5f, sub))
        val errs = s.get("last_errors"); if (errs.isNotBlank()) c0.addView(tv("⚠ $errs", 12.5f, Color.parseColor("#B45309")))
        val pm = getSystemService(PowerManager::class.java)
        val unrestricted = pm.isIgnoringBatteryOptimizations(packageName)
        c0.addView(row(btn("Check now", true) {
            Toast.makeText(this, "Checking…", Toast.LENGTH_SHORT).show()
            bg({ val l = Checker.runAll(applicationContext); if (l.isEmpty()) "No new alerts" else "${l.size} new alert(s)" }) { Toast.makeText(this, it, Toast.LENGTH_LONG).show(); draw() }
        }, btn(if (unrestricted) "Battery: allowed ✓" else "Allow in background") {
            if (!unrestricted) try { startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName"))) } catch (e: Exception) { startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        }))
        if (!unrestricted) c0.addView(tv("Tip: tap “Allow in background” so phones like Xiaomi, Vivo, Oppo and Samsung don't stop the checks. Battery use stays small: one short check every ${s.everyMin} minutes.", 12f, sub))

        // ---- recent alerts
        val c1 = card(); root.addView(c1)
        c1.addView(tv("Recent alerts", 16f, bold = true))
        val al = s.alerts()
        if (al.isEmpty()) c1.addView(tv("Nothing yet. The first check only remembers what is already there; new items are announced from the next check.", 12.5f, sub))
        val fmt = SimpleDateFormat("d MMM h:mm a", Locale("en", "IN"))
        al.take(40).forEach { a ->
            c1.addView(tv(a.optString("t"), 14f, bold = true))
            c1.addView(tv(listOf(a.optString("s"), fmt.format(Date(a.optLong("at")))).filter { it.isNotBlank() }.joinToString(" · "), 12f, sub))
        }

        // ---- central account
        val c2 = card(); root.addView(c2)
        c2.addView(tv("Central account", 16f, bold = true))
        if (s.centralRt.isNotEmpty()) {
            c2.addView(tv("Signed in as ${s.centralEmail} ✓", 13f, Color.parseColor("#15803D")))
            c2.addView(tv("Watches the Credit Ledger and the A.N PETROLEUM station app.", 12f, sub))
            c2.addView(row(btn("Sign out") { s.centralRt = ""; s.keysJson = "{}"; draw() }))
        } else {
            c2.addView(tv("Sign in with the same central account as the A.N AI web version (naushadmarine@gmail.com). Database keys are read after sign-in — none are inside the app.", 12f, sub))
            val em = input("Email", s.centralEmail.ifBlank { "naushadmarine@gmail.com" }); val pw = input("Password", pass = true)
            c2.addView(em); c2.addView(pw)
            val msg = tv("", 12.5f, sub)
            c2.addView(row(btn("Sign in", true) { msg.text = "Signing in…"; bg({ Net.centralSignIn(s, em.text.toString(), pw.text.toString()); "ok" }) { if (it == "ok") draw() else msg.text = it } }))
            c2.addView(msg)
        }

        // ---- mailboxes
        val c3 = card(); root.addView(c3)
        c3.addView(tv("Mailboxes (Gmail / Yahoo)", 16f, bold = true))
        c3.addView(tv("Each needs its own App Password (Gmail: Google Account → Security → App passwords. Yahoo: Account Security → Create app password). Stored encrypted on this phone.", 12f, sub))
        s.boxes().forEach { b ->
            val st = tv("", 12f, sub)
            c3.addView(tv("${b.company.ifBlank { "—" }} · ${b.user}${if (b.yahoo) " (Yahoo)" else ""}", 14f, bold = true))
            c3.addView(row(btn("Test") { st.text = "Connecting…"; bg({ Checks.testBox(b) }) { st.text = it } },
                btn("Remove") { s.saveBoxes(s.boxes().filter { it.id != b.id }); s.put("uid_${b.id}", ""); draw() }))
            c3.addView(st)
        }
        val co = input("Company name (e.g. A.N OIL SERVICES)"); val us = input("Mail address"); val ap = input("App Password (16 letters)", pass = true)
        co.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS
        c3.addView(co); c3.addView(us); c3.addView(ap)
        val am = tv("", 12.5f, sub)
        c3.addView(row(btn("+ Add mailbox", true) {
            val u = us.text.toString().trim(); val p = ap.text.toString().replace(" ", "")
            if (!Regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$").matches(u) || p.length < 8) { am.text = "Type the mail address and its App Password"; return@btn }
            val box = Store.Box("m" + System.currentTimeMillis().toString(36), co.text.toString().trim(), u, p)
            am.text = "Connecting…"
            bg({ Checks.testBox(box) }) { r -> if (r.startsWith("Connected")) { s.saveBoxes(s.boxes() + box); Toast.makeText(this, r, Toast.LENGTH_SHORT).show(); draw() } else am.text = r }
        }))
        c3.addView(am)

        // ---- settings
        val c4 = card(); root.addView(c4)
        c4.addView(tv("Settings", 16f, bold = true))
        fun sw(label: String, on: Boolean, f: (Boolean) -> Unit) = Switch(this).apply { text = label; isChecked = on; textSize = 14f; setPadding(0, dp(6), 0, dp(6)); setOnCheckedChangeListener { _, v -> f(v) } }
        c4.addView(sw("Speak alerts aloud", s.voice) { s.voice = it })
        c4.addView(sw("Loud voice (raises the volume while speaking, then puts it back)", s.loudVoice) { s.loudVoice = it })
        c4.addView(row(btn("Test voice") { bg({ Notify.speak(applicationContext, listOf("A.N OIL SERVICES, PNB credit, 1 lakh 50 thousand rupees")); "Voice test done — if you heard nothing, turn up the notification volume" }) { Toast.makeText(this, it, Toast.LENGTH_LONG).show() } },
            btn("Test notification") { Notify.show(applicationContext, listOf(Alert("A.N AI Alerts · test", "If you see this, notifications work", ""))); if (s.voice) bg({ Notify.speak(applicationContext, listOf("Test alert from A.N AI")); "" }) { } }))
        c4.addView(sw("Credit Ledger entries", s.watchLedger) { s.watchLedger = it })
        c4.addView(sw("A.N PETROLEUM deposits & shift entries", s.watchStation) { s.watchStation = it })
        c4.addView(tv("Check every", 13f, sub))
        c4.addView(row(*listOf(15, 30, 60).map { m -> btn(if (s.everyMin == m) "✓ $m min" else "$m min", s.everyMin == m) { s.everyMin = m; Checker.schedule(this, true); draw() } }.toTypedArray()))
        c4.addView(tv("15 min = fastest alerts. 30 or 60 min = less battery.", 12f, sub))
        c4.addView(tv("A.N AI Alerts " + packageManager.getPackageInfo(packageName, 0).versionName, 11f, sub))
    }
}
