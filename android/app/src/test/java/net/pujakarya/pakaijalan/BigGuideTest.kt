package net.pujakarya.pakaijalan

import java.io.File
import net.pujakarya.pakaijalan.domain.BigFit
import net.pujakarya.pakaijalan.domain.BigGuide
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BigGuideTest {
    private fun guide(): BigGuide {
        val f = listOf("../../data/bigsize_index.json", "../data/bigsize_index.json", "data/bigsize_index.json",
            "/home/claude/pakai-jalan/data/bigsize_index.json").map(::File).first { it.exists() }
        return BigGuide.parse(f.readText())
    }

    @Test
    fun parsesTheIndex() {
        val g = guide()
        assertEquals(52, g.brands.size)
        assertEquals(49.0, g.brand("footstep-footwear")!!.maxEu, 0.01)
        assertTrue("patrobas" in g.cappedAt45)
        assertNotNull(g.cardNote("sepatu-compass"))
        assertTrue(g.brand("ballerbro")!!.where.isNotEmpty())
    }

    @Test
    fun matchesFootLength() {
        val g = guide()
        val m30 = BigFit.match(g, 30.0).associateBy { it.brand.id }
        // Ardiles Optima runs small (EU 47 = 29 cm): a 30 cm foot doesn't fit its EU 47 max
        assertFalse(m30.getValue("ardiles").fits)
        // Prabu EU 46 = 31 cm: fits, size 46
        assertTrue(m30.getValue("prabu-indonesia").fits)
        assertEquals(46.0, m30.getValue("prabu-indonesia").suggestedEu!!, 0.01)
        assertEquals(46.0, m30.getValue("malkazio-bossindo").suggestedEu!!, 0.01)
        // bespoke makers always fit
        assertTrue(m30.getValue("renav-goods-co").fits)
        val m32 = BigFit.match(g, 32.0).associateBy { it.brand.id }
        assertTrue(m32.getValue("quadrun-footwear").fits)
        assertFalse(m32.getValue("910-nineten").fits)
        assertEquals(45.5, BigFit.estimateEu(29.0), 0.01)
    }
}
