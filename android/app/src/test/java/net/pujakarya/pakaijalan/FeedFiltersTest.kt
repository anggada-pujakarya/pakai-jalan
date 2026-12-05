package net.pujakarya.pakaijalan

import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.Badges
import net.pujakarya.pakaijalan.domain.BrandDirectory
import net.pujakarya.pakaijalan.domain.BrandEntry
import net.pujakarya.pakaijalan.domain.DateFormats
import net.pujakarya.pakaijalan.domain.FeedFilters
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.Metrics
import net.pujakarya.pakaijalan.domain.RadarFilters
import net.pujakarya.pakaijalan.domain.ReleaseStatus
import net.pujakarya.pakaijalan.domain.SearchEngine
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.domain.StatusFilter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class FeedFiltersTest {

    private fun item(
        id: String,
        category: String = "Sneakers & Running",
        status: ReleaseStatus = ReleaseStatus.CONFIRMED_RELEASE,
        hot: Double = 50.0,
        articles: Int = 1,
        sortDate: String = "2026-12-01",
        materials: List<String> = emptyList(),
        brandId: String = "kanky",
        city: String = "Bandung",
        release: String? = sortDate,
        rumor: String? = null,
    ) = FeedItem(
        id = id, brandId = brandId, brandName = brandId.replaceFirstChar { it.uppercase() }, brandRank = 17,
        brandRankLabel = "#17", brandCity = city, isTop100 = true, verifiedOrigin = "top_100_verified",
        category = category, modelName = "Model $id", status = status, releaseDate = release, rumorDate = rumor,
        sortDate = sortDate, discoveredAt = sortDate, summary = "", images = emptyList(), materials = materials,
        sizesAvailable = null, priceIdr = null, metrics = Metrics(articleCount = articles, hotScore = hot),
        officialUrl = null, sources = emptyList(), anticipationLabel = null, lastUpdated = null,
    )

    private val items = listOf(
        item("a", hot = 90.0, articles = 2, sortDate = "2026-11-01"),
        item("b", category = "Outdoor & Mountain", hot = 40.0, articles = 9, sortDate = "2026-12-03", materials = listOf("Vibram Outsole")),
        item("c", category = "Safety Shoes", status = ReleaseStatus.RUMOR, hot = 70.0, sortDate = "2026-12-04", release = null),
        item("d", brandId = "brodo", category = "Formal/Dress", hot = 10.0, sortDate = "2026-10-01", materials = listOf("Horween / Shell Cordovan"), city = "Jakarta"),
    )

    @Test
    fun sortsByHotScoreByDefault() {
        assertEquals(listOf("a", "c", "b", "d"), FeedFilters.apply(items, RadarFilters()).map { it.id })
    }

    @Test
    fun sortsByNewestAndMostArticles() {
        assertEquals(listOf("c", "b", "a", "d"), FeedFilters.apply(items, RadarFilters(sort = SortOrder.NEWEST)).map { it.id })
        assertEquals("b", FeedFilters.apply(items, RadarFilters(sort = SortOrder.MOST_ARTICLES)).first().id)
    }

    @Test
    fun shortCategoryChipsMapToCrawlerCategories() {
        assertEquals(listOf("b"), FeedFilters.apply(items, RadarFilters(category = "Outdoor")).map { it.id })
        assertEquals(listOf("c"), FeedFilters.apply(items, RadarFilters(category = "Safety")).map { it.id })
    }

    @Test
    fun filtersByStatusAndBrand() {
        assertEquals(listOf("c"), FeedFilters.apply(items, RadarFilters(status = StatusFilter.RUMORS)).map { it.id })
        assertEquals(3, FeedFilters.apply(items, RadarFilters(status = StatusFilter.RELEASES)).size)
        assertEquals(listOf("d"), FeedFilters.apply(items, RadarFilters(brandId = "brodo")).map { it.id })
    }

    @Test
    fun searchMatchesMaterialsCitiesAndIsAccentInsensitive() {
        assertEquals(listOf("b"), SearchEngine.search(items, "vibram").map { it.id })
        assertEquals(listOf("d"), SearchEngine.search(items, "Cordovan jakarta").map { it.id })
        assertEquals(listOf("c"), SearchEngine.search(items, "rumor").map { it.id })
        assertTrue(SearchEngine.search(items, "   ").isEmpty())
        assertEquals(listOf("b"), SearchEngine.search(items, "VÍBRAM").map { it.id })
    }

    @Test
    fun statusBadgeText() {
        val today = LocalDate.of(2026, 12, 5)
        assertEquals("RELEASE · 1 Nov 2026", Badges.statusLine(items[0], today))
        assertEquals("RUMOR", Badges.statusLine(items[2], today))
        val upcoming = item("u", release = "2026-12-20")
        assertEquals("DROPS · 20 Dec 2026", Badges.statusLine(upcoming, today))
        val monthOnly = item("m", release = "Feb 2026")
        assertEquals("RELEASE · Feb 2026", Badges.statusLine(monthOnly, today))
    }

    @Test
    fun datesAndTiers() {
        assertEquals("15 Feb 2026", DateFormats.pretty("2026-02-15"))
        assertEquals("Feb 2026", DateFormats.pretty("Feb 2026"))
        assertEquals(1, BrandDirectory.tierOf(1))
        assertEquals(1, BrandDirectory.tierOf(20))
        assertEquals(2, BrandDirectory.tierOf(21))
        assertEquals(5, BrandDirectory.tierOf(100))
    }

    @Test
    fun directoryFilter() {
        fun b(rank: Int, id: String, cat: String, city: String, status: String = "active") = BrandEntry(
            rank, BrandDirectory.tierOf(rank), id, id, id, cat, city, status, null, null, emptyList(), 0, 0,
        )
        val brands = listOf(
            b(1, "eiger", "Outdoor & Mountain", "Bandung"),
            b(30, "niluh", "Formal/Dress", "Bali"),
            b(97, "nah", "Sneakers & Running", "Bandung", "legacy"),
        )
        assertEquals(listOf("eiger", "nah"), BrandDirectory.filter(brands, "bandung", null, null).map { it.id })
        assertEquals(listOf("niluh"), BrandDirectory.filter(brands, "", 2, null).map { it.id })
        assertEquals(listOf("eiger"), BrandDirectory.filter(brands, "bandung", null, null, includeLegacy = false).map { it.id })
    }
}
