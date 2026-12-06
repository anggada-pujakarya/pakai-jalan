package net.pujakarya.pakaijalan.domain

/** Where a list was: page (0-based) and scroll position inside it. */
data class ListPosition(val page: Int = 0, val index: Int = 0, val offset: Int = 0, val token: String = "")

/**
 * Keeps every list's page + scroll position for the whole session, so opening a card, going back,
 * switching tabs or changing and clearing filters never sends you back to page 1. Each filter /
 * search / sort combination has its own entry: clearing a filter returns to where the unfiltered list
 * was. The session ends when the app is closed (memory is gone) or after [idleMillis] in the background.
 */
class SessionMemory(private val idleMillis: Long = IDLE_MILLIS) {
    private val positions = HashMap<String, ListPosition>()
    private var backgroundSince: Long? = null

    fun get(key: String): ListPosition = positions[key] ?: ListPosition()

    fun put(key: String, pos: ListPosition) {
        positions[key] = pos
    }

    fun onBackground(now: Long) {
        if (backgroundSince == null) backgroundSince = now
    }

    /** True when the app was away long enough to start a fresh session (positions are cleared). */
    fun onForeground(now: Long): Boolean {
        val since = backgroundSince
        backgroundSince = null
        if (since != null && now - since >= idleMillis) {
            positions.clear()
            return true
        }
        return false
    }

    companion object {
        const val IDLE_MILLIS = 15 * 60_000L

        fun key(list: String, vararg parts: Any?): String = (listOf(list) + parts.map { it.toString() }).joinToString("|")
    }
}
