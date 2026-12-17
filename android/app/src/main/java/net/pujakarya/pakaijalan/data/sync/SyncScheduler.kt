package net.pujakarya.pakaijalan.data.sync

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.Duration
import java.time.ZonedDateTime
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.flow.first
import net.pujakarya.pakaijalan.MainActivity
import net.pujakarya.pakaijalan.PakaiJalanApplication
import net.pujakarya.pakaijalan.R
import net.pujakarya.pakaijalan.data.local.SyncLogEntry
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.SizeAlerts
import net.pujakarya.pakaijalan.domain.SyncDiff
import net.pujakarya.pakaijalan.domain.UpdateSchedule

/** Automatic updates at 07:00 and 19:00 Jakarta time (approximately: Android may delay them a little). */
object SyncScheduler {
    private const val WORK = "scheduled-sync"

    fun ensure(context: Context, replace: Boolean = false) {
        val next = UpdateSchedule.nextAutoRun(ZonedDateTime.now())
        val delay = Duration.between(ZonedDateTime.now(), next).toMillis().coerceAtLeast(0)
        val req = OneTimeWorkRequestBuilder<SyncWorker>()
            .setInitialDelay(delay, TimeUnit.MILLISECONDS)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(
            WORK, if (replace) ExistingWorkPolicy.REPLACE else ExistingWorkPolicy.KEEP, req,
        )
    }
}

class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val c = (applicationContext as PakaiJalanApplication).container
        try {
            if (c.repository.snapshot.value.items.isEmpty()) c.repository.loadLocal()
            val before = c.repository.snapshot.value
            val after = c.repository.refresh().getOrNull()
            if (after != null) {
                val report = SyncDiff.compute(before, after, System.currentTimeMillis())
                c.syncLog.add(SyncLogEntry(report.atMillis, listOf("Automatic update") + report.lines()))
                val items = after.radarItems
                val settings = c.alertStore.settings.first()
                val hits = SizeAlerts.newMatches(items, c.alertStore.seen(), settings)
                c.alertStore.markSeen(items.map { it.id })
                if (hits.isNotEmpty()) SizeAlertNotifier.show(applicationContext, hits, settings.summary())
            }
        } finally {
            // chain the next slot (07:00 → 19:00 → 07:00 ...)
            SyncScheduler.ensure(applicationContext, replace = true)
        }
        return Result.success()
    }
}

object SizeAlertNotifier {
    const val CHANNEL = "size_alerts"
    const val EXTRA_ITEM = "open_item"

    fun show(context: Context, hits: List<FeedItem>, sizes: String) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) return
        val nm = context.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, "Size alerts", NotificationManager.IMPORTANCE_DEFAULT))
        val first = hits.first()
        val open = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(EXTRA_ITEM, first.id)
        }
        val pi = PendingIntent.getActivity(context, 7, open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val title = if (hits.size == 1) "New in your size: ${first.headline}" else "${hits.size} new drops in your size"
        val lines = hits.take(5).joinToString("\n") { "• ${it.headline} (${it.sizesAvailable})" }
        val n = NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_footprint)
            .setContentTitle(title)
            .setContentText("Your sizes: $sizes")
            .setStyle(NotificationCompat.BigTextStyle().bigText(lines + "\nYour sizes: $sizes"))
            .setContentIntent(pi)
            .setAutoCancel(true)
            .build()
        runCatching { NotificationManagerCompat.from(context).notify(4601, n) }
    }
}
