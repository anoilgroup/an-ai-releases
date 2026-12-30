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
    private lateinit var tabs: LinearLayout
    private lateinit var sv: androidx.core.widget.NestedScrollView
    private lateinit var body: android.widget.FrameLayout
    private lateinit var rv: androidx.recyclerview.widget.RecyclerView
    private val adapter = Feed()
    private var tab = 0
    private val navy = Color.parseColor("#0B3B8C"); private val sub = Color.parseColor("#64748B"); private val line = Color.parseColor("#E5E7EB")

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        s = Store(this)
        Notify.channel(this)
        Checker.schedule(this)
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 7)
        if (intent?.getBooleanExtra("anai_demo", false) == true && s.alerts().isEmpty()) demo()
        val frame = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.parseColor("#F4F5FB")) }
        body = android.widget.FrameLayout(this).apply { layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f) }
        sv = androidx.core.widget.NestedScrollView(this).apply { isFillViewport = true; isVerticalFadingEdgeEnabled = false; overScrollMode = View.OVER_SCROLL_IF_CONTENT_SCROLLS }
        root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(20), dp(16), dp(24)) }
        sv.addView(root)
        rv = androidx.recyclerview.widget.RecyclerView(this).apply {
            layoutManager = androidx.recyclerview.widget.LinearLayoutManager(this@MainActivity); itemAnimator = null
            setPadding(dp(16), dp(20), dp(16), dp(24)); clipToPadding = false; setItemViewCacheSize(20); adapter = this@MainActivity.adapter
            overScrollMode = View.OVER_SCROLL_IF_CONTENT_SCROLLS }
        body.addView(rv); body.addView(sv)
        tabs = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setBackgroundColor(Color.WHITE); setPadding(dp(8), dp(6), dp(8), dp(10)); elevation = dp(8).toFloat() }
        frame.addView(body); frame.addView(tabs); setContentView(frame)
        if (intent?.getStringExtra("anai_tab") == "settings") tab = 1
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

    private fun demo() {
        s.addAlerts(listOf(
            Alert("Shift entry updated", "A.N PETROLEUM · 2026-12-29", ""),
            Alert("A.N OIL SERVICES · New mail from GST Portal", "Acknowledgment (ARN) on filing of GST PMT-09", ""),
            Alert("A.N PETROLEUM · Bank deposit entered", "2026-12-28 sales · Bank ₹2,61,780 · Vakrangee ₹1,10,000", ""),
            Alert("Amount received · Chandra Kumar ₹3,500", "Gpay", ""),
            Alert("Credit · SSWMS · HSD ₹500", "Gunasekar · TN 31 AB 1234 · Indent 452", ""),
            Alert("A.N OIL SERVICES · PNB credit ₹1,50,000", "PNB ··4969 · NEFT · Bal ₹2,66,634.78", "")))
    }

    private fun tabBar() {
        tabs.removeAllViews()
        listOf("Recent activity" to "◷", "Settings" to "⚙").forEachIndexed { i, (label, ic) ->
            val on = tab == i
            val b = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(0, dp(6), 0, dp(6))
                background = GradientDrawable().apply { setColor(if (on) Color.parseColor("#E8EEFB") else Color.WHITE); cornerRadius = dp(14).toFloat() }
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { leftMargin = dp(4); rightMargin = dp(4) }
                addView(tv(ic, 18f, if (on) navy else sub).apply { gravity = Gravity.CENTER })
                addView(tv(label, 12.5f, if (on) navy else sub, on).apply { gravity = Gravity.CENTER })
                setOnClickListener { tab = i; draw(); sv.scrollTo(0, 0); rv.scrollToPosition(0) }
            }
            tabs.addView(b)
        }
    }

    private fun draw() {
        root.removeAllViews(); tabBar()
        rv.visibility = if (tab == 0) View.VISIBLE else View.GONE; sv.visibility = if (tab == 1) View.VISIBLE else View.GONE
        if (tab == 0) drawRecent() else drawSettings()
    }

    /** main screen: a recycling list — only the cards on screen are drawn, so scrolling stays smooth */
    private sealed class Row { object Head : Row(); object Empty : Row(); class Day(val label: String) : Row(); class Item(val t: String, val s: String, val time: String) : Row(); object Foot : Row() }

    private fun drawRecent() {
        val rows = mutableListOf<Row>(Row.Head)
        val al = s.alerts()
        if (al.isEmpty()) rows += Row.Empty
        else {
            val dayFmt = SimpleDateFormat("EEEE, d MMM", Locale("en", "IN")); val tFmt = SimpleDateFormat("h:mm a", Locale("en", "IN"))
            var lastDay = ""
            al.take(80).forEach { a -> val at = Date(a.optLong("at")); val d = dayFmt.format(at)
                if (d != lastDay) { lastDay = d; rows += Row.Day(d) }
                rows += Row.Item(a.optString("t"), a.optString("s"), tFmt.format(at)) }
            rows += Row.Foot
        }
        adapter.set(rows)
    }

    private class VH(v: View) : androidx.recyclerview.widget.RecyclerView.ViewHolder(v)

    private inner class Feed : androidx.recyclerview.widget.RecyclerView.Adapter<VH>() {
        private var rows: List<Row> = emptyList()
        @android.annotation.SuppressLint("NotifyDataSetChanged")
        fun set(r: List<Row>) { rows = r; notifyDataSetChanged() }
        override fun getItemCount() = rows.size
        override fun getItemViewType(p: Int) = when (rows[p]) { is Row.Head -> 0; is Row.Empty -> 1; is Row.Day -> 2; is Row.Item -> 3; is Row.Foot -> 4 }
        private fun full(v: View) = v.apply { layoutParams = androidx.recyclerview.widget.RecyclerView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT) }

        override fun onCreateViewHolder(parent: ViewGroup, type: Int): VH = VH(full(when (type) {
            0 -> LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL
                addView(tv("A.N AI Alerts", 24f, navy, true)); addView(tv("Recent activity", 15f, sub))
                addView(row(btn("Check now", true) {
                    Toast.makeText(this@MainActivity, "Checking…", Toast.LENGTH_SHORT).show()
                    bg({ val l = Checker.runAll(applicationContext); if (l.isEmpty()) "No new alerts" else "${l.size} new alert(s)" }) { Toast.makeText(this@MainActivity, it, Toast.LENGTH_LONG).show(); draw() }
                }).apply { setPadding(0, dp(8), 0, 0) }) }
            1 -> card().apply { tag = "empty" }
            2 -> tv("", 13f, sub, true).apply { setPadding(dp(4), dp(16), 0, dp(2)) }
            3 -> card().apply {
                orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
                addView(tv("", 18f, bold = true).apply { id = 1; gravity = Gravity.CENTER; layoutParams = LinearLayout.LayoutParams(dp(40), dp(40)).apply { rightMargin = dp(12) } })
                addView(LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL; layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                    addView(tv("", 14f, bold = true).apply { id = 2 }); addView(tv("", 12.5f, sub).apply { id = 3 }) })
                addView(tv("", 11.5f, sub).apply { id = 4; setPadding(dp(8), 0, 0, 0) }) }
            else -> row(btn("Clear list") { s.put("alerts", "[]"); draw() }).apply { setPadding(0, dp(8), 0, 0) }
        }))

        override fun onBindViewHolder(h: VH, p: Int) {
            when (val r = rows[p]) {
                is Row.Empty -> (h.itemView as LinearLayout).apply {
                    removeAllViews(); val none = s.boxes().isEmpty() && s.centralRt.isEmpty()
                    addView(tv("No activity yet", 15f, bold = true))
                    addView(tv(if (none) "Open Settings to sign in and add your mailboxes." else "Nothing updated today yet. Everything updated today appears here; new updates also ring and speak.", 12.5f, sub))
                    if (none) addView(row(btn("Open Settings", true) { tab = 1; draw() })) }
                is Row.Day -> (h.itemView as TextView).text = r.label
                is Row.Item -> {
                    val v = h.itemView; val t = r.t
                    val (ic, col, bgc) = when {
                        Regex("credit ₹|Amount received|Bank deposit", RegexOption.IGNORE_CASE).containsMatchIn(t) && !t.startsWith("Credit ·") -> Triple("₹", "#15803D", "#E7F6EC")
                        t.startsWith("Credit ·") || t.contains("debit ₹") -> Triple("₹", "#B42318", "#FDECEC")
                        t.contains("New mail") -> Triple("✉", "#0B3B8C", "#E8EEFB")
                        else -> Triple("✓", "#6B21A8", "#F1E8FF")
                    }
                    v.findViewById<TextView>(1).apply { text = ic; setTextColor(Color.parseColor(col)); background = GradientDrawable().apply { setColor(Color.parseColor(bgc)); cornerRadius = dp(20).toFloat() } }
                    v.findViewById<TextView>(2).text = t
                    v.findViewById<TextView>(3).apply { text = r.s; visibility = if (r.s.isBlank()) View.GONE else View.VISIBLE }
                    v.findViewById<TextView>(4).text = r.time
                    (v.layoutParams as ViewGroup.MarginLayoutParams).topMargin = dp(8)
                }
                else -> {}
            }
        }
    }

    /** second screen: accounts, mailboxes, voice and timing */
    private fun drawSettings() {
        root.addView(tv("Settings", 24f, navy, true))
        root.addView(tv("Accounts, mailboxes, voice and timing", 13f, sub))
        val c0 = card(); root.addView(c0)
        c0.addView(tv("Status", 16f, bold = true))
        val last = s.get("last_check").toLongOrNull()
        c0.addView(tv(if (last != null) "Last check: " + SimpleDateFormat("d MMM, h:mm a", Locale("en", "IN")).format(Date(last)) else "Not checked yet", 15f, bold = true))
        c0.addView(tv("Checks every ${s.everyMin} min in the background · ${s.boxes().size} mailbox(es)" + (if (s.centralRt.isNotEmpty()) " · ledger & station on" else " · central account not signed in"), 12.5f, sub))
        val errs = s.get("last_errors")
        val hm = SimpleDateFormat("d MMM h:mm a", Locale("en", "IN"))
        fun src(name: String, okKey: String, errWord: String, on: Boolean) {
            if (!on) { c0.addView(tv("○ $name — off", 12.5f, sub)); return }
            val e = errs.lines().firstOrNull { it.startsWith(errWord) }
            val ok = s.get(okKey).toLongOrNull()
            c0.addView(when {
                e != null -> tv("✗ $name — ${e.substringAfter(": ")}", 12.5f, Color.parseColor("#B42318"))
                ok != null -> tv("✓ $name — read OK ${hm.format(Date(ok))}", 12.5f, Color.parseColor("#15803D"))
                else -> tv("… $name — not read yet (press Check now)", 12.5f, sub)
            })
        }
        if (s.centralRt.isNotEmpty()) { src("Credit Ledger", "cr_ok", "Credit Ledger", s.watchLedger); src("A.N PETROLEUM station", "st_ok", "A.N PETROLEUM", s.watchStation) }
        else c0.addView(tv("○ Credit Ledger / A.N PETROLEUM — sign in to the central account below", 12.5f, sub))
        src("A.N OIL SERVICES · Petro Byte", "pb_ok", "Petro Byte", s.watchPetro)
        s.boxes().forEach { b -> val e = errs.lines().firstOrNull { it.startsWith(b.user) }; c0.addView(tv(if (e != null) "✗ ${b.user} — ${e.substringAfter(": ")}" else "✓ ${b.user}", 12.5f, Color.parseColor(if (e != null) "#B42318" else "#15803D"))) }
        val pm = getSystemService(PowerManager::class.java)
        val unrestricted = pm.isIgnoringBatteryOptimizations(packageName)
        c0.addView(row(btn("Check now", true) {
            Toast.makeText(this, "Checking…", Toast.LENGTH_SHORT).show()
            bg({ val l = Checker.runAll(applicationContext); if (l.isEmpty()) "No new alerts — all sources read" else "${l.size} new alert(s)" }) { Toast.makeText(this, it, Toast.LENGTH_LONG).show(); draw() }
        }, btn(if (unrestricted) "Background: allowed ✓" else "Allow in background") {
            if (!unrestricted) try { startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName"))) } catch (e: Exception) { startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        }))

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
        c4.addView(sw("A.N OIL SERVICES · Petro Byte (deposits, tanker, purchases, shifts, expenses incl. post entry)", s.watchPetro) { s.watchPetro = it })
        c4.addView(tv("Check every", 13f, sub))
        c4.addView(row(*listOf(15, 30, 60).map { m -> btn(if (s.everyMin == m) "✓ $m min" else "$m min", s.everyMin == m) { s.everyMin = m; Checker.schedule(this, true); draw() } }.toTypedArray()))
        c4.addView(tv("15 min = fastest alerts. 30 or 60 min = less battery.", 12f, sub))
        c4.addView(tv("A.N AI Alerts " + packageManager.getPackageInfo(packageName, 0).versionName, 11f, sub))
    }
}
