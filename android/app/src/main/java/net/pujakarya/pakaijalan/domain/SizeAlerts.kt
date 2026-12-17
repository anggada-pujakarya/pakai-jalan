package net.pujakarya.pakaijalan.domain

/** Sizes the user wants to hear about (EU numbers and/or foot length in cm). */
data class SizeAlertSettings(
    val enabled: Boolean = false,
    val eu: Set<Double> = emptySet(),
    val cm: Set<Double> = emptySet(),
) {
    val isActive: Boolean get() = enabled && (eu.isNotEmpty() || cm.isNotEmpty())

    fun summary(): String {
        val parts = eu.sorted().map { "EU ${fmt(it)}" } + cm.sorted().map { "${fmt(it)} cm" }
        return if (parts.isEmpty()) "No sizes picked" else parts.joinToString(", ")
    }

    companion object {
        fun fmt(v: Double): String = if (v % 1.0 == 0.0) v.toInt().toString() else v.toString()
    }
}

object SizeAlerts {
    private val NUM = Regex("""(?<![\d.])(\d{1,2}(?:[.,]5)?)(?![\d])""")

    /** Listed size range in EU (CM ranges converted), or null when the text has no shoe sizes. */
    fun rangeEu(sizes: String?): ClosedFloatingPointRange<Double>? {
        val s = sizes?.uppercase()?.trim().orEmpty()
        if (s.isEmpty()) return null
        val nums = NUM.findAll(s).mapNotNull { it.groupValues[1].replace(',', '.').toDoubleOrNull() }.toList()
        val eu = when {
            "CM" in s -> nums.filter { it in 15.0..36.0 }.map(BigFit::estimateEu)
            s.startsWith("US") -> nums.filter { it in 3.0..16.0 }.map { it + 34.0 }
            s.startsWith("UK") -> nums.filter { it in 2.0..15.0 }.map { it + 34.5 }
            else -> nums.filter { it in 33.0..52.0 }
        }
        if (eu.isEmpty()) return null
        return eu.min()..eu.max()
    }

    /** Does this card list one of the wanted sizes? */
    fun matches(item: FeedItem, s: SizeAlertSettings): Boolean {
        val r = rangeEu(item.sizesAvailable) ?: return false
        val wanted = s.eu + s.cm.map(BigFit::estimateEu)
        return wanted.any { it in r }
    }

    /** Cards not seen before that list a wanted size (first run: nothing, everything just becomes "seen"). */
    fun newMatches(items: List<FeedItem>, seen: Set<String>, s: SizeAlertSettings): List<FeedItem> =
        if (seen.isEmpty() || !s.isActive) emptyList() else items.filter { it.id !in seen && matches(it, s) }
}

/** Price points from the store memory: lowest seen, change since the first and the highest price. */
object PriceHistory {
    fun lowest(item: FeedItem): Long? = item.priceHistory.minOfOrNull { it.second }

    /** % below the highest price seen (positive = cheaper now), when the price moved at least once. */
    fun dropFromPeak(item: FeedItem): Int? {
        val h = item.priceHistory
        if (h.size < 2) return null
        val peak = h.maxOf { it.second }
        val now = h.last().second
        if (peak <= 0 || now >= peak) return null
        return ((peak - now) * 100 / peak).toInt()
    }

    fun atLowest(item: FeedItem): Boolean = item.priceHistory.size >= 2 && item.priceHistory.last().second == lowest(item)

    fun rupiah(v: Long): String = "Rp " + "%,d".format(v).replace(',', '.')
}
