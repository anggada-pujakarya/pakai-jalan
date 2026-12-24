package net.pujakarya.pakaijalan.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import java.io.IOException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import net.pujakarya.pakaijalan.PakaiJalanApplication
import net.pujakarya.pakaijalan.data.FeedRepository
import net.pujakarya.pakaijalan.data.local.LocalFixStore
import net.pujakarya.pakaijalan.data.local.SyncLogEntry
import net.pujakarya.pakaijalan.data.local.SyncLogStore
import net.pujakarya.pakaijalan.data.local.WatchlistStore
import net.pujakarya.pakaijalan.domain.FeedSnapshot
import net.pujakarya.pakaijalan.domain.LocalFix
import net.pujakarya.pakaijalan.domain.PhotoLinks
import net.pujakarya.pakaijalan.data.local.SuggestionStore
import net.pujakarya.pakaijalan.data.update.UpdateManager
import net.pujakarya.pakaijalan.domain.Suggestion
import net.pujakarya.pakaijalan.domain.Suggestions
import net.pujakarya.pakaijalan.domain.UpdateInfo
import net.pujakarya.pakaijalan.domain.ListPosition
import net.pujakarya.pakaijalan.domain.SessionMemory
import net.pujakarya.pakaijalan.domain.SyncDiff
import net.pujakarya.pakaijalan.domain.SyncReport
import net.pujakarya.pakaijalan.domain.RadarFilters
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.domain.StatusFilter
import net.pujakarya.pakaijalan.domain.SizeAlertSettings
import net.pujakarya.pakaijalan.domain.SnapshotOrigin
import net.pujakarya.pakaijalan.data.local.AlertStore
import net.pujakarya.pakaijalan.domain.RadarScope
import retrofit2.HttpException

enum class AppTab(val label: String) {
    RADAR("Radar"),
    OTHER_LOCAL("Other Local"),
    DIRECTORY("Top 100"),
    BIG("Get It Big"),
    SEARCH("Search"),
}

/** Top 100 activity filter. */
enum class DirActivity(val label: String) { ALL("All"), RELEASED("Released"), PROMO("Promo"), EVENTS("Events") }

/** GET IT BIG views: the cards, the big-size brand guide, or "my foot is __ cm". */
enum class BigMode(val label: String) { CARDS("Cards"), GUIDE("Brand guide"), MY_SIZE("My size") }

/** Radar sections. */
enum class RadarSection(val label: String) { RELEASES("Releases"), PROMO("Promo"), EVENTS("Events") }

/** "Check new version" dialog state. */
sealed interface UpdateUi {
    data object Hidden : UpdateUi
    data object Checking : UpdateUi
    data class UpToDate(val versionName: String) : UpdateUi
    data class Available(val info: UpdateInfo, val currentName: String) : UpdateUi
    data class Downloading(val info: UpdateInfo, val progress: Float) : UpdateUi
    data class NeedsPermission(val info: UpdateInfo, val apk: java.io.File) : UpdateUi
    data class Ready(val info: UpdateInfo, val apk: java.io.File) : UpdateUi
    data class Failed(val message: String) : UpdateUi
}

data class UiControls(
    val tab: AppTab = AppTab.RADAR,
    val radarSection: RadarSection = RadarSection.RELEASES,
    /** Text shared to Pakai Jalan from another app (Instagram, TikTok, Shopee...) waiting for the Spotted dialog. */
    val sharedText: String? = null,
    val filters: RadarFilters = RadarFilters(),
    val searchQuery: String = "",
    val searchTag: StatusFilter = StatusFilter.ALL,
    val otherSort: SortOrder = SortOrder.HOT,
    /** GET IT BIG: smallest "largest size" shown (EU 45 = 29 cm) and sort. */
    val bigMin: Int = 45,
    val bigSort: SortOrder = SortOrder.HOT,
    val bigMode: BigMode = BigMode.CARDS,
    val alerts: SizeAlertSettings = SizeAlertSettings(),
    val alertsOpen: Boolean = false,
    /** Manual updates left today (3 a day, reset 09:00 Jakarta). */
    val updatesLeft: Int = 3,
    /** Brand page open (brand id). */
    val brandPageId: String? = null,
    /** Foot length for "My size" (cm). */
    val footCm: Double = 30.0,
    val update: UpdateUi = UpdateUi.Hidden,
    /** Newer app version spotted by the quiet daily check (shows a dot on the menu). */
    val updateAvailable: UpdateInfo? = null,
    val directoryQuery: String = "",
    val directoryTier: Int? = null,
    /** Top 100: only brands with released cards / promos / events in the last 90 days. */
    val directoryActivity: DirActivity = DirActivity.ALL,
    val directoryCategory: String? = null,
    val showLegacy: Boolean = true,
    val selectedItemId: String? = null,
    val isRefreshing: Boolean = false,
    val message: String? = null,
    /** Latest refresh log, shown as a pop-up that fades after a second. */
    val report: SyncReport? = null,
    val syncLog: List<SyncLogEntry> = emptyList(),
)

data class UiState(
    val snapshot: FeedSnapshot = FeedSnapshot.EMPTY,
    val controls: UiControls = UiControls(),
    val watchlist: Set<String> = emptySet(),
    val fixes: Map<String, LocalFix> = emptyMap(),
    val outbox: List<Suggestion> = emptyList(),
)

class MainViewModel(
    private val repository: FeedRepository,
    private val watchlistStore: WatchlistStore,
    private val fixStore: LocalFixStore,
    private val syncLogStore: SyncLogStore,
    private val suggestionStore: SuggestionStore,
    private val updates: UpdateManager,
    private val alertStore: AlertStore,
) : ViewModel() {

    private val controls = MutableStateFlow(UiControls(syncLog = syncLogStore.load()))

    // ------------------------------------------------------------------ session continuity
    private val session = SessionMemory()

    /** Page + scroll of a list (per filter/search/sort combination) for this session. */
    fun listPosition(key: String): ListPosition = session.get(key)

    fun saveListPosition(key: String, pos: ListPosition) = session.put(key, pos)

    fun onAppBackground() = session.onBackground(System.currentTimeMillis())

    /** Back after 15+ minutes away: start fresh (page 1, default filters, no open card) and refresh. */
    fun onAppForeground() {
        if (session.onForeground(System.currentTimeMillis())) {
            controls.update {
                UiControls(syncLog = syncLogStore.load(), updateAvailable = it.updateAvailable, sharedText = it.sharedText)
            }
        }
        // no update on open: data comes from the 07:00 / 19:00 automatic updates (or the 3 manual ones a day)
        controls.update { it.copy(syncLog = syncLogStore.load()) }
    }

    val state: StateFlow<UiState> =
        combine(repository.snapshot, controls, watchlistStore.ids, fixStore.fixes, suggestionStore.items) { snap, c, w, f, o ->
            UiState(
                snapshot = Suggestions.applyLocal(PhotoLinks.applyFixes(snap, f), o),
                controls = c, watchlist = w, fixes = f, outbox = o,
            )
        }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), UiState())

    init {
        viewModelScope.launch {
            repository.loadLocal()
            // the very first launch has only the bundled snapshot: one free update
            if (repository.snapshot.value.origin != SnapshotOrigin.CACHE && syncLogStore.load().isEmpty()) refresh(auto = true)
            quietUpdateCheck()
        }
        viewModelScope.launch { alertStore.settings.collect { s -> controls.update { it.copy(alerts = s) } } }
        viewModelScope.launch { alertStore.updatesLeft.collect { n -> controls.update { it.copy(updatesLeft = n) } } }
    }

    // ------------------------------------------------------------------ app updates
    private suspend fun quietUpdateCheck() {
        val info = runCatching { updates.latest() }.getOrNull() ?: return
        if (info.isNewerThan(updates.currentVersionCode)) controls.update { it.copy(updateAvailable = info) }
    }

    fun checkForUpdate() {
        controls.update { it.copy(update = UpdateUi.Checking) }
        viewModelScope.launch {
            val result = runCatching { updates.latest() }
            val info = result.getOrNull()
            controls.update {
                it.copy(
                    update = when {
                        result.isFailure -> UpdateUi.Failed("Couldn't reach GitHub. Check your connection and try again.")
                        info == null -> UpdateUi.Failed("No published version found yet.")
                        info.isNewerThan(updates.currentVersionCode) -> UpdateUi.Available(info, updates.currentVersionName)
                        else -> UpdateUi.UpToDate(updates.currentVersionName)
                    },
                    updateAvailable = info?.takeIf { i -> i.isNewerThan(updates.currentVersionCode) },
                )
            }
        }
    }

    fun downloadUpdate(info: UpdateInfo) {
        controls.update { it.copy(update = UpdateUi.Downloading(info, 0f)) }
        viewModelScope.launch {
            var last = 0f
            val apk = runCatching {
                updates.download(info) { p ->
                    if (p < 0 || p - last >= 0.02f || p >= 1f) {
                        last = p
                        controls.update { it.copy(update = UpdateUi.Downloading(info, p)) }
                    }
                }
            }.getOrElse { e ->
                controls.update { it.copy(update = UpdateUi.Failed("Download failed: ${e.message ?: "unknown error"}")) }
                return@launch
            }
            controls.update {
                it.copy(update = if (updates.canInstall()) UpdateUi.Ready(info, apk) else UpdateUi.NeedsPermission(info, apk))
            }
        }
    }

    /** Called when the user comes back from the "Install unknown apps" setting. */
    fun recheckInstallPermission() = controls.update {
        val u = it.update
        if (u is UpdateUi.NeedsPermission && updates.canInstall()) it.copy(update = UpdateUi.Ready(u.info, u.apk)) else it
    }

    fun installIntent(apk: java.io.File) = updates.installIntent(apk)

    fun permissionIntent() = updates.permissionIntent()

    fun dismissUpdate() = controls.update { it.copy(update = UpdateUi.Hidden) }

    // ------------------------------------------------------------------ suggestions outbox
    fun suggest(s: Suggestion) = suggestionStore.add(s)

    /** Brand suggestions already sent from this phone (shown as "Sent" until the crawler reports them). */
    val sentBrands: StateFlow<List<Pair<String, String>>> get() = suggestionStore.sentBrands

    fun removeSuggestion(s: Suggestion) = suggestionStore.removeSent(listOf(s))

    fun markSent(sent: List<Suggestion>) = suggestionStore.removeSent(sent)

    fun refresh(auto: Boolean = false) {
        if (controls.value.isRefreshing) return
        controls.update { it.copy(isRefreshing = true) }
        viewModelScope.launch {
            if (!auto && !alertStore.tryUseUpdate()) {
                controls.update {
                    it.copy(
                        isRefreshing = false,
                        message = "You've used today's 3 updates — more at 09:00. Automatic updates run at 07:00 and 19:00.",
                    )
                }
                return@launch
            }
            val before = repository.snapshot.value
            val result = repository.refresh()
            val error = result.exceptionOrNull()
            val after = result.getOrNull()
            if (after != null) {
                val report = SyncDiff.compute(before, after, System.currentTimeMillis())
                val log = syncLogStore.add(SyncLogEntry(report.atMillis, report.lines()))
                controls.update { it.copy(isRefreshing = false, report = report, syncLog = log, message = null) }
                return@launch
            }
            controls.update {
                it.copy(
                    isRefreshing = false,
                    message = when {
                        error == null -> null
                        error is HttpException && error.code() == 404 ->
                            "Live feed not reachable (is the repo private?) — showing saved data"
                        error is IOException -> "Offline — showing saved data"
                        else -> "Couldn't refresh: ${error.message ?: "unknown error"}"
                    },
                )
            }
        }
    }

    fun consumeMessage() = controls.update { it.copy(message = null) }

    fun consumeReport() = controls.update { it.copy(report = null) }

    /** Save a photo correction on this phone (instant). Null clears it (back to feed photos). */
    fun saveFix(itemId: String, fix: LocalFix?) {
        viewModelScope.launch { fixStore.put(itemId, fix) }
    }

    fun selectTab(tab: AppTab) = controls.update {
        if (it.tab == tab) it.copy(selectedItemId = null) else it.copy(tab = tab, selectedItemId = null)
    }

    fun setCategory(category: String) = controls.update { it.copy(filters = it.filters.copy(category = category)) }

    fun setRadarScope(scope: RadarScope) = controls.update { it.copy(filters = it.filters.copy(scope = scope)) }

    fun setStatus(status: StatusFilter) = controls.update { it.copy(filters = it.filters.copy(status = status)) }

    fun setSort(sort: SortOrder) = controls.update { it.copy(filters = it.filters.copy(sort = sort)) }

    /** From the Top 100 directory: show every tracked release & rumor for one brand. */
    fun showBrand(brandId: String) = controls.update {
        it.copy(
            tab = AppTab.RADAR,
            filters = RadarFilters(brandId = brandId),
            selectedItemId = null,
        )
    }

    fun clearBrandFilter() = controls.update { it.copy(filters = it.filters.copy(brandId = null)) }

    fun setSearchQuery(q: String) = controls.update { it.copy(searchQuery = q) }

    fun setSearchTag(tag: StatusFilter) = controls.update { it.copy(searchTag = tag) }

    fun setRadarSection(section: RadarSection) = controls.update { it.copy(radarSection = section, selectedItemId = null) }

    /** Featured product without its own card → search for it. */
    fun searchFor(text: String) = controls.update {
        it.copy(tab = AppTab.SEARCH, searchQuery = text, searchTag = StatusFilter.ALL, selectedItemId = null)
    }

    /** A post shared from another app → Spotted dialog. */
    fun onShared(text: String?) {
        if (!text.isNullOrBlank()) controls.update { it.copy(sharedText = text.trim()) }
    }

    fun consumeShared() = controls.update { it.copy(sharedText = null) }

    fun setOtherSort(sort: SortOrder) = controls.update { it.copy(otherSort = sort) }

    fun setBigMin(min: Int) = controls.update { it.copy(bigMin = min) }

    fun setBigSort(sort: SortOrder) = controls.update { it.copy(bigSort = sort) }

    fun setBigMode(mode: BigMode) = controls.update { it.copy(bigMode = mode) }

    fun setFootCm(cm: Double) = controls.update { it.copy(footCm = cm) }

    fun setDirectoryQuery(q: String) = controls.update { it.copy(directoryQuery = q) }

    fun setDirectoryTier(tier: Int?) = controls.update { it.copy(directoryTier = tier) }

    fun setDirectoryActivity(a: DirActivity) = controls.update { it.copy(directoryActivity = a) }

    fun setDirectoryCategory(category: String?) = controls.update { it.copy(directoryCategory = category) }

    fun setShowLegacy(show: Boolean) = controls.update { it.copy(showLegacy = show) }

    fun select(itemId: String) = controls.update { it.copy(selectedItemId = itemId) }

    fun closeDetail() = controls.update { it.copy(selectedItemId = null) }

    // ------------------------------------------------------------------ size alerts
    fun saveAlerts(s: SizeAlertSettings) {
        viewModelScope.launch {
            // cards already in the feed don't alert: only new ones from now on
            alertStore.markSeen(repository.snapshot.value.radarItems.map { it.id })
            alertStore.save(s)
        }
    }

    fun showAlerts(show: Boolean) = controls.update { it.copy(alertsOpen = show) }

    // ------------------------------------------------------------------ brand pages
    fun openBrand(brandId: String?) = controls.update { it.copy(brandPageId = brandId) }

    /** From a notification or a brand page: open one card on Radar. */
    fun openItem(itemId: String) = controls.update {
        it.copy(tab = AppTab.RADAR, brandPageId = null, selectedItemId = itemId)
    }

    fun toggleBookmark(itemId: String) {
        viewModelScope.launch { watchlistStore.toggle(itemId) }
    }

    companion object {
        val Factory: ViewModelProvider.Factory = viewModelFactory {
            initializer {
                val app = this[ViewModelProvider.AndroidViewModelFactory.APPLICATION_KEY] as PakaiJalanApplication
                MainViewModel(
                    app.container.repository, app.container.watchlist, app.container.fixes, app.container.syncLog,
                    app.container.suggestions, app.container.updates, app.container.alertStore,
                )
            }
        }
    }
}
