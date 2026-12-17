package net.pujakarya.pakaijalan.domain

import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime

/** Update rules: automatic sync at 07:00 and 19:00 Jakarta time; 3 manual updates a day, reset at 09:00. */
object UpdateSchedule {
    val JAKARTA: ZoneId = ZoneId.of("Asia/Jakarta")
    val AUTO_TIMES: List<LocalTime> = listOf(LocalTime.of(7, 0), LocalTime.of(19, 0))
    val QUOTA_RESET: LocalTime = LocalTime.of(9, 0)
    const val MANUAL_PER_DAY = 3

    /** Next automatic sync strictly after [now]. */
    fun nextAutoRun(now: ZonedDateTime): ZonedDateTime {
        val local = now.withZoneSameInstant(JAKARTA)
        for (day in 0..1) {
            val date = local.toLocalDate().plusDays(day.toLong())
            for (t in AUTO_TIMES) {
                val at = ZonedDateTime.of(date, t, JAKARTA)
                if (at.isAfter(local)) return at
            }
        }
        return ZonedDateTime.of(local.toLocalDate().plusDays(1), AUTO_TIMES.first(), JAKARTA)
    }

    /** The quota "day" a moment belongs to: before 09:00 it still counts as the previous day. */
    fun quotaDay(now: ZonedDateTime): LocalDate {
        val local = now.withZoneSameInstant(JAKARTA)
        return if (local.toLocalTime().isBefore(QUOTA_RESET)) local.toLocalDate().minusDays(1) else local.toLocalDate()
    }

    fun used(storedDay: String?, storedCount: Int, now: ZonedDateTime): Int =
        if (storedDay == quotaDay(now).toString()) storedCount else 0

    fun left(storedDay: String?, storedCount: Int, now: ZonedDateTime): Int =
        (MANUAL_PER_DAY - used(storedDay, storedCount, now)).coerceAtLeast(0)
}
