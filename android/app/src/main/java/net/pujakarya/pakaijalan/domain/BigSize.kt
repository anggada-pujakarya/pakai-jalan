package net.pujakarya.pakaijalan.domain

/**
 * GET IT BIG: shoes listed up to EU 45–50 (foot length 29–35 cm).
 *
 * Reads the size text the crawler or a suggestion gave ("EU 39 - 46", "CM 25 - 30", "US 7 - 12",
 * "UK 6 - 11", "40, 41, 45") and works out the largest size in EU terms.
 */
object BigSize {
    const val MIN_EU = 45.0
    const val MIN_CM = 29.0

    /** Minimum-size filter chips. */
    val FILTERS = listOf(45, 46, 47, 48)

    private val NUM = Regex("""(?<![\d.])(\d{1,2}(?:[.,]5)?)(?![\d])""")

    /** Largest listed size converted to EU, or null when the text has no shoe sizes (S/M/L, blank...). */
    fun maxEu(sizes: String?): Double? {
        val s = sizes?.uppercase()?.trim().orEmpty()
        if (s.isEmpty()) return null
        val nums = NUM.findAll(s).mapNotNull { it.groupValues[1].replace(',', '.').toDoubleOrNull() }.toList()
        if (nums.isEmpty()) return null
        return when {
            "CM" in s -> nums.filter { it in 15.0..36.0 }.maxOrNull()?.let(::cmToEu)
            s.startsWith("US") -> nums.filter { it in 3.0..16.0 }.maxOrNull()?.let { it + 34.0 }
            s.startsWith("UK") -> nums.filter { it in 2.0..15.0 }.maxOrNull()?.let { it + 34.5 }
            else -> nums.filter { it in 33.0..52.0 }.maxOrNull()
        }
    }

    /** Foot length in cm → EU (29 cm ≈ EU 45). */
    fun cmToEu(cm: Double): Double = 45.0 + (cm - 29.0) * 1.5

    /** Every card (Radar + Other Local) listed up to [minEu] or bigger, sorted. */
    fun list(all: List<FeedItem>, minEu: Int, sort: SortOrder): List<FeedItem> =
        FeedFilters.sort(all.filter { isBig(it, minEu) }, sort)

    fun isBig(item: FeedItem, minEu: Int = MIN_EU.toInt()): Boolean = (maxEu(item.sizesAvailable) ?: 0.0) >= minEu

    /** "Up to EU 46" for the card / header. */
    fun label(item: FeedItem): String? = maxEu(item.sizesAvailable)?.let { v ->
        "Up to EU " + if (v % 1.0 == 0.0) v.toInt().toString() else v.toString()
    }
}
