package com.angroup.anai.alerts

import java.util.Locale

/** Bank-alert reading and the "important mail" rule — the same rules as the A.N AI desktop app. */
object Parse {
    private val I = RegexOption.IGNORE_CASE

    data class Txn(val cr: Boolean, val amount: Double, val bank: String, val account: String, val how: String, val balance: Double?)

    private fun num(s: String?): Double = s?.replace(",", "")?.trim()?.toDoubleOrNull() ?: 0.0

    fun bankOf(from: String, subject: String, text: String): String {
        val s = "$from $subject ${text.take(200)}".lowercase(Locale.ROOT)
        val m = listOf("pnb" to "PNB", "punjab national" to "PNB", "cityunion" to "CUB", "city union" to "CUB", "cubalert" to "CUB", "sbi" to "SBI",
            "state bank" to "SBI", "hdfc" to "HDFC", "icici" to "ICICI", "axis" to "Axis", "kotak" to "Kotak", "canara" to "Canara", "iob" to "IOB",
            "indian overseas" to "IOB", "indian bank" to "Indian Bank", "bank of baroda" to "BOB", "union bank" to "Union Bank", "idbi" to "IDBI",
            "yes bank" to "YES Bank", "federal" to "Federal", "indusind" to "IndusInd", "kvb" to "KVB", "karur vysya" to "KVB", "tmb" to "TMB",
            "paytm" to "Paytm", "mobikwik" to "MobiKwik", "pine labs" to "Pine Labs", "phonepe" to "PhonePe")
        return m.firstOrNull { s.contains(it.first) }?.second ?: "Bank"
    }

    fun txn(from: String, subject: String, body: String): Txn? {
        val t = body.replace(Regex("\\s+"), " ")
        val head = "$subject ${t.take(160)}"
        if (Regex("\\bOTP\\b|one time password|statement is ready|cashback|reward point", I).containsMatchIn(head) &&
            !Regex("\\b(credited|debited|Cr\\.?|Dr\\.?)\\b", I).containsMatchIn(t.take(300))) return null
        if (Regex("^\\s*(offer|login alert|new login)", I).containsMatchIn(head)) return null
        var dmIdx = -1; var word = ""
        Regex("\\b(credited|debited|deposited|withdrawn|received|paid|settled|settlement|transferred)\\b", I).find(t)?.let { dmIdx = it.range.first; word = it.value.lowercase(Locale.ROOT) }
        if (dmIdx < 0) Regex("\\b(Cr|Dr)\\.?\\s*(?:with\\s*|for\\s*|by\\s*)?(?:INR|Rs\\.?|₹)", I).find(t)?.let { dmIdx = it.range.first; word = if (it.groupValues[1].lowercase(Locale.ROOT) == "cr") "credited" else "debited" }
        if (dmIdx < 0) return null
        val cur = Regex("(?:INR|Rs\\.?|₹)\\s*([\\d,]+(?:\\.\\d{1,2})?)", I)
        var amt = cur.find(t, maxOf(0, dmIdx - 160))?.groupValues?.get(1)
        if (amt == null) amt = Regex("\\b(?:credited|debited)\\s+(?:with|for|by)\\s+([\\d,]*\\d(?:\\.\\d{1,2})?)(?=\\s*[,;\\s]|$)", I).find(t)?.groupValues?.get(1)  // PNB: "Credited with 3790.00,23-12-2026"
        val amount = num(amt)
        if (amount <= 0) return null
        val cr = Regex("credited|deposited|received|settled|settlement").containsMatchIn(word) && !t.substring(dmIdx, minOf(t.length, dmIdx + 40)).contains("debited", true)
        val acc = Regex("(?:A/?c|Acct|Account)[^X\\d]{0,14}([X*x\\d]{3,})", I).find(t)?.groupValues?.get(1)?.replace(Regex("[^\\d]"), "")?.takeLast(4) ?: ""
        val how = Regex("\\b(NEFT|RTGS|IMPS|UPI|CASH DEPOSIT|CHEQUE|ATM|NACH|ECS)\\b", I).find(t)?.value?.uppercase(Locale.ROOT) ?: ""
        val bal = Regex("\\b(?:Avl|Aval|Avail(?:able)?)\\.?\\s*Bal(?:ance)?\\.?\\s*:?\\s*(?:INR|Rs\\.?|₹)?\\s*(-?[\\d,]+(?:\\.\\d+)?)", I).find(t)?.groupValues?.get(1)
        return Txn(cr, amount, bankOf(from, subject, t), acc, how, bal?.let { num(it) })
    }

    private val BANK = Regex("\\b(pnb|punjab national|sbi|state bank|cub|city ?union|hdfc|icici|axis|kotak|canara|indian bank|iob|indian overseas|bank of baroda|bob|union bank|idbi|yes ?bank|federal bank|indusind|karur vysya|kvb|tmb|tamilnad mercantile|bandhan|au bank|equitas|rbl)\\b", I)
    private val PAY = Regex("\\b(paytm|mobikwik|phonepe|google ?pay|gpay|razorpay|pine ?labs|bharatpe|upi|neft|rtgs|imps|nach|ecs|settlement|credited|debited|deposit|withdraw|refund|payment (received|successful|failed|due)|transaction)\\b", I)
    private val DOC = Regex("\\b(invoice|tax invoice|bill|receipt|statement|e-?way bill|purchase order|po|quotation|proforma|debit note|credit note|delivery challan|gst|gstr|gstin|income tax|tds|traces|itr|epfo|esic|bpcl|bharat petroleum|nayara|indent|dealer|due date|overdue|reminder|outstanding|ledger)\\b", I)
    private val NOISE = Regex("\\b(offer|sale|% ?off|discount|deal|cashback|coupon|newsletter|webinar|win|lucky|congratulations|subscribe|follow us|new arrivals|trending|recommended|otp|one time password|verification code|sign-?in|login alert|password)\\b", I)

    /** Only bank, payment, invoice, tax and oil-company mail is announced. */
    fun important(from: String, subject: String, body: String): Boolean {
        val head = body.take(240)
        if (NOISE.containsMatchIn(subject) && !Regex("\\b(invoice|credited|debited|statement|gst)\\b", I).containsMatchIn(subject)) return false
        return BANK.containsMatchIn(from) || BANK.containsMatchIn(subject) || PAY.containsMatchIn(subject) || DOC.containsMatchIn(subject) ||
            (PAY.containsMatchIn(head) && Regex("(₹|rs\\.?|inr)\\s*[\\d,]+", I).containsMatchIn(head))
    }

    /** ₹ 1,23,456 style */
    fun rs(n: Double): String {
        val neg = n < 0; val v = Math.round(Math.abs(n) * 100) / 100.0
        val whole = v.toLong(); val s = whole.toString()
        val g = if (s.length > 3) s.dropLast(3).reversed().chunked(2).joinToString(",").reversed() + "," + s.takeLast(3) else s
        val dec = Math.round((v - whole) * 100)
        return (if (neg) "−" else "") + "₹" + g + (if (dec > 0) "." + dec.toString().padStart(2, '0') else "")
    }

    /** spoken amount in Indian units: "1 lakh 50 thousand rupees" */
    fun say(n: Double): String {
        var r = Math.round(Math.abs(n)); val p = mutableListOf<String>()
        val cr = r / 10000000; r %= 10000000; val lk = r / 100000; r %= 100000; val th = r / 1000; r %= 1000
        if (cr > 0) p += "$cr crore"; if (lk > 0) p += "$lk lakh"; if (th > 0) p += "$th thousand"; if (r > 0 || p.isEmpty()) p += "$r"
        return p.joinToString(" ") + " rupees"
    }

    fun titleCase(s: String) = s.lowercase(Locale.ROOT).split(" ").filter { it.isNotBlank() }.joinToString(" ") { it.replaceFirstChar { c -> c.titlecase(Locale.ROOT) } }

    private val CUST_SHORT = mapOf("SEA BOAT CHANDRA KUMAR" to "Chandra Kumar")
    fun custShort(c: String): String {
        val up = c.trim().uppercase(Locale.ROOT)
        CUST_SHORT.entries.firstOrNull { up.startsWith(it.key) }?.let { return it.value }
        Regex("^([A-Z0-9&.]{2,12})\\s*\\(").find(up)?.let { return it.groupValues[1] }
        val w = up.replace(Regex("\\(.*?(\\)|$)"), " ").replace(Regex("\\b(M/S|MS\\.|SRI|SHRI|THE|PVT|PRIVATE|LTD|LIMITED|CO|COMPANY|AND)\\b\\.?"), " ")
            .replace(Regex("[^A-Z0-9' ]"), " ").split(Regex("\\s+")).filter { it.isNotBlank() }
        val out = w.take(2).joinToString(" ")
        return when {
            out.length <= 3 && w.size > 2 -> titleCase(w.take(3).joinToString(" "))
            Regex("^[A-Z]{2,6}$").matches(out) -> out
            out.isNotBlank() -> titleCase(out)
            else -> titleCase(c.take(20))
        }
    }
}
