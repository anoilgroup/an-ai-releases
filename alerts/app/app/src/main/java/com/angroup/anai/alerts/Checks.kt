package com.angroup.anai.alerts

import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate
import java.util.Properties
import javax.mail.Folder
import javax.mail.Message
import javax.mail.Multipart
import javax.mail.Part
import javax.mail.Session
import javax.mail.UIDFolder
import javax.mail.internet.InternetAddress

/** Every check only READS. Each remembers what it has already seen; the first run only records, so old items are not announced. */
object Checks {

    // ---------------- mailboxes (Gmail / Yahoo, IMAP with an App Password)
    fun openStore(b: Store.Box): javax.mail.Store {
        val p = Properties().apply {
            put("mail.store.protocol", "imaps"); put("mail.imaps.host", b.host); put("mail.imaps.port", "993")
            put("mail.imaps.ssl.enable", "true"); put("mail.imaps.connectiontimeout", "20000"); put("mail.imaps.timeout", "40000")
        }
        val st = Session.getInstance(p).getStore("imaps")
        try { st.connect(b.host, b.user.trim(), b.pass.replace(" ", "")) }
        catch (e: javax.mail.AuthenticationFailedException) { throw Exception("${b.user}: sign-in failed — check the App Password") }
        return st
    }

    fun testBox(b: Store.Box): String {
        val st = openStore(b)
        try { val f = st.getFolder("INBOX"); f.open(Folder.READ_ONLY); val n = f.messageCount; f.close(false); return "Connected ✓ ($n mails in Inbox)" }
        finally { try { st.close() } catch (e: Exception) {} }
    }

    private fun textOf(p: Part, depth: Int = 0): String {
        if (depth > 6) return ""
        return try {
            when {
                p.isMimeType("text/plain") -> p.content.toString()
                p.isMimeType("text/html") -> p.content.toString().replace(Regex("(?is)<(style|script)[^>]*>.*?</\\1>"), " ").replace(Regex("<[^>]+>"), " ").replace("&nbsp;", " ").replace("&amp;", "&")
                p.isMimeType("multipart/*") -> {
                    val mp = p.content as Multipart
                    val parts = (0 until mp.count).map { mp.getBodyPart(it) }
                    (parts.firstOrNull { it.isMimeType("text/plain") } ?: parts.firstOrNull { it.isMimeType("text/html") })?.let { textOf(it, depth + 1) }
                        ?: parts.joinToString(" ") { textOf(it, depth + 1) }
                }
                else -> ""
            }
        } catch (e: Exception) { "" }
    }

    fun mail(s: Store, b: Store.Box): List<Alert> {
        val out = mutableListOf<Alert>()
        val st = openStore(b)
        try {
            val f = st.getFolder("INBOX"); f.open(Folder.READ_ONLY)
            val uf = f as UIDFolder
            val v = uf.uidValidity; val key = "uid_${b.id}"
            val saved = s.get(key).split(":")
            val count = f.messageCount
            val newest = if (count > 0) uf.getUID(f.getMessage(count)) else 0L
            val first = saved.size != 2 || saved[0] != v.toString()   // first time (or mailbox rebuilt): today's mails go to the list quietly
            val last = if (first) 0L else (saved[1].toLongOrNull() ?: newest)
            if (newest > last) {
                val msgs: Array<Message> = if (first) {
                    val start = java.util.Date.from(LocalDate.now().atStartOfDay(java.time.ZoneId.systemDefault()).toInstant())
                    f.search(javax.mail.search.ReceivedDateTerm(javax.mail.search.ComparisonTerm.GE, start)).filterNotNull()
                        .filter { (it.receivedDate ?: it.sentDate)?.let { d -> !d.before(start) } ?: false }.takeLast(40).toTypedArray()
                } else uf.getMessagesByUID(last + 1, UIDFolder.LASTUID).filterNotNull().takeLast(30).toTypedArray()
                val co = b.company.ifBlank { b.user }
                for (m in msgs) {
                    val from = (m.from?.firstOrNull() as? InternetAddress)
                    val fromTxt = listOfNotNull(from?.personal, from?.address).joinToString(" ")
                    val who = from?.personal?.takeIf { it.isNotBlank() && !it.contains("@") } ?: from?.address?.substringAfter("@")?.substringBefore(".")?.replaceFirstChar { it.uppercase() } ?: "someone"
                    val subj = m.subject ?: "(no subject)"
                    val body = textOf(m).take(5000)
                    val tx = Parse.txn(fromTxt, subj, body)
                    val at = (m.receivedDate ?: m.sentDate)?.time ?: 0L
                    if (tx != null) {
                        val ac = if (tx.account.isNotEmpty()) " ··${tx.account}" else ""
                        out += Alert("$co · ${tx.bank} ${if (tx.cr) "credit" else "debit"} ${Parse.rs(tx.amount)}",
                            listOf("${tx.bank}$ac", tx.how, tx.balance?.let { "Bal " + Parse.rs(it) } ?: "").filter { it.isNotBlank() }.joinToString(" · "),
                            "$co, ${tx.bank} ${if (tx.cr) "credit" else "debit"}, ${Parse.say(tx.amount)}", first, at)
                    } else if (Parse.important(fromTxt, subj, body)) {
                        out += Alert("$co · New mail from $who", subj.take(120), "$co, you got a mail from $who: ${subj.take(90)}", first, at)
                    }
                }
            }
            s.put(key, "$v:$newest")
            f.close(false)
        } finally { try { st.close() } catch (e: Exception) {} }
        return out
    }

    // ---------------- Credit Ledger (Supabase app_sync "ledger" row; only the last 40 entries are read — a few KB)
    fun ledger(s: Store): List<Alert> {
        val key = s.dbKey(Net.CREDIT); if (key.isEmpty()) throw Exception("Credit Ledger key missing — sign in again")
        val sel = (1..40).joinToString(",") { "e$it:payload->-$it" }
        val arr = JSONArray(Net.supa(Net.CREDIT, key, "app_sync?id=eq.ledger&select=$sel"))
        if (arr.length() == 0) return emptyList()
        val row = arr.getJSONObject(0)
        val from = LocalDate.now().minusDays(3).toString(); val today = LocalDate.now().toString()
        val seen = s.seenSet("seen_ledger"); val first = s.get("seeded_ledger") != "1"
        val out = mutableListOf<Alert>()
        for (i in 40 downTo 1) {
            val e = row.optJSONObject("e$i") ?: continue
            val d = e.optString("date"); if (d < from) continue
            val a = e.optString("amount").replace(",", "").toDoubleOrNull() ?: 0.0
            val rv = e.optString("received").replace(",", "").toDoubleOrNull() ?: 0.0
            val k = listOf(e.optString("id"), d, a, rv, e.optString("customer"), e.optString("fuel")).joinToString("|")
            if (!seen.add(k)) continue
            if (first && d != today) continue                 // first run: only today's entries, quietly
            val q = first
            val nm = Parse.custShort(e.optString("customer"))
            if (e.optString("type") == "Sale" && a > 0) {
                val fp = e.optString("fuel").split("-"); val fuel = fp.getOrElse(0) { "" }.trim().uppercase(); val man = Parse.titleCase(fp.drop(1).joinToString(" ").trim())
                out += Alert("Credit · $nm · $fuel ${Parse.rs(a)}", listOf(man, e.optString("vehicle"), e.optString("indent").let { if (it.isNotBlank()) "Indent $it" else "" }).filter { it.isNotBlank() }.joinToString(" · "),
                    "$nm credit, $fuel ${Parse.say(a)}${if (man.isNotBlank()) ", $man" else ""}", q)
            } else if (rv > 0) {
                val mode = Parse.titleCase(e.optString("fuel"))
                out += Alert("Amount received · $nm ${Parse.rs(rv)}", mode, "Amount received, $nm, ${Parse.say(rv)}${if (mode.isNotBlank()) ", $mode" else ""}", q)
            }
        }
        s.saveSeen("seen_ledger", seen); s.put("seeded_ledger", "1")
        return out
    }

    // ---------------- A.N PETROLEUM station app (bank deposits entered, shift entries)
    fun station(s: Store): List<Alert> {
        val key = s.dbKey(Net.STATION); if (key.isEmpty()) throw Exception("Station key missing — sign in again")
        val from = LocalDate.now().minusDays(3).toString()
        val q = "sync_records?select=c:collection,id:record_id,u:updated_at,d:payload->>date,bank:payload->>bankDeposit,vak:payload->>vakDeposit,cat:payload->>category,nar:payload->>narration,amt:payload->>amount" +
            "&collection=in.(bankDeposits,sales,shiftPayments,expenses)&payload->>date=gte.$from&order=updated_at.desc&limit=80"
        val arr = JSONArray(Net.supa(Net.STATION, key, q))
        val seen = s.seenSet("seen_station"); val first = s.get("seeded_station") != "1"
        val out = mutableListOf<Alert>(); val shiftDays = sortedMapOf<String, Long>()
        for (i in 0 until arr.length()) {
            val r = arr.getJSONObject(i)
            val k = r.optString("c") + "|" + r.optString("id") + "|" + r.optString("u")
            if (!seen.add(k)) continue
            val d = r.optString("d")
            val at = try { java.time.OffsetDateTime.parse(r.optString("u").replace(" ", "T").let { if (Regex("[+-]\\d{2}$").containsMatchIn(it)) "$it:00" else it }).toInstant().toEpochMilli() } catch (e: Exception) { 0L }
            val todayUpd = at > 0 && java.time.Instant.ofEpochMilli(at).atZone(java.time.ZoneId.systemDefault()).toLocalDate() == LocalDate.now()
            if (first && !todayUpd) continue                 // first run: only what was updated today, quietly
            if (r.optString("c") == "bankDeposits") {
                val bank = r.optString("bank").replace(",", "").toDoubleOrNull() ?: 0.0
                val vak = r.optString("vak").replace(",", "").toDoubleOrNull() ?: 0.0
                if (bank + vak > 0) out += Alert("A.N PETROLEUM · Bank deposit entered", "$d sales · Bank ${Parse.rs(bank)}" + (if (vak > 0) " · Vakrangee ${Parse.rs(vak)}" else ""),
                    "A.N PETROLEUM bank deposit, ${Parse.say(bank + vak)}", first, at)
            } else if (r.optString("c") == "expenses") {
                // station expenses: only loan / interest entries are announced (shift tea etc. stay quiet)
                val cat = r.optString("cat").let { if (it == "null") "" else it }; val nar = r.optString("nar").let { if (it == "null") "" else it }
                val a = r.optString("amt").replace(",", "").toDoubleOrNull() ?: 0.0
                if (a > 0 && PetroByte.loanEntry(cat, nar)) out += Alert("A.N PETROLEUM · Loan / interest ${Parse.rs(a)}", "$d · $cat${if (nar.isNotBlank()) " · $nar" else ""}", "A.N PETROLEUM, loan or interest, ${Parse.say(a)}", first, at)
            } else { if (!shiftDays.containsKey(d) || shiftDays[d]!! < at) shiftDays[d] = at }
        }
        shiftDays.forEach { (d, at) -> out += Alert("Shift entry updated", "A.N PETROLEUM · $d", "A.N PETROLEUM shift entry updated", first, at) }
        s.saveSeen("seen_station", seen); s.put("seeded_station", "1")
        return out
    }
}
