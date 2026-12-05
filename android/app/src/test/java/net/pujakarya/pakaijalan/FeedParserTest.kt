package net.pujakarya.pakaijalan

import net.pujakarya.pakaijalan.domain.FeedParser
import net.pujakarya.pakaijalan.domain.ReleaseStatus
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class FeedParserTest {

    private val feed = """
    {
      "schema_version": "1.0.0",
      "items": [
        {
          "id": "kanky-nxt-spd-01-2026", "brand_id": "kanky", "brand_name": "Kanky", "brand_rank": 17,
          "brand_city": "Bandung", "is_top_100": true, "verified_origin": "top_100_verified",
          "category": "Sneakers & Running", "model_name": "Kanky NXT SPD-01", "status": "CONFIRMED_RELEASE",
          "release_date": "2026-02-15", "rumor_date": "2026-01-28",
          "summary": "Futuristic lifestyle runner.",
          "images": ["https://a.example/1.jpg", "https://a.example/2.jpg", "http://insecure/3.jpg", "https://a.example/4.jpg"],
          "materials": ["Engineered Mesh / Knit", "EVA / Phylon"],
          "sizes_available": "EU 39 - 45", "price_idr": "Rp 388.000",
          "metrics": {"article_count": 6, "unique_publishers": 5, "share_of_voice_score": 82,
                      "searchability_score": 76, "hot_score": 86.4},
          "official_url": "https://www.kanky.com/",
          "sources": [{"title": "Sneakerhead Sambut Kanky NXT", "publisher": "Popbela", "url": "https://popbela.com/x", "published_at": "2026-02-16"}],
          "last_updated": "2026-12-05T00:00:00Z"
        },
        { "id": "no-model" },
        {
          "id": "nokha-x-2026", "brand_id": "nokha", "brand_name": "Nokha", "brand_rank": "Other Local",
          "is_top_100": false, "category": "Formal/Dress", "model_name": "Nokha Ranger", "status": "RUMOR",
          "release_date": null, "rumor_date": "2026-11-30", "images": [], "materials": [], "metrics": {}
        }
      ]
    }
    """.trimIndent()

    @Test
    fun parsesItemsAndSkipsInvalidOnes() {
        val items = FeedParser.parseFeed(feed)
        assertEquals(2, items.size)
        val k = items[0]
        assertEquals("Kanky NXT SPD-01", k.modelName)
        assertEquals(17, k.brandRank)
        assertEquals("#17", k.rankBadge)
        assertEquals(ReleaseStatus.CONFIRMED_RELEASE, k.status)
        assertEquals(86.4, k.metrics.hotScore, 0.001)
        assertEquals(1, k.sources.size)
        assertEquals("EU 39 - 45", k.sizesAvailable)
    }

    @Test
    fun keepsAtMostThreeHttpsImages() {
        val k = FeedParser.parseFeed(feed)[0]
        assertEquals(3, k.images.size)
        assertTrue(k.images.all { it.startsWith("https://") })
    }

    @Test
    fun handlesOtherLocalRankLabelAndNulls() {
        val n = FeedParser.parseFeed(feed)[1]
        assertNull(n.brandRank)
        assertEquals("Other Local", n.rankBadge)
        assertFalse(n.isTop100)
        assertNull(n.releaseDate)
        assertEquals(ReleaseStatus.RUMOR, n.status)
        assertEquals(0.0, n.metrics.hotScore, 0.0)
    }

    @Test
    fun enforcesOtherLocalCapsClientSide() {
        val item = """{"id":"%s","model_name":"M","brand_rank":"Other Local","is_top_100":false}"""
        val recent = (1..6).joinToString(",") { item.format("r$it") }
        val anticipated = (1..9).joinToString(",") { item.format("a$it") }
        val (r, a) = FeedParser.parseOtherLocal("""{"most_recent":[$recent],"most_anticipated":[$anticipated]}""")
        assertEquals(3, r.size)
        assertEquals(5, a.size)
    }

    @Test
    fun garbageInputNeverThrows() {
        assertTrue(FeedParser.parseFeed("not json").isEmpty())
        assertTrue(FeedParser.parseFeed(null).isEmpty())
        assertFalse(FeedParser.isFeedDocument("{\"items\": 3}"))
        assertTrue(FeedParser.isFeedDocument("{\"items\": []}"))
        assertNull(FeedParser.parseMeta("[]"))
    }

    @Test
    fun parsesBrandsIndex() {
        val brands = FeedParser.parseBrands(
            """{"brands":[{"rank":2,"id":"sepatu-compass","name":"Compass (Sepatu Compass)","short_name":"Compass","city":"Bandung","status":"active"},
                         {"rank":1,"tier":1,"id":"eiger-adventure","name":"EIGER Adventure","category":"Outdoor & Mountain",
                          "logo_url":"https://www.eigeradventure.com/logo.svg"}]}"""
        )
        assertEquals(listOf("eiger-adventure", "sepatu-compass"), brands.map { it.id })
        assertEquals(1, brands[1].tier)
        assertEquals("Compass", brands[1].shortName)
        assertEquals("https://www.eigeradventure.com/logo.svg", brands[0].logoUrl)
        assertNull(brands[1].logoUrl)
    }
}
