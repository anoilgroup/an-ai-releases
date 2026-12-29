package com.angroup.anai.alerts

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

object Net {
    const val CENTRAL_KEY = "AIzaSyCZvbheWipS5FH03ed5uyvm4Y7nG5PZSmk"   // public web config of "AN CENTRAL ONE"
    const val CENTRAL_PROJECT = "an-central-one"
    const val STATION = "dibrptidphmsrjslldpk"   // A.N PETROLEUM station app (Supabase)
    const val CREDIT = "kjpogexyiobefuewatev"    // Credit Ledger (Supabase)

    class HttpErr(val code: Int, msg: String) : Exception(msg)

    fun http(url: String, method: String = "GET", headers: Map<String, String> = emptyMap(), body: String? = null, contentType: String = "application/json"): Pair<Int, String> {
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = method; c.connectTimeout = 20000; c.readTimeout = 30000
        headers.forEach { (k, v) -> c.setRequestProperty(k, v) }
        if (body != null) {
            c.doOutput = true; c.setRequestProperty("Content-Type", contentType)
            c.outputStream.use { it.write(body.toByteArray()) }
        }
        val code = c.responseCode
        val txt = (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
        c.disconnect()
        return code to txt
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    /** Sign in once with the central account; keeps only the refresh token. */
    fun centralSignIn(store: Store, email: String, password: String) {
        val (code, txt) = http("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=$CENTRAL_KEY", "POST",
            body = JSONObject().put("email", email.trim()).put("password", password).put("returnSecureToken", true).toString())
        if (code >= 300) {
            val m = try { JSONObject(txt).getJSONObject("error").getString("message") } catch (e: Exception) { "Sign-in failed" }
            throw Exception(m.replace("_", " ").lowercase().replaceFirstChar { it.uppercase() })
        }
        val j = JSONObject(txt)
        store.centralEmail = email.trim(); store.centralRt = j.getString("refreshToken")
        loadKeys(store, j.getString("idToken"))
    }

    fun centralToken(store: Store): String {
        if (store.centralRt.isEmpty()) throw Exception("Sign in to the central account first")
        val (code, txt) = http("https://securetoken.googleapis.com/v1/token?key=$CENTRAL_KEY", "POST",
            body = "grant_type=refresh_token&refresh_token=" + enc(store.centralRt), contentType = "application/x-www-form-urlencoded")
        if (code >= 300) throw Exception("Central sign-in expired — sign in again")
        val j = JSONObject(txt)
        store.centralRt = j.optString("refresh_token", store.centralRt)
        return j.getString("id_token")
    }

    /** private/webkeys holds the station / Credit Ledger read keys (put there by the A.N AI desktop app). */
    fun loadKeys(store: Store, idToken: String? = null) {
        val tok = idToken ?: centralToken(store)
        val (code, txt) = http("https://firestore.googleapis.com/v1/projects/$CENTRAL_PROJECT/databases/(default)/documents/private/webkeys",
            headers = mapOf("Authorization" to "Bearer $tok"))
        if (code == 404) throw Exception("The desktop app has not sent the database keys yet")
        if (code >= 300) throw Exception("Database keys not readable ($code)")
        val json = JSONObject(txt).getJSONObject("fields").getJSONObject("json").getString("stringValue")
        store.keysJson = json
    }

    fun supa(project: String, key: String, path: String): String {
        val (code, txt) = http("https://$project.supabase.co/rest/v1/$path", headers = mapOf("apikey" to key, "Authorization" to "Bearer $key"))
        if (code >= 300) throw HttpErr(code, "Database $code")
        return txt
    }
}
