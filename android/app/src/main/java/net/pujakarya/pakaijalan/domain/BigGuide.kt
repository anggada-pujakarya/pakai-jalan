package net.pujakarya.pakaijalan.domain

import kotlin.math.ceil
import kotlin.math.floor
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonPrimitive

/** One size-chart point from the big-size index: EU size → length in cm, and what was measured. */
data class CmPoint(val eu: Double, val cm: Double, val basis: String) {
    /** Estimated foot length: insoles run ~1 cm longer than the foot, outsoles ~1.5 cm. */
    val footCm: Double
        get() = when (basis) {
            "insole" -> cm - 1.0
            "outsole" -> cm - 1.5
            else -> cm
        }
}

data class GuideBrand(
    val id: String,
    val name: String,
    val group: String,
    val maxEu: Double,
    val range: String,
    /** RTW, PO, MTO, BESPOKE, LOTTERY */
    val buy: List<String>,
    val models: String?,
    val price: String?,
    val where: List<Pair<String, String>>,
    val note: String?,
    val cm: List<CmPoint>,
) {
    val maxLabel: String get() = "EU " + if (maxEu % 1.0 == 0.0) maxEu.toInt().toString() else maxEu.toString()
}

/** GET IT BIG reference: the owner's Indonesian Big-Size Footwear Index (bigsize_index.json). */
data class BigGuide(
    val source: String,
    val asOf: String?,
    val groups: List<Pair<String, String>>,
    val brands: List<GuideBrand>,
    val cappedAt45: Set<String>,
    val cappedNotes: Map<String, String>,
    val warnings: List<String>,
) {
    private val byId by lazy { brands.associateBy { it.id } }

    fun brand(id: String?): GuideBrand? = id?.let { byId[it] }

    val isEmpty: Boolean get() = brands.isEmpty()

    /** Short note for a card of this brand in GET IT BIG, or null. */
    fun cardNote(brandId: String?): String? {
        if (brandId == null) return null
        cappedNotes[brandId]?.let { return it }
        if (brandId in cappedAt45) return "This brand stops at EU 45"
        return brand(brandId)?.let { "Goes up to ${it.maxLabel} · ${it.buy.joinToString(" / ") { b -> BigFit.buyLabel(b) }}" }
    }

    companion object {
        val EMPTY = BigGuide("", null, emptyList(), emptyList(), emptySet(), emptyMap(), emptyList())
        private val json = Json { ignoreUnknownKeys = true; isLenient = true }

        fun parse(text: String?): BigGuide {
            if (text.isNullOrBlank()) return EMPTY
            val r = runCatching { json.parseToJsonElement(text) as? JsonObject }.getOrNull() ?: return EMPTY
            val groups = (r["groups"] as? JsonObject)?.map { (k, v) -> k to ((v as? JsonPrimitive)?.content ?: k) }.orEmpty()
            val brands = r.arr("brands")?.mapNotNull { el ->
                val o = el as? JsonObject ?: return@mapNotNull null
                GuideBrand(
                    id = o.str("id") ?: return@mapNotNull null,
                    name = o.str("name") ?: return@mapNotNull null,
                    group = o.str("group") ?: "athletic",
                    maxEu = o.double("max_eu") ?: return@mapNotNull null,
                    range = o.str("range") ?: "",
                    buy = o.strList("buy"),
                    models = o.str("models"),
                    price = o.str("price"),
                    where = o.arr("where")?.mapNotNull { w ->
                        val a = w as? JsonArray ?: return@mapNotNull null
                        val label = (a.getOrNull(0) as? JsonPrimitive)?.content ?: return@mapNotNull null
                        val url = (a.getOrNull(1) as? JsonPrimitive)?.content?.takeIf { it.startsWith("https://") }
                            ?: return@mapNotNull null
                        label to url
                    }.orEmpty(),
                    note = o.str("note"),
                    cm = o.arr("cm")?.mapNotNull { p ->
                        val a = p as? JsonArray ?: return@mapNotNull null
                        val eu = a.getOrNull(0)?.jsonPrimitive?.doubleOrNull ?: return@mapNotNull null
                        val cm = a.getOrNull(1)?.jsonPrimitive?.doubleOrNull ?: return@mapNotNull null
                        CmPoint(eu, cm, (a.getOrNull(2) as? JsonPrimitive)?.content ?: "cm")
                    }.orEmpty(),
                )
            }.orEmpty()
            val capped = r.obj("capped_at_45")
            return BigGuide(
                source = r.str("source") ?: "",
                asOf = r.str("as_of"),
                groups = groups,
                brands = brands,
                cappedAt45 = capped?.strList("brands")?.toSet().orEmpty(),
                cappedNotes = capped?.obj("exceptions")?.mapNotNull { (k, v) -> (v as? JsonPrimitive)?.content?.let { k to it } }
                    ?.toMap().orEmpty(),
                warnings = r.strList("warnings"),
            )
        }
    }
}

/** "My foot is __ cm": which big-size brands should fit, and which size to pick where a chart exists. */
object BigFit {
    data class Match(val brand: GuideBrand, val suggestedEu: Double?, val chartCm: Double?, val fits: Boolean)

    /** Generic EU estimate from foot length (Paris point incl. ~1.5 cm toe room), floored to half sizes. */
    fun estimateEu(footCm: Double): Double = floor(1.5 * (footCm + 1.5) * 2) / 2

    fun buyLabel(code: String): String = when (code) {
        "RTW" -> "ready stock"
        "PO" -> "pre-order"
        "MTO" -> "made to order"
        "BESPOKE" -> "bespoke"
        "LOTTERY" -> "IG lottery"
        else -> code.lowercase()
    }

    fun match(guide: BigGuide, footCm: Double): List<Match> {
        val need = estimateEu(footCm)
        return guide.brands.map { b ->
            // smallest charted size whose foot length covers this foot
            val chart = b.cm.filter { it.footCm >= footCm - 0.05 }.minByOrNull { it.eu }
            val custom = b.buy.any { it == "BESPOKE" }
            when {
                chart != null -> Match(b, chart.eu, chart.footCm, chart.eu <= b.maxEu || custom)
                b.cm.isNotEmpty() -> {
                    // beyond the chart: ~1.5 EU per extra cm from the biggest charted size
                    val top = b.cm.maxBy { it.footCm }
                    val needed = top.eu + (footCm - top.footCm) * 1.5
                    val fits = b.maxEu >= needed - 0.25 || custom
                    Match(b, if (fits) ceil(needed) else null, null, fits)
                }
                else -> Match(b, null, null, b.maxEu >= need || custom)
            }
        }.sortedWith(
            compareByDescending<Match> { it.fits }
                .thenByDescending { it.suggestedEu != null }
                .thenBy { if (it.brand.buy.contains("RTW")) 0 else 1 }
                .thenByDescending { it.brand.maxEu },
        )
    }
}
