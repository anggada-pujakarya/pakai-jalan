package net.pujakarya.pakaijalan.util

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent
import net.pujakarya.pakaijalan.domain.Badges
import net.pujakarya.pakaijalan.domain.FeedItem

object Links {
    /** Opens publisher / brand pages in Chrome Custom Tabs, falling back to any browser. */
    fun open(context: Context, url: String?) {
        if (url.isNullOrBlank()) return
        val fixed = if (url.startsWith("http://") || url.startsWith("https://")) url else "https://$url"
        val uri = runCatching { Uri.parse(fixed) }.getOrNull() ?: return
        try {
            CustomTabsIntent.Builder()
                .setShowTitle(true)
                .build()
                .launchUrl(context, uri)
        } catch (e: ActivityNotFoundException) {
            runCatching {
                context.startActivity(Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
        }
    }

    fun share(context: Context, item: FeedItem) {
        val text = buildString {
            append(item.modelName)
            append(" — ")
            append(if (item.status.name == "RUMOR") "rumor" else "release")
            append(" by ")
            append(item.brandName)
            append(" (")
            append(item.brandCity)
            append(")\n")
            append(Badges.hotLabel(item.metrics.hotScore))
            append(" · ")
            append(Badges.articlesLabel(item.metrics.articleCount))
            val link = item.officialUrl ?: item.sources.firstOrNull()?.url
            if (link != null) {
                append("\n")
                append(link)
            }
            append("\nvia Pakai Jalan")
        }
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, text)
        }
        runCatching { context.startActivity(Intent.createChooser(send, "Share drop")) }
    }
}
