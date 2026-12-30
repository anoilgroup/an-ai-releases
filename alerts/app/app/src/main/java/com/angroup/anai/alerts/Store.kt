package com.angroup.anai.alerts

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import org.json.JSONArray
import org.json.JSONObject

/** Everything the app keeps on the phone. Passwords and sign-in tokens go to encrypted storage. */
class Store(ctx: Context) {
    private val secret: SharedPreferences = try {
        val mk = MasterKey.Builder(ctx).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
        EncryptedSharedPreferences.create(ctx, "anai_secret", mk,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM)
    } catch (e: Exception) {
        ctx.getSharedPreferences("anai_secret_plain", Context.MODE_PRIVATE)
    }
    private val st: SharedPreferences = ctx.getSharedPreferences("anai_state", Context.MODE_PRIVATE)

    // ---- central account (AN CENTRAL ONE) -> database keys
    var centralEmail: String
        get() = st.getString("central_email", "") ?: ""
        set(v) = st.edit().putString("central_email", v).apply()
    var centralRt: String
        get() = secret.getString("central_rt", "") ?: ""
        set(v) = secret.edit().putString("central_rt", v).apply()
    var keysJson: String
        get() = secret.getString("keys", "{}") ?: "{}"
        set(v) = secret.edit().putString("keys", v).apply()

    fun dbKey(projectId: String): String = try {
        JSONObject(keysJson).optJSONObject(projectId)?.optString("key", "") ?: ""
    } catch (e: Exception) { "" }

    // ---- mailboxes: [{id, company, user, pass}]
    data class Box(val id: String, val company: String, val user: String, val pass: String) {
        val yahoo get() = Regex("@(yahoo|ymail|rocketmail)\\.", RegexOption.IGNORE_CASE).containsMatchIn(user)
        val host get() = if (yahoo) "imap.mail.yahoo.com" else "imap.gmail.com"
    }

    fun boxes(): List<Box> = try {
        val a = JSONArray(secret.getString("boxes", "[]") ?: "[]")
        (0 until a.length()).map { a.getJSONObject(it) }.map { Box(it.optString("id"), it.optString("company"), it.optString("user"), it.optString("pass")) }
    } catch (e: Exception) { emptyList() }

    fun saveBoxes(l: List<Box>) {
        val a = JSONArray()
        l.forEach { a.put(JSONObject().put("id", it.id).put("company", it.company).put("user", it.user).put("pass", it.pass)) }
        secret.edit().putString("boxes", a.toString()).apply()
    }

    // ---- settings
    var voice: Boolean
        get() = st.getBoolean("voice", true)
        set(v) = st.edit().putBoolean("voice", v).apply()
    var loudVoice: Boolean
        get() = st.getBoolean("loud", true)
        set(v) = st.edit().putBoolean("loud", v).apply()
    var everyMin: Int
        get() = st.getInt("every", 15)
        set(v) = st.edit().putInt("every", v).apply()
    var watchLedger: Boolean
        get() = st.getBoolean("w_ledger", true)
        set(v) = st.edit().putBoolean("w_ledger", v).apply()
    var watchPetro: Boolean
        get() = st.getBoolean("w_petro", true)
        set(v) = st.edit().putBoolean("w_petro", v).apply()
    var watchStation: Boolean
        get() = st.getBoolean("w_station", true)
        set(v) = st.edit().putBoolean("w_station", v).apply()

    // ---- what has been seen already (so only new things are announced)
    fun get(k: String, d: String = ""): String = st.getString(k, d) ?: d
    fun put(k: String, v: String) = st.edit().putString(k, v).apply()

    fun seenSet(k: String): MutableSet<String> = try {
        val a = JSONArray(get(k, "[]")); (0 until a.length()).map { a.getString(it) }.toMutableSet()
    } catch (e: Exception) { mutableSetOf() }

    fun saveSeen(k: String, s: Collection<String>) {
        val a = JSONArray(); s.toList().takeLast(400).forEach { a.put(it) }; put(k, a.toString())
    }

    // ---- recent alerts shown in the app
    fun alerts(): List<JSONObject> = try {
        val a = JSONArray(get("alerts", "[]")); (0 until a.length()).map { a.getJSONObject(it) }
    } catch (e: Exception) { emptyList() }

    fun addAlerts(l: List<Alert>) {
        if (l.isEmpty()) return
        val now = System.currentTimeMillis()
        val old = alerts(); val have = old.map { it.optString("t") + "|" + it.optString("s") }.toMutableSet()
        val add = l.filter { have.add(it.title + "|" + it.body) }.map { JSONObject().put("t", it.title).put("s", it.body).put("at", if (it.at > 0) it.at else now).put("q", it.quiet) }
        val all = (add + old).sortedByDescending { it.optLong("at") }
        val a = JSONArray(); all.take(120).forEach { a.put(it) }; put("alerts", a.toString())
    }

    /** after an update that changes how "today" is collected: start fresh once */
    fun reseedIfNeeded() {
        if (get("seed_v") == "3") return
        listOf("seeded_ledger", "seeded_station", "seeded_pb", "seen_ledger", "seen_station", "seen_pb", "pb_exported").forEach { put(it, "") }
        boxes().forEach { put("uid_${it.id}", "") }
        put("seed_v", "3")
    }
}

data class Alert(val title: String, val body: String, val say: String, val quiet: Boolean = false, val at: Long = 0L)
