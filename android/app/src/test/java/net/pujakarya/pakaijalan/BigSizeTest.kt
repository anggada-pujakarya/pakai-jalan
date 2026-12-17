package net.pujakarya.pakaijalan

import net.pujakarya.pakaijalan.domain.BigSize
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BigSizeTest {
    @Test
    fun readsEuCmUsUk() {
        assertEquals(46.0, BigSize.maxEu("EU 39 - 46")!!, 0.01)
        assertEquals(45.0, BigSize.maxEu("EU 45")!!, 0.01)
        assertEquals(44.0, BigSize.maxEu("EU 39 - 44")!!, 0.01)
        assertEquals(45.0, BigSize.maxEu("CM 25 - 29")!!, 0.01)    // 29 cm ≈ EU 45
        assertEquals(54.0, BigSize.maxEu("31 - 35 cm")!!, 0.01)
        assertEquals(46.0, BigSize.maxEu("US 7 - 12")!!, 0.01)
        assertEquals(45.5, BigSize.maxEu("UK 6 - 11")!!, 0.01)
        assertEquals(45.0, BigSize.maxEu("40, 41, 45")!!, 0.01)
        assertEquals(44.5, BigSize.maxEu("EU 40 - 44,5")!!, 0.01)
        assertNull(BigSize.maxEu("M, L, XL, XXL"))
        assertNull(BigSize.maxEu(null))
    }

    @Test
    fun bigMeans45To50() {
        assertTrue((BigSize.maxEu("EU 39 - 45") ?: 0.0) >= BigSize.MIN_EU)
        assertTrue((BigSize.maxEu("EU 36 - 44") ?: 0.0) < BigSize.MIN_EU)
    }
}
