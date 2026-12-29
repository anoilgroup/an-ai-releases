package com.angroup.anai.alerts

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Runs every 15–60 minutes in the background (Android decides the exact moment), even when the app is closed. */
class CheckWorker(ctx: Context, p: WorkerParameters) : CoroutineWorker(ctx, p) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        Checker.runAll(applicationContext)
        Result.success()
    }
}

object Checker {
    @Volatile private var busy = false

    fun runAll(ctx: Context): List<Alert> {
        if (busy) return emptyList(); busy = true
        val s = Store(ctx); val all = mutableListOf<Alert>(); val errs = mutableListOf<String>()
        try {
            s.reseedIfNeeded()
            if (s.centralRt.isNotEmpty() && (s.dbKey(Net.STATION).isEmpty() || s.dbKey(Net.CREDIT).isEmpty())) try { Net.loadKeys(s) } catch (e: Exception) { errs += "Keys: ${e.message}" }
            for (b in s.boxes()) try { all += Checks.mail(s, b) } catch (e: Exception) { errs += "${b.user}: ${e.message ?: e.javaClass.simpleName}" }
            if (s.centralRt.isNotEmpty()) {
                if (s.watchLedger) try { all += Checks.ledger(s); s.put("cr_ok", System.currentTimeMillis().toString()) } catch (e: Exception) { errs += "Credit Ledger: ${e.message}" }
                if (s.watchStation) try { all += Checks.station(s); s.put("st_ok", System.currentTimeMillis().toString()) } catch (e: Exception) { errs += "A.N PETROLEUM: ${e.message}" }
            }
            if (s.watchPetro) try { all += PetroByte.check(s) } catch (e: Exception) { errs += "Petro Byte: ${e.message}" }
            s.addAlerts(all)
            s.put("last_check", System.currentTimeMillis().toString())
            s.put("last_errors", errs.joinToString("\n"))
            val loud = all.filter { !it.quiet }          // only brand-new updates ring and speak; today's earlier items just fill the list
            Notify.show(ctx, loud)
            if (s.voice && loud.isNotEmpty()) Notify.speak(ctx, loud.take(6).map { it.say })
        } finally { busy = false }
        return all.filter { !it.quiet }
    }

    fun schedule(ctx: Context, replace: Boolean = false) {
        val s = Store(ctx)
        val req = PeriodicWorkRequestBuilder<CheckWorker>(maxOf(15, s.everyMin).toLong(), TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
        WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("anai-check", if (replace) ExistingPeriodicWorkPolicy.UPDATE else ExistingPeriodicWorkPolicy.KEEP, req)
    }

    fun now(ctx: Context) {
        WorkManager.getInstance(ctx).enqueueUniqueWork("anai-now", ExistingWorkPolicy.KEEP, OneTimeWorkRequestBuilder<CheckWorker>().build())
    }
}

object Notify {
    private const val CH = "anai_alerts"

    fun channel(ctx: Context) {
        if (Build.VERSION.SDK_INT >= 26) {
            val c = NotificationChannel(CH, "Bank & business alerts", NotificationManager.IMPORTANCE_HIGH).apply { description = "Bank credits, invoices, credit ledger and station entries" }
            ctx.getSystemService(NotificationManager::class.java).createNotificationChannel(c)
        }
    }

    fun show(ctx: Context, l: List<Alert>) {
        if (l.isEmpty()) return
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        channel(ctx)
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
        val nm = NotificationManagerCompat.from(ctx)
        var id = (System.currentTimeMillis() / 1000 % 100000).toInt()
        try {
            for (a in l.take(12)) {
                nm.notify(id++, NotificationCompat.Builder(ctx, CH).setSmallIcon(R.drawable.ic_stat).setContentTitle(a.title).setContentText(a.body)
                    .setStyle(NotificationCompat.BigTextStyle().bigText(a.body)).setPriority(NotificationCompat.PRIORITY_HIGH)
                    .setGroup("anai").setAutoCancel(true).setContentIntent(open).build())
            }
            if (l.size > 1) nm.notify(1, NotificationCompat.Builder(ctx, CH).setSmallIcon(R.drawable.ic_stat).setContentTitle("A.N AI · ${l.size} new alerts")
                .setGroup("anai").setGroupSummary(true).setAutoCancel(true).setContentIntent(open).build())
        } catch (e: SecurityException) { }
    }

    /** Reads the alerts aloud on the NOTIFICATION volume (media volume is often off), louder if "Loud voice" is on. */
    fun speak(ctx: Context, lines: List<String>) {
        val st = Store(ctx)
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as android.media.AudioManager
        val stream = android.media.AudioManager.STREAM_NOTIFICATION
        val before = am.getStreamVolume(stream); var raised = false
        val ready = CountDownLatch(1); val done = CountDownLatch(1)
        var tts: TextToSpeech? = null
        var focus: android.media.AudioFocusRequest? = null
        tts = TextToSpeech(ctx.applicationContext) { ok -> if (ok != TextToSpeech.SUCCESS) done.countDown(); ready.countDown() }
        try {
            if (!ready.await(10, TimeUnit.SECONDS)) return
            val t = tts ?: return
            // Indian English if the phone has it, otherwise any English voice, otherwise the phone's default
            val langs = listOf(Locale("en", "IN"), Locale.UK, Locale.US, Locale.getDefault())
            langs.firstOrNull { val r = t.setLanguage(it); r != TextToSpeech.LANG_MISSING_DATA && r != TextToSpeech.LANG_NOT_SUPPORTED }
            t.setSpeechRate(0.95f)
            val attrs = android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_NOTIFICATION_EVENT)
                .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH).build()
            t.setAudioAttributes(attrs)
            if (st.loudVoice) try {
                val max = am.getStreamMaxVolume(stream); val want = maxOf(before, (max * 0.9).toInt())
                if (want > before) { am.setStreamVolume(stream, want, 0); raised = true }
            } catch (e: SecurityException) { }        // Do Not Disturb: leave the volume alone
            if (Build.VERSION.SDK_INT >= 26) {
                focus = android.media.AudioFocusRequest.Builder(android.media.AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK).setAudioAttributes(attrs).build()
                am.requestAudioFocus(focus)
            }
            t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(id: String?) {}
                override fun onDone(id: String?) { if (id == "last") done.countDown() }
                @Deprecated("old") override fun onError(id: String?) { done.countDown() }
            })
            Thread.sleep(1500)                     // let the notification sound finish first
            val p = android.os.Bundle().apply { putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, stream); putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, 1f) }
            lines.forEachIndexed { i, x -> t.speak(x, TextToSpeech.QUEUE_ADD, p, if (i == lines.lastIndex) "last" else "u$i") }
            done.await(15L * lines.size + 10, TimeUnit.SECONDS)
        } catch (e: Exception) {
        } finally {
            try { tts?.shutdown() } catch (e: Exception) {}
            if (raised) try { am.setStreamVolume(stream, before, 0) } catch (e: Exception) {}
            if (Build.VERSION.SDK_INT >= 26) focus?.let { try { am.abandonAudioFocusRequest(it) } catch (e: Exception) {} }
        }
    }
}
