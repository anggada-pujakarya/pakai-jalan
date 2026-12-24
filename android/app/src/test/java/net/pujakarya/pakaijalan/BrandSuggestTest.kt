package net.pujakarya.pakaijalan

import net.pujakarya.pakaijalan.domain.BrandDraft
import net.pujakarya.pakaijalan.domain.BrandSuggest
import net.pujakarya.pakaijalan.domain.SuggestField
import net.pujakarya.pakaijalan.domain.Suggestions
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BrandSuggestTest {
    @Test
    fun draftBecomesOneIssueLine() {
        val d = BrandDraft("Kalcer Shoes", "https://kalcer.id", "Bandung", "Sneakers & Running", "dari IG | keren", true)
        val s = BrandSuggest.suggestion(d, 1L)
        assertEquals("kalcer-shoes", s.targetId)
        assertEquals(SuggestField.NEW_BRAND, s.field)
        assertEquals(
            "newbrand: Kalcer Shoes | link: https://kalcer.id | city: Bandung | category: Sneakers & Running | " +
                "note: dari IG / keren | trust: yes",
            s.toLine(),
        )
        // survives the outbox's save/load
        assertEquals(s.toLine(), Suggestions.decode(Suggestions.encode(listOf(s))).single().toLine())
    }

    @Test
    fun checksTheName() {
        assertNotNull(BrandSuggest.check(BrandDraft("K")))
        assertNotNull(BrandSuggest.check(BrandDraft("this is way too many words")))
        assertNotNull(BrandSuggest.check(BrandDraft("Kalcer", link = "kalcer dot id")))
        assertNull(BrandSuggest.check(BrandDraft("Kalcer", link = "@kalcer.id")))
        assertEquals("sepatu-kalcer", BrandSuggest.slug("Sepatu Kálcer!"))
    }

    @Test
    fun rowsMergeOutboxSentAndCrawler() {
        val json = """{"requests":[{"id":"kalcer","name":"Kalcer","status":"added","label":"Added","reason":"Confirmed",
            "brand_id":"kalcer","trust":false,"rank":88,"news":2},
            {"id":"jejak","name":"Jejak","status":"needs_info","label":"Needs info","reason":"Add a link"}]}"""
        val server = BrandSuggest.parse(json)
        assertEquals(2, server.size)
        val outbox = listOf(BrandSuggest.suggestion(BrandDraft("Langkah"), 2L))
        val rows = BrandSuggest.rows(outbox, listOf("sunyi" to "Sunyi", "kalcer" to "Kalcer"), server)
        assertEquals(listOf("outbox", "sent", "added", "needs_info"), rows.map { it.status })
        assertTrue(rows[2].detail.contains("#88"))
    }
}
