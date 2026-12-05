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
import net.pujakarya.pakaijalan.data.local.WatchlistStore
import net.pujakarya.pakaijalan.domain.FeedSnapshot
import net.pujakarya.pakaijalan.domain.RadarFilters
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.domain.StatusFilter
import retrofit2.HttpException

enum class AppTab(val label: String) {
    RADAR("Radar"),
    OTHER_LOCAL("Other Local"),
    DIRECTORY("Top 100"),
    SEARCH("Search"),
}

data class UiControls(
    val tab: AppTab = AppTab.RADAR,
    val filters: RadarFilters = RadarFilters(),
    val searchQuery: String = "",
    val directoryQuery: String = "",
    val directoryTier: Int? = null,
    val directoryCategory: String? = null,
    val showLegacy: Boolean = true,
    val selectedItemId: String? = null,
    val isRefreshing: Boolean = false,
    val message: String? = null,
)

data class UiState(
    val snapshot: FeedSnapshot = FeedSnapshot.EMPTY,
    val controls: UiControls = UiControls(),
    val watchlist: Set<String> = emptySet(),
)

class MainViewModel(
    private val repository: FeedRepository,
    private val watchlistStore: WatchlistStore,
) : ViewModel() {

    private val controls = MutableStateFlow(UiControls())

    val state: StateFlow<UiState> = combine(repository.snapshot, controls, watchlistStore.ids) { snap, c, w ->
        UiState(snapshot = snap, controls = c, watchlist = w)
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), UiState())

    init {
        viewModelScope.launch {
            repository.loadLocal()
            refresh(auto = true)
        }
    }

    fun refresh(auto: Boolean = false) {
        if (controls.value.isRefreshing) return
        controls.update { it.copy(isRefreshing = true) }
        viewModelScope.launch {
            val result = repository.refresh()
            val error = result.exceptionOrNull()
            controls.update {
                it.copy(
                    isRefreshing = false,
                    message = when {
                        error == null -> if (auto) null else "Feed updated"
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

    fun selectTab(tab: AppTab) = controls.update {
        if (it.tab == tab) it.copy(selectedItemId = null) else it.copy(tab = tab, selectedItemId = null)
    }

    fun setCategory(category: String) = controls.update { it.copy(filters = it.filters.copy(category = category)) }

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

    fun setDirectoryQuery(q: String) = controls.update { it.copy(directoryQuery = q) }

    fun setDirectoryTier(tier: Int?) = controls.update { it.copy(directoryTier = tier) }

    fun setDirectoryCategory(category: String?) = controls.update { it.copy(directoryCategory = category) }

    fun setShowLegacy(show: Boolean) = controls.update { it.copy(showLegacy = show) }

    fun select(itemId: String) = controls.update { it.copy(selectedItemId = itemId) }

    fun closeDetail() = controls.update { it.copy(selectedItemId = null) }

    fun toggleBookmark(itemId: String) {
        viewModelScope.launch { watchlistStore.toggle(itemId) }
    }

    companion object {
        val Factory: ViewModelProvider.Factory = viewModelFactory {
            initializer {
                val app = this[ViewModelProvider.AndroidViewModelFactory.APPLICATION_KEY] as PakaiJalanApplication
                MainViewModel(app.container.repository, app.container.watchlist)
            }
        }
    }
}
