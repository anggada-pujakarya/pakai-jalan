package net.pujakarya.pakaijalan.ui.share

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.net.Uri
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.text.TextUtils
import androidx.core.graphics.drawable.toBitmap
import coil.imageLoader
import coil.request.ImageRequest
import coil.request.SuccessResult
import java.io.File
import java.io.FileOutputStream
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.sin
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.ItemTag
import net.pujakarya.pakaijalan.domain.PriceHistory

/**
 * One card as a 1080×1920 (9:16) Instagram Story picture in the app's three colours (black, acid, off-white):
 * sonar rings + halftone sweep, the shoe on an off-white panel, a price sticker, headline, specs and a
 * clear source credit. Everything important stays inside Instagram's safe zone (~250 px top and bottom).
 */
object StoryCard {
    const val W = 1080
    const val H = 1920
    private const val M = 72f

    private val BLACK = Color.rgb(0x0B, 0x0B, 0x0C)
    private val ACID = Color.rgb(0xD7, 0xFF, 0x1F)
    private val WHITE = Color.rgb(0xF7, 0xF5, 0xEE)
    private val GREY = Color.rgb(0x9A, 0x98, 0x90)

    private val condensed: Typeface = Typeface.create("sans-serif-condensed", Typeface.BOLD)
    private val sans: Typeface = Typeface.create("sans-serif", Typeface.NORMAL)
    private val mono: Typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)

    /** Who to credit: the official store when it's a store card, else the news outlets. */
    fun credit(item: FeedItem): String {
        val names = item.sources.map { it.publisher.ifBlank { hostOf(it.url) } }.filter { it.isNotBlank() }.distinct()
        return names.take(3).joinToString(" · ").ifBlank { hostOf(item.officialUrl.orEmpty()) }
    }

    /** The link for Instagram's Link sticker. */
    fun link(item: FeedItem): String? = item.officialUrl?.takeIf { it.startsWith("http") } ?: item.sources.firstOrNull()?.url

    fun hostOf(url: String): String = runCatching { Uri.parse(url).host?.removePrefix("www.") }.getOrNull().orEmpty()

    private suspend fun loadImage(context: Context, item: FeedItem): Bitmap? {
        for (url in item.images.take(3)) {
            val req = ImageRequest.Builder(context).data(url).allowHardware(false).size(1200).build()
            val r = runCatching { context.imageLoader.execute(req) }.getOrNull()
            if (r is SuccessResult) return r.drawable.toBitmap()
        }
        return null
    }

    suspend fun render(context: Context, item: FeedItem, brandLine: String): Bitmap {
        val image = loadImage(context, item)
        return withContext(Dispatchers.Default) { draw(item, brandLine, image) }
    }

    /** cache/share/<file>.png, shared through the app's FileProvider; only the latest card is kept. */
    suspend fun save(context: Context, bmp: Bitmap): File = withContext(Dispatchers.IO) {
        val dir = File(context.cacheDir, "share").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }
        File(dir, "pakai-jalan-story-${System.currentTimeMillis()}.png").also { f ->
            FileOutputStream(f).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }

    private fun paint(tf: Typeface, size: Float, color: Int) = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = tf; textSize = size; this.color = color
    }

    private fun layout(text: String, p: TextPaint, width: Int, maxLines: Int, spacing: Float = 1.05f): StaticLayout =
        StaticLayout.Builder.obtain(text, 0, text.length, p, width)
            .setAlignment(Layout.Alignment.ALIGN_NORMAL)
            .setLineSpacing(0f, spacing)
            .setIncludePad(false)
            .setMaxLines(maxLines.coerceAtLeast(1))
            .setEllipsize(TextUtils.TruncateAt.END)
            .build()

    private fun Canvas.drawLayout(l: StaticLayout, x: Float, y: Float) {
        save(); translate(x, y); l.draw(this); restore()
    }

    private fun backdrop(c: Canvas) {
        c.drawColor(BLACK)
        val cx = W * 0.82f
        val cy = 360f
        // sonar rings
        val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; color = WHITE }
        listOf(520f to 46, 380f to 30, 240f to 20).forEach { (r, a) ->
            ring.strokeWidth = 5f; ring.alpha = a; c.drawCircle(cx, cy, r, ring)
        }
        // halftone radar sweep (acid dots growing toward the leading edge)
        val dot = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = ACID }
        val lead = Math.toRadians(52.0 - 90)
        var y = cy - 600f
        while (y <= cy + 600f) {
            var x = cx - 600f
            while (x <= cx + 600f) {
                val d = hypot((x - cx).toDouble(), (y - cy).toDouble())
                if (d in 40.0..560.0) {
                    val ang = Math.atan2((y - cy).toDouble(), (x - cx).toDouble())
                    var behind = Math.toDegrees(lead - ang) % 360
                    if (behind < 0) behind += 360
                    if (behind <= 90) {
                        val r = 9f * Math.pow(1 - behind / 90, 1.3).toFloat()
                        if (r >= 1.6f) {
                            dot.alpha = 150
                            c.drawCircle(x, y, r, dot)
                        }
                    }
                }
                x += 26f
            }
            y += 26f
        }
        val arm = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = ACID; strokeWidth = 8f; strokeCap = Paint.Cap.ROUND; alpha = 170 }
        c.drawLine(cx, cy, cx + 560f * cos(lead).toFloat(), cy + 560f * sin(lead).toFloat(), arm)
    }

    private fun pill(c: Canvas, text: String, x: Float, y: Float, bg: Int, fg: Int, size: Float = 34f): Float {
        val p = paint(mono, size, fg).apply { letterSpacing = 0.08f }
        val w = p.measureText(text) + 44f
        val h = size + 30f
        c.drawRoundRect(RectF(x, y, x + w, y + h), h / 2, h / 2, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = bg })
        c.drawText(text, x + 22f, y + h / 2 + size * 0.36f, p)
        return w
    }

    private fun draw(item: FeedItem, brandLine: String, image: Bitmap?): Bitmap {
        val bmp = Bitmap.createBitmap(W, H, Bitmap.Config.ARGB_8888)
        val c = Canvas(bmp)
        backdrop(c)
        val inner = (W - 2 * M).toInt()

        // Top: wordmark + tag
        var y = 250f
        val word = paint(condensed, 64f, ACID).apply { letterSpacing = 0.04f }
        c.drawText("PAKAI JALAN", M, y, word)
        val tag = when (item.tag) {
            ItemTag.PROMO -> "PROMO"
            ItemTag.RUMOR -> "RUMOR"
            else -> "RELEASED"
        }
        val tp = paint(mono, 32f, BLACK)
        val tw = tp.measureText(tag) + 44f
        pill(c, tag, W - M - tw, y - 50f, WHITE, BLACK, 32f)
        y += 36f
        val bl = paint(mono, 30f, WHITE).apply { letterSpacing = 0.06f }
        c.drawText(TextUtils.ellipsize(brandLine.uppercase(), bl, inner.toFloat(), TextUtils.TruncateAt.END).toString(), M, y + 20f, bl)
        y += 62f

        // Shoe on an off-white panel
        val panel = RectF(M, y, W - M, y + 640f)
        c.drawRoundRect(panel, 44f, 44f, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = WHITE })
        if (image != null) {
            val pad = 36f
            val box = RectF(panel.left + pad, panel.top + pad, panel.right - pad, panel.bottom - pad)
            val s = min(box.width() / image.width, box.height() / image.height)
            val w = image.width * s
            val h = image.height * s
            val dst = RectF(box.centerX() - w / 2, box.centerY() - h / 2, box.centerX() + w / 2, box.centerY() + h / 2)
            c.save()
            c.clipRect(panel)
            c.drawBitmap(image, null, dst, Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG))
            c.restore()
        } else {
            val np = paint(condensed, 54f, GREY)
            c.drawText("NO PHOTO YET", panel.centerX() - np.measureText("NO PHOTO YET") / 2, panel.centerY(), np)
        }
        // Price sticker (acid, slightly rotated) over the panel's corner
        val drop = PriceHistory.dropFromPeak(item)
        val sticker = listOfNotNull(item.priceIdr, drop?.let { "▼$it%" }).joinToString("  ")
        if (sticker.isNotBlank()) {
            val sp = paint(condensed, 52f, BLACK)
            val sw = sp.measureText(sticker) + 64f
            c.save()
            c.rotate(-5f, panel.right - sw / 2 - 10f, panel.bottom - 20f)
            val r = RectF(panel.right - sw - 10f, panel.bottom - 70f, panel.right - 10f, panel.bottom + 30f)
            c.drawRoundRect(r, 18f, 18f, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = ACID })
            c.drawRoundRect(r, 18f, 18f, Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 6f; color = BLACK })
            c.drawText(sticker, r.left + 32f, r.centerY() + 19f, sp)
            c.restore()
        }
        y = panel.bottom + 70f

        // Headline
        val hp = paint(condensed, 88f, WHITE)
        var head = layout(item.headline.uppercase(), hp, inner, 3, 0.98f)
        if (head.lineCount >= 3) { hp.textSize = 74f; head = layout(item.headline.uppercase(), hp, inner, 3, 0.98f) }
        c.drawLayout(head, M, y)
        y += head.height + 34f

        // Specs
        val label = paint(mono, 28f, ACID).apply { letterSpacing = 0.1f }
        val value = paint(sans, 36f, WHITE)
        val specs = listOfNotNull(
            (item.releaseDate ?: item.rumorDate)?.let { (if (item.tag == ItemTag.RUMOR) "EXPECTED" else "RELEASE") to it },
            item.sizesAvailable?.let { "SIZES" to it },
            item.promoNote?.let { "DEAL" to it },
            "STATUS" to item.confidence.label,
        )
        val footerTop = H - 400f
        for ((k, v) in specs) {
            if (y > footerTop - 70f) break
            c.drawText(k, M, y + 30f, label)
            val l = layout(v, value, inner - 240, 2, 1.0f)
            c.drawLayout(l, M + 240f, y - 4f)
            y += maxOf(56f, l.height + 18f)
        }

        // Source credit
        var fy = footerTop
        c.drawLine(M, fy, W - M, fy, Paint().apply { color = WHITE; alpha = 60; strokeWidth = 2f })
        fy += 48f
        c.drawText("SOURCE", M, fy, label)
        fy += 14f
        val src = layout(credit(item).ifBlank { "—" }, paint(condensed, 40f, WHITE), inner, 2, 1.0f)
        c.drawLayout(src, M, fy)
        fy += src.height + 18f
        val note = layout("Spotted on Pakai Jalan · credit: the brand & the source", paint(sans, 26f, GREY), inner, 1, 1.1f)
        c.drawLayout(note, M, fy)
        return bmp
    }
}
