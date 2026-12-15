package net.pujakarya.pakaijalan

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import net.pujakarya.pakaijalan.domain.FeedFilters
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.FeedParser
import net.pujakarya.pakaijalan.domain.FeedSnapshot
import net.pujakarya.pakaijalan.domain.ItemTag
import net.pujakarya.pakaijalan.domain.Metrics
import net.pujakarya.pakaijalan.domain.Paging
import net.pujakarya.pakaijalan.domain.ReleaseStatus
import net.pujakarya.pakaijalan.domain.SearchEngine
import net.pujakarya.pakaijalan.domain.SnapshotOrigin
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.domain.StatusFilter
import net.pujakarya.pakaijalan.domain.SuggestField
import net.pujakarya.pakaijalan.domain.Suggestion
import net.pujakarya.pakaijalan.domain.Suggestions
import net.pujakarya.pakaijalan.domain.UpdateInfo
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TagsPagingSuggestTest {

    private fun item(id: String, tag: ItemTag = ItemTag.RELEASED, release: String? = "2026-11-01", hot: Double = 50.0) = FeedItem(
        id = id, brandId = "kanky", brandName = "Kanky", brandRank = 17, brandRankLabel = "#17", brandCity = "Bandung",
        isTop100 = true, verifiedOrigin = "top_100_verified", category = "Sneakers & Running", modelName = "Model $id",
        status = if (tag == ItemTag.RUMOR) ReleaseStatus.RUMOR else ReleaseStatus.CONFIRMED_RELEASE,
        releaseDate = release, rumorDate = null, sortDate = release, discoveredAt = release, summary = "",
        images = listOf("https://x/$id.jpg"), materials = emptyList(), sizesAvailable = null, priceIdr = null,
        metrics = Metrics(hotScore = hot), officialUrl = null, sources = emptyList(), anticipationLabel = null,
        lastUpdated = null, headline = "Kanky $id", tag = tag,
    )

    @Test
    fun parsesTagAndHeadline() {
        val o = Json.parseToJsonElement(
            """{"id":"x","model_name":"Kanky - Dynakill","headline":"Kanky Dynakill","tag":"PROMO","status":"CONFIRMED_RELEASE"}"""
        ) as JsonObject
        val it = FeedParser.parseItem(o)!!
        assertEquals("[PROMO] Kanky Dynakill", it.title)
        val legacy = FeedParser.parseItem(Json.parseToJsonElement("""{"id":"y","model_name":"Old","status":"RUMOR"}""") as JsonObject)!!
        assertEquals("[RUMOR] Old", legacy.title)
    }

    @Test
    fun otherLocalListParsesUpTo100() {
        val rows = (1..120).joinToString(",") { """{"id":"o$it","model_name":"M $it"}""" }
        assertEquals(100, FeedParser.parseOtherList("""{"items":[$rows]}""").size)
        assertTrue(FeedParser.isOtherLocalDocument("""{"items":[]}"""))
    }

    @Test
    fun tagFilterAndNewestSort() {
        val items = listOf(item("a", release = "2026-10-01"), item("b", ItemTag.PROMO, "2026-11-20"), item("c", ItemTag.RUMOR, null))
        assertEquals(listOf("b"), SearchEngine.search(items, "", StatusFilter.PROMO).map { it.id })
        assertEquals(listOf("b", "a"), FeedFilters.sort(items.take(2), SortOrder.NEWEST).map { it.id })
        assertEquals(listOf("Hot Stuff", "Newest"), SortOrder.entries.map { it.label })
    }

    @Test
    fun pagesOfTen() {
        val list = (1..95).toList()
        assertEquals(10, Paging.pageCount(list.size))
        assertEquals((91..95).toList(), Paging.page(list, 9))
        assertEquals((1..10).toList(), Paging.page(list, -3))
        assertEquals(10, Paging.pageCount(250, maxPages = 10))
        assertEquals(listOf(0, -1, 4, 5, 6, -1, 9), Paging.window(5, 10))
    }

    @Test
    fun suggestionsNormaliseAndBatch() {
        assertEquals("Rp 1.299.000", Suggestions.normalize(SuggestField.PRICE, "1299000").first)
        assertNull(Suggestions.normalize(SuggestField.PRICE, "12").first)
        assertEquals("EU 39 - 44", Suggestions.normalize(SuggestField.SIZES, "39-44").first)
        assertNull(Suggestions.normalize(SuggestField.WEBSITE, "kanky").first)
        val a = Suggestion("kanky-nxt-2026", SuggestField.PRICE, "Rp 1.299.000", "Kanky NXT", 1)
        val b = Suggestion("kanky-nxt-2026", SuggestField.PRICE, "Rp 999.000", "Kanky NXT", 2)
        val c = Suggestion("jovem", SuggestField.WEBSITE, "https://jovem.id", "Jovem", 3)
        val list = Suggestions.upsert(Suggestions.upsert(listOf(a), b), c)
        assertEquals(2, list.size)
        assertEquals("card: kanky-nxt-2026 | price: Rp 999.000", list[0].toLine())
        assertEquals("brand: jovem | website: https://jovem.id", list[1].toLine())
        val batches = Suggestions.issueBatches("o/r", list)
        assertEquals(1, batches.size)
        assertTrue(batches[0].first.startsWith("https://github.com/o/r/issues/new?title=suggest%3A%202%20updates&body="))
        val many = (1..400).map { Suggestion("card-$it-2026", SuggestField.LINK, "https://example.com/products/very-long-handle-$it", "x", it.toLong()) }
        val split = Suggestions.issueBatches("o/r", many)
        assertTrue(split.size > 1 && split.all { it.first.length <= 7000 } && split.sumOf { it.second.size } == 400)
        assertEquals(list, Suggestions.decode(Suggestions.encode(list)))
    }

    @Test
    fun outboxShowsLocally() {
        val snap = FeedSnapshot(listOf(item("a")), emptyList(), emptyList(), emptyList(), null, SnapshotOrigin.NETWORK, 0)
        val out = Suggestions.applyLocal(
            snap, listOf(Suggestion("a", SuggestField.SIZES, "EU 39 - 44", "", 1), Suggestion("a", SuggestField.PRICE, "Rp 500.000", "", 2)),
        )
        assertEquals("EU 39 - 44", out.items[0].sizesAvailable)
        assertEquals("Rp 500.000", out.items[0].priceIdr)
    }

    @Test
    fun parsesLatestRelease() {
        val json = """{"tag_name":"build-57","name":"Pakai Jalan 1.0.57","body":"notes",
            "assets":[{"browser_download_url":"https://github.com/o/r/releases/download/build-57/pakai-jalan-debug.apk"}]}"""
        val u = UpdateInfo.parse(json)!!
        assertEquals(57, u.versionCode)
        assertTrue(u.isNewerThan(50))
        assertTrue(!u.isNewerThan(57))
        assertNull(UpdateInfo.parse("""{"tag_name":"build-3","assets":[]}"""))
    }
}

class EventsAndEnrichTest {
    @Test
    fun parsesBrandNews() {
        val json = """{"events":[{"id":"e1","kind":"event","brand_id":"kanky","brand_name":"Kanky","title":"Kanky launch event · NXT",
            "type_label":"Launch event","status":"UPCOMING","date_label":"12–14 Dec 2026","places":["Pondok Indah Mall"],
            "featured_links":[{"name":"Kanky NXT","item_id":"kanky-nxt-2026"}],"bullets":["What: Launch event","When: 12–14 Dec 2026"],
            "images":[],"sources":[{"title":"t","publisher":"kompas.com","url":"https://kompas.com/a","tier":"trusted"}]}],
            "deals":[{"id":"d1","brand_id":"buccheri","brand_name":"Buccheri","title":"Buccheri sale · 3 cities","bullets":["Deal: Up to 50% off"]}]}"""
        val (events, deals) = net.pujakarya.pakaijalan.domain.FeedParser.parseBrandNews(json)
        org.junit.Assert.assertEquals(1, events.size)
        org.junit.Assert.assertEquals("kanky-nxt-2026", events[0].featured[0].itemId)
        org.junit.Assert.assertEquals("trusted", events[0].sources[0].tier)
        org.junit.Assert.assertEquals("Buccheri sale · 3 cities", deals[0].title)
        org.junit.Assert.assertTrue(net.pujakarya.pakaijalan.domain.FeedParser.parseBrandNews(null).first.isEmpty())
    }

    @Test
    fun enrichmentLinesMatchTheImporter() {
        val now = 1L
        val spot = net.pujakarya.pakaijalan.domain.Suggestion("kanky", net.pujakarya.pakaijalan.domain.SuggestField.SPOTTED,
            "RELEASE|NXT 02|https://www.instagram.com/p/abc/|https://cdn.x/p.jpg|drops Friday", "Kanky NXT 02", now)
        org.junit.Assert.assertEquals(
            "spot: kanky | release | NXT 02 | https://www.instagram.com/p/abc/ | photo: https://cdn.x/p.jpg | note: drops Friday",
            spot.toLine(),
        )
        val site = net.pujakarya.pakaijalan.domain.Suggestion("hypebae.com", net.pujakarya.pakaijalan.domain.SuggestField.SOURCE_SITE, "watch", "", now)
        org.junit.Assert.assertEquals("site: hypebae.com | watch", site.toLine())
        val low = site.copy(value = "low")
        org.junit.Assert.assertEquals("source: hypebae.com | low", low.toLine())
        val ref = net.pujakarya.pakaijalan.domain.Suggestion("kanky-nxt-2026", net.pujakarya.pakaijalan.domain.SuggestField.REFERENCE, "https://a.id/x", "", now)
        org.junit.Assert.assertEquals("card: kanky-nxt-2026 | reference: https://a.id/x", ref.toLine())
        val logo = net.pujakarya.pakaijalan.domain.Suggestion("jovem", net.pujakarya.pakaijalan.domain.SuggestField.BRAND_LOGO, "drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345", "", now)
        org.junit.Assert.assertEquals("brand: jovem | logo: drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345", logo.toLine())
        // two references for one card both stay
        val two = net.pujakarya.pakaijalan.domain.Suggestions.upsert(listOf(ref), ref.copy(value = "https://b.id/y"))
        org.junit.Assert.assertEquals(2, two.size)
    }
}
