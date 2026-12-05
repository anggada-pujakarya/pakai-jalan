package net.pujakarya.pakaijalan

import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.FeedSnapshot
import net.pujakarya.pakaijalan.domain.LocalFix
import net.pujakarya.pakaijalan.domain.Meta
import net.pujakarya.pakaijalan.domain.Metrics
import net.pujakarya.pakaijalan.domain.PhotoLinks
import net.pujakarya.pakaijalan.domain.ReleaseStatus
import net.pujakarya.pakaijalan.domain.SnapshotOrigin
import net.pujakarya.pakaijalan.domain.SyncDiff
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SyncAndFixTest {

    private fun item(id: String, images: List<String> = listOf("https://x/$id.jpg"), hot: Double = 50.0) = FeedItem(
        id = id, brandId = "kanky", brandName = "Kanky", brandRank = 17, brandRankLabel = "#17", brandCity = "Bandung",
        isTop100 = true, verifiedOrigin = "top_100_verified", category = "Sneakers & Running", modelName = "Model $id",
        status = ReleaseStatus.CONFIRMED_RELEASE, releaseDate = "2026-12-01", rumorDate = null, sortDate = null,
        discoveredAt = null, summary = "", images = images, materials = emptyList(), sizesAvailable = null,
        priceIdr = null, metrics = Metrics(hotScore = hot), officialUrl = null, sources = emptyList(),
        anticipationLabel = null, lastUpdated = null,
    )

    private fun snap(items: List<FeedItem>, crawl: String) =
        FeedSnapshot(items, emptyList(), emptyList(), emptyList(), Meta(crawl, null, items.size, false), SnapshotOrigin.NETWORK, 0)

    @Test
    fun reportsNewUpdatedAndRemoved() {
        val old = snap(listOf(item("a"), item("b"), item("c")), "2026-12-05T06:00:00Z")
        val new = snap(listOf(item("a"), item("b", images = listOf("https://x/new.jpg")), item("d")), "2026-12-05T08:00:00Z")
        val r = SyncDiff.compute(old, new, 1L)
        assertEquals(listOf("Model d"), r.added)
        assertEquals(listOf("Model b"), r.updated)
        assertEquals(1, r.removed)
        assertTrue(r.lines()[0].startsWith("Feed updated"))
        assertTrue(r.lines().any { it.startsWith("+1 new: Model d") })
    }

    @Test
    fun reportsUpToDate() {
        val s = snap(listOf(item("a")), "2026-12-05T06:00:00Z")
        val r = SyncDiff.compute(s, s, 1L)
        assertFalse(r.hasChanges)
        assertTrue(r.lines()[0].startsWith("Already up to date"))
    }

    @Test
    fun normalizesPhotoLinks() {
        assertEquals("https://cdn.x.id/a.jpg", PhotoLinks.normalize(" https://cdn.x.id/a.jpg "))
        assertEquals(
            "drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345",
            PhotoLinks.normalize("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz012345/view?usp=sharing"),
        )
        assertNull(PhotoLinks.normalize("not a link"))
        assertNull(PhotoLinks.normalize("http://insecure.example.com/a.jpg"))
    }

    @Test
    fun localFixesReplaceOrHidePhotos() {
        val s = snap(listOf(item("a"), item("b")), "t")
        val fixed = PhotoLinks.applyFixes(
            s, mapOf("a" to LocalFix(listOf("drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345"), false), "b" to LocalFix(emptyList(), true)),
        )
        assertEquals(listOf("https://drive.google.com/thumbnail?id=1AbCdEfGhIjKlMnOpQrStUvWxYz012345&sz=w1600"), fixed.items[0].images)
        assertTrue(fixed.items[1].images.isEmpty())
    }

    @Test
    fun buildsPrefilledIssue() {
        val url = PhotoLinks.issueUrl("o/r", item("kanky-nxt-2026"), listOf("https://cdn/a.jpg"), listOf("https://x/kanky-nxt-2026.jpg"))
        assertTrue(url.startsWith("https://github.com/o/r/issues/new?title=photo-fix%3A%20kanky-nxt-2026&body="))
        assertTrue(url.contains("block%3A%20https"))
    }
}
