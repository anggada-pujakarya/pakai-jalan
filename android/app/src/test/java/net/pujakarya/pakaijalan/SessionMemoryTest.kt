package net.pujakarya.pakaijalan

import net.pujakarya.pakaijalan.domain.ListPosition
import net.pujakarya.pakaijalan.domain.RadarFilters
import net.pujakarya.pakaijalan.domain.SessionMemory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SessionMemoryTest {
    @Test
    fun keepsPositionPerListAndFilter() {
        val m = SessionMemory()
        val all = SessionMemory.key("radar", RadarFilters())
        val brand = SessionMemory.key("radar", RadarFilters(brandId = "kanky"))
        m.put(all, ListPosition(page = 2, index = 5, offset = 40))
        m.put(brand, ListPosition(page = 1))
        assertEquals(ListPosition(2, 5, 40), m.get(all))           // back to the unfiltered list → page 3 again
        assertEquals(1, m.get(brand).page)
        assertEquals(ListPosition(), m.get(SessionMemory.key("other", "HOT")))
        assertEquals(all, SessionMemory.key("radar", RadarFilters()))  // stable key for equal filters
    }

    @Test
    fun resetsOnlyAfterFifteenIdleMinutes() {
        val m = SessionMemory()
        m.put("radar", ListPosition(page = 2))
        m.onBackground(0)
        assertFalse(m.onForeground(14 * 60_000L))
        assertEquals(2, m.get("radar").page)
        m.onBackground(100_000)
        m.onBackground(200_000) // a second call keeps the first time
        assertTrue(m.onForeground(100_000 + 15 * 60_000L))
        assertEquals(0, m.get("radar").page)
        assertFalse(m.onForeground(10_000_000)) // no background in between
    }
}
