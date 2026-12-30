package com.angroup.anai.alerts

import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder
import java.time.LocalDate

/** A.N OIL SERVICES · Petro Byte (Firebase "an-oil-services"), read only, never the users list.
 *  Downloads only when Petro Byte has synced something new (its manifest "exported" time changed). */
object PetroByte {
    private const val KEY = "AIzaSyBgdHQBfKvekQvJx_rDXaUaDKUGuV_NnA8"
    private const val PROJECT = "an-oil-services"
    private const val BASE = "https://firestore.googleapis.com/v1/projects/$PROJECT/databases/(default)/documents/"
    private val WANT = listOf("bankDeposits", "tankerRents", "decants", "shiftClose", "assets")
    private val POST = Regex("post|voucher|journal|expens|payment", RegexOption.IGNORE_CASE)
    private val SKIP = Regex("^(users?|auth.*|session.*|tokens?|.*pass.*)$", RegexOption.IGNORE_CASE)
    val LOAN = Regex("\\bloan|interest|\\bint\\b|int\\.|\\bemi\\b|edfs|od\\s*chg|penal", RegexOption.IGNORE_CASE)
    fun loanEntry(cat: String, txt: String) = Regex("\\bloan", RegexOption.IGNORE_CASE).containsMatchIn(cat) || (Regex("\\bmisc|miscellaneous|others?\\b|general", RegexOption.IGNORE_CASE).containsMatchIn(cat) && LOAN.containsMatchIn(txt))

    private fun token(s: Store): String {
        val exp = s.get("pb_exp").toLongOrNull() ?: 0L; val id = s.get("pb_id")
        if (id.isNotEmpty() && System.currentTimeMillis() < exp - 120000) return id
        val rt = s.get("pb_rt")
        if (rt.isNotEmpty()) {
            val (c, t) = Net.http("https://securetoken.googleapis.com/v1/token?key=$KEY", "POST",
                body = "grant_type=refresh_token&refresh_token=" + URLEncoder.encode(rt, "UTF-8"), contentType = "application/x-www-form-urlencoded")
            if (c < 300) { val j = JSONObject(t); keep(s, j.getString("id_token"), j.getString("refresh_token"), j.optString("expires_in", "3600")); return j.getString("id_token") }
        }
        val (c, t) = Net.http("https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=$KEY", "POST", body = "{\"returnSecureToken\":true}")
        if (c >= 300) throw Exception("Petro Byte sign-in failed ($c)")
        val j = JSONObject(t); keep(s, j.getString("idToken"), j.getString("refreshToken"), j.optString("expiresIn", "3600"))
        return j.getString("idToken")
    }
    private fun keep(s: Store, id: String, rt: String, exp: String) { s.put("pb_id", id); s.put("pb_rt", rt); s.put("pb_exp", (System.currentTimeMillis() + (exp.toLongOrNull() ?: 3600L) * 1000).toString()) }

    private fun get(tok: String, path: String): JSONObject? {
        val (c, t) = Net.http(BASE + path, headers = mapOf("Authorization" to "Bearer $tok"))
        return if (c < 300) JSONObject(t) else null
    }

    /** Firestore REST value -> plain JSON value */
    private fun v(x: JSONObject?): Any? {
        if (x == null) return null
        return when {
            x.has("stringValue") -> x.getString("stringValue")
            x.has("integerValue") -> x.getString("integerValue").toLongOrNull()
            x.has("doubleValue") -> x.getDouble("doubleValue")
            x.has("booleanValue") -> x.getBoolean("booleanValue")
            x.has("timestampValue") -> x.getString("timestampValue")
            x.has("mapValue") -> { val o = JSONObject(); val f = x.getJSONObject("mapValue").optJSONObject("fields"); f?.keys()?.forEach { k -> o.put(k, v(f.getJSONObject(k)) ?: JSONObject.NULL) }; o }
            x.has("arrayValue") -> { val a = JSONArray(); val vs = x.getJSONObject("arrayValue").optJSONArray("values"); if (vs != null) for (i in 0 until vs.length()) a.put(v(vs.getJSONObject(i)) ?: JSONObject.NULL); a }
            else -> null
        }
    }
    private fun field(doc: JSONObject?, name: String): Any? = v(doc?.optJSONObject("fields")?.optJSONObject(name))

    private fun part(tok: String, k: String): JSONArray {
        val enc = URLEncoder.encode(k, "UTF-8")
        val d = get(tok, "anoil_ledger_parts/$enc") ?: return JSONArray()
        if (field(d, "chunked") != true) return (field(d, "v") as? JSONArray) ?: JSONArray()
        val n = (field(d, "chunkCount") as? Long ?: 0L).toInt(); val out = JSONArray()
        for (i in 0 until n) { val c = field(get(tok, "anoil_ledger_parts/$enc/chunks/$i"), "v") as? JSONArray ?: continue; for (j in 0 until c.length()) out.put(c.get(j)) }
        return out
    }

    private fun day(x: Any?): String {
        val s = (x ?: "").toString()
        Regex("^(\\d{4})-(\\d{2})-(\\d{2})").find(s)?.let { return s.take(10) }
        Regex("^(\\d{1,2})[/\\-.](\\d{1,2})[/\\-.](\\d{4})").find(s)?.let { return "${it.groupValues[3]}-${it.groupValues[2].padStart(2, '0')}-${it.groupValues[1].padStart(2, '0')}" }
        return ""
    }
    private fun n(o: JSONObject, k: String) = o.opt(k)?.toString()?.replace(",", "")?.toDoubleOrNull() ?: 0.0
    private fun t(o: JSONObject, k: String) = o.optString(k).let { if (it == "null") "" else it.trim() }

    private val TK = Regex("\\b(20|22|13)\\s*-?\\s*KL\\b|syristi", RegexOption.IGNORE_CASE)
    /** an expense (Petro Byte "Expense" entry or a post entry) -> alert; same entry counted once */
    private fun expense(r: JSONObject, d: String, post: Boolean, seen: MutableSet<String>): Pair<String, Alert>? {
        val type = t(r, "type").ifBlank { t(r, "kind") }.ifBlank { t(r, "entryType") }
        if (!post && !Regex("^expense|post", RegexOption.IGNORE_CASE).containsMatchIn(type)) return null
        if (post && Regex("income|receipt|recd|received|credit\\b|sale", RegexOption.IGNORE_CASE).containsMatchIn(type) && !Regex("expense|debit|paid", RegexOption.IGNORE_CASE).containsMatchIn(type)) return null
        val amt = listOf("amount", "amt", "debit", "paid", "value", "total").map { n(r, it) }.firstOrNull { it > 0 } ?: return null
        val head = listOf("head", "account", "ledger", "category", "particulars", "expenseHead").map { t(r, it) }.firstOrNull { it.isNotBlank() } ?: type.ifBlank { "Expense" }
        val note = listOf("note", "remarks", "narration", "description").map { t(r, it) }.firstOrNull { it.isNotBlank() } ?: ""
        val key = "ose|$d|$amt|${head.lowercase()}|${note.lowercase()}"
        if (!seen.add(key)) return null
        val all = listOf(t(r, "tanker"), head, note, t(r, "vehicle")).joinToString(" ")
        val tk = TK.find(all)?.let { if (it.value.contains("syristi", true)) "13 KL" else it.groupValues[1] + " KL" }
        val tag = if (post) " · post entry" else ""
        return key to when {
            loanEntry(head, note) -> Alert("A.N OIL SERVICES · Loan / interest ${Parse.rs(amt)}", "$d · $head${if (note.isNotBlank()) " · $note" else ""}$tag", "A.N OIL SERVICES, loan or interest, ${Parse.say(amt)}")
            tk != null -> Alert("Tanker entry · $tk expense", "$d · $head ${Parse.rs(amt)}${if (note.isNotBlank()) " · $note" else ""}$tag", "Tanker $tk expense, $head, ${Parse.say(amt)}")
            else -> Alert("A.N OIL SERVICES · Expense · $head", "$d · ${Parse.rs(amt)}${if (note.isNotBlank()) " · $note" else ""}$tag", "A.N OIL SERVICES expense, $head, ${Parse.say(amt)}")
        }
    }

    fun check(s: Store): List<Alert> {
        val tok = token(s)
        val man = get(tok, "anoil_ledger_manifest/main") ?: throw Exception("Petro Byte has not synced to the cloud yet")
        val exported = (field(man, "exported") ?: "").toString()
        s.put("pb_ok", System.currentTimeMillis().toString())
        if (exported.isNotEmpty() && exported == s.get("pb_exported")) return emptyList()     // nothing new in Petro Byte
        val keys = (field(man, "keys") as? JSONArray)?.let { a -> (0 until a.length()).map { a.getString(it) } } ?: WANT
        val from = LocalDate.now().minusDays(3).toString()
        val seen = s.seenSet("seen_pb"); val first = s.get("seeded_pb") != "1"
        val out = mutableListOf<Alert>(); var shiftDone = false
        val today = LocalDate.now().toString(); var curDay = ""
        fun add(k: String, a: Alert?) { if (seen.add(k) && a != null && (!first || curDay == today)) out += if (first) a.copy(quiet = true) else a }
        val postKeys = keys.filter { POST.containsMatchIn(it) && !SKIP.matches(it) && it !in listOf("assets", "empLedger", "tankerRents", "custBankDeposits") }
        val expSeen = mutableSetOf<String>()
        for (k in WANT.filter { it in keys } + postKeys) {
            val arr = part(tok, k)
            for (i in 0 until arr.length()) {
                val r = arr.optJSONObject(i) ?: continue
                val d = day(r.opt("date")); if (d < from) continue
                curDay = d
                when (k) {
                    "bankDeposits" -> { val a = n(r, "depositAmt"); if (a <= 0) continue
                        add("osdep|${t(r, "id")}|$d|$a|${t(r, "bank")}", Alert("A.N OIL SERVICES · Bank deposit entered",
                            listOf("$d · ${Parse.rs(a)}", t(r, "bank"), t(r, "note").ifBlank { t(r, "remarks") }).filter { it.isNotBlank() }.joinToString(" · "),
                            "A.N OIL SERVICES bank deposit, ${Parse.say(a)}")) }
                    "tankerRents" -> { val a = n(r, "amount"); val tk = t(r, "tanker").ifBlank { "Tanker" }
                        val route = listOf(t(r, "from"), t(r, "to").ifBlank { t(r, "destination") }).filter { it.isNotBlank() }.joinToString(" → ")
                        add("tkr|${t(r, "id")}|$d|$tk|$a|${t(r, "from")}", Alert("Tanker entry · $tk load rent",
                            listOf("$d · ${Parse.rs(a)}", route, t(r, "driver").let { if (it.isNotBlank()) "driver $it" else "" }).filter { it.isNotBlank() }.joinToString(" · "),
                            "Tanker $tk load rent, ${Parse.say(a)}")) }
                    "decants" -> { val rec = n(r, "received"); val ord = n(r, "ordered"); val bv = n(r, "basicValue"); if (rec + ord + bv <= 0) continue
                        val prod = t(r, "product").uppercase().ifBlank { "fuel" }; val q = if (rec > 0) rec else ord
                        val inv = t(r, "inv").ifBlank { t(r, "invoice") }.ifBlank { t(r, "invoiceNo") }
                        add("ospu|$d|$inv|$prod|$rec|$ord|$bv", Alert("A.N OIL SERVICES · Purchase entered · $prod",
                            listOf(d, if (q > 0) "${Math.round(q)} L" else "", if (bv > 0) Parse.rs(bv) else "", if (inv.isNotBlank()) "Inv $inv" else "").filter { it.isNotBlank() }.joinToString(" · "),
                            "A.N OIL SERVICES purchase, $prod" + (if (q > 0) ", ${Math.round(q)} litres" else ""))) }
                    "assets" -> expense(r, d, false, expSeen)?.let { (key, a) -> add(key, a) }
                    in postKeys -> expense(r, d, true, expSeen)?.let { (key, a) -> add(key, a) }
                    "shiftClose" -> { val key = "ossh|${t(r, "id")}|$d|${t(r, "pump")}|${t(r, "shift")}|${t(r, "name")}|${n(r, "meterSale") + n(r, "amtMS") + n(r, "amtHSD")}"
                        val a = if (!shiftDone) Alert("Shift entry updated", "A.N OIL SERVICES · $d", "A.N OIL SERVICES shift entry updated") else null
                        if (seen.add(key) && a != null && (!first || d == today)) { out += if (first) a.copy(quiet = true) else a; shiftDone = true } }
                }
            }
        }
        s.saveSeen("seen_pb", seen); s.put("seeded_pb", "1"); s.put("pb_exported", exported)
        return out
    }
}
