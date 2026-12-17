package net.pujakarya.pakaijalan

import java.time.ZonedDateTime
import net.pujakarya.pakaijalan.domain.SizeAlertSettings
import net.pujakarya.pakaijalan.domain.SizeAlerts
import net.pujakarya.pakaijalan.domain.UpdateSchedule
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AlertsScheduleTest {
    private fun jkt(s: String) = ZonedDateTime.parse("$s+07:00[Asia/Jakarta]")

    @Test
    fun autoRunsAt7And19() {
        assertEquals(jkt("2026-12-17T19:00"), UpdateSchedule.nextAutoRun(jkt("2026-12-17T08:30")))
        assertEquals(jkt("2026-12-18T07:00"), UpdateSchedule.nextAutoRun(jkt("2026-12-17T22:06")))
        assertEquals(jkt("2026-12-18T07:00"), UpdateSchedule.nextAutoRun(jkt("2026-12-18T05:00")))
        assertEquals(jkt("2026-12-18T19:00"), UpdateSchedule.nextAutoRun(jkt("2026-12-18T07:00")))
    }

    @Test
    fun quotaResetsAt9() {
        val day = UpdateSchedule.quotaDay(jkt("2026-12-17T22:00")).toString()
        assertEquals("2026-12-17", day)
        assertEquals("2026-12-17", UpdateSchedule.quotaDay(jkt("2026-12-18T08:59")).toString())
        assertEquals("2026-12-18", UpdateSchedule.quotaDay(jkt("2026-12-18T09:00")).toString())
        assertEquals(0, UpdateSchedule.left(day, 3, jkt("2026-12-18T08:00")))
        assertEquals(3, UpdateSchedule.left(day, 3, jkt("2026-12-18T09:01")))
    }

    @Test
    fun sizeRanges() {
        assertEquals(39.0..46.0, SizeAlerts.rangeEu("EU 39 - 46"))
        val r = SizeAlerts.rangeEu("CM 25 - 30")!!
        assertTrue(47.0 in r && 40.0 in r)
        assertEquals(null, SizeAlerts.rangeEu("M, L, XL"))
        val s = SizeAlertSettings(enabled = true, eu = setOf(46.0))
        assertTrue(46.0 in SizeAlerts.rangeEu("EU 39 - 46")!!)
        assertFalse(46.0 in SizeAlerts.rangeEu("EU 36 - 44")!!)
        assertTrue(s.isActive)
    }
}
