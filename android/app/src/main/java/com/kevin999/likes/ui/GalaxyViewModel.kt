package com.kevin999.likes.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.kevin999.likes.BuildConfig
import com.kevin999.likes.data.ApiFactory
import com.kevin999.likes.data.ApiKeyStore
import com.kevin999.likes.data.CatalogItemDto
import com.kevin999.likes.data.CatalogStatsDto
import com.kevin999.likes.data.GalaxyRepository
import com.kevin999.likes.data.OutfitPreview
import com.kevin999.likes.data.ProfileFullDto
import com.kevin999.likes.data.ProfileResponseDto
import com.kevin999.likes.data.ProfileScanDto
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** The five profile tabs. */
enum class ProfileTab(val label: String) {
    RESUMEN("Resumen"),
    ESTADISTICAS("Estadisticas"),
    EQUIPAMIENTO("Equipamiento"),
    CLAN_MASCOTA("Clan y mascota"),
    OBJETOS("Objetos"),
}

/** A user-facing, non-secret error plus a retry hint. */
data class UiError(val message: String, val retryable: Boolean = true)

/** Immutable UI state for the GALAXY screen. */
data class GalaxyUiState(
    val backendUrl: String = BuildConfig.DEFAULT_API_BASE_URL,
    val uid: String = "",
    val region: String = "",
    val busy: Boolean = false,
    val hasApiKey: Boolean = false,
    val apiKeyMasked: String = "",

    val profile: ProfileResponseDto? = null,
    val preview: OutfitPreview? = null,
    val tab: ProfileTab = ProfileTab.RESUMEN,

    // Candidate regions surfaced when the backend could not pick one.
    val candidateRegions: List<String> = emptyList(),
    val regionAmbiguous: Boolean = false,

    val catalogStats: CatalogStatsDto? = null,
    val catalogQuery: String = "",
    val catalogResults: List<CatalogItemDto> = emptyList(),
    val catalogTotal: Int = 0,
    val catalogBusy: Boolean = false,

    val error: UiError? = null,
    val notice: String? = null,
    /** True while a previously successful profile is being refreshed. */
    val refreshing: Boolean = false,

    // M69: the flat UID scan, shown alongside the full profile.
    val scan: ProfileScanDto? = null,
    val scanBusy: Boolean = false,
)

/**
 * ViewModel for profile exploration.
 *
 * It holds no secret in state: the API key is read per request from the store
 * and never copied into [GalaxyUiState]. Sample data is never presented as a
 * real profile — the state keeps `isRealData` so the UI can say which it is.
 */
class GalaxyViewModel(
    private val keyStore: ApiKeyStore,
) : ViewModel() {

    private val _state = MutableStateFlow(GalaxyUiState())
    val state: StateFlow<GalaxyUiState> = _state.asStateFlow()

    private var repository: GalaxyRepository =
        GalaxyRepository(
            ApiFactory.create(BuildConfig.DEFAULT_API_BASE_URL, apiKeyProvider = { keyStore.load() })
        )

    private var profileJob: Job? = null

    init {
        refreshKeyState()
    }

    private fun refreshKeyState() {
        val stored = keyStore.load()
        _state.update {
            it.copy(hasApiKey = !stored.isNullOrBlank(), apiKeyMasked = mask(stored))
        }
    }

    private fun mask(key: String?): String {
        if (key.isNullOrBlank()) return ""
        return if (key.length <= 8) "****" else "${key.take(4)}****${key.takeLast(4)}"
    }

    fun onBackendUrlChange(value: String) {
        _state.update { it.copy(backendUrl = value) }
        repository = GalaxyRepository(
            ApiFactory.create(value, apiKeyProvider = { keyStore.load() })
        )
    }

    fun onApiKeySubmit(rawKey: String): Boolean {
        val trimmed = rawKey.trim()
        if (trimmed.isEmpty()) {
            _state.update { it.copy(error = UiError("La clave no puede estar vacia.", retryable = false)) }
            return false
        }
        keyStore.save(trimmed)
        refreshKeyState()
        _state.update { it.copy(error = null, notice = "Clave guardada de forma segura.") }
        return true
    }

    fun onApiKeyClear() {
        keyStore.clear()
        refreshKeyState()
        _state.update { it.copy(error = null, notice = "Clave eliminada.") }
    }

    fun onUidChange(value: String) {
        _state.update { it.copy(uid = value.filter { c -> c.isDigit() }) }
    }

    fun onRegionChange(value: String) {
        _state.update { it.copy(region = value.uppercase()) }
    }

    fun onTabChange(tab: ProfileTab) {
        _state.update { it.copy(tab = tab) }
    }

    fun dismissError() {
        _state.update { it.copy(error = null, notice = null) }
    }

    /** Loads the profile for the current UID. Read-only. */
    fun explore() {
        val current = _state.value
        val uid = current.uid.trim()
        if (uid.isEmpty()) {
            _state.update { it.copy(error = UiError("Introduce un UID.", retryable = false)) }
            return
        }
        if (!current.hasApiKey) {
            _state.update {
                it.copy(error = UiError("Configura la clave de API del backend.", retryable = false))
            }
            return
        }

        val region = current.region.trim().ifBlank { null }
        val hadProfile = current.profile != null
        profileJob?.cancel()
        profileJob = viewModelScope.launch {
            _state.update {
                it.copy(busy = !hadProfile, refreshing = hadProfile, error = null, notice = null)
            }
            repository.profile(uid, region)
                .onSuccess { response -> applyProfile(response, region) }
                .onFailure { t -> applyFailure(t) }
            _state.update { it.copy(busy = false, refreshing = false) }
        }
    }

    /** Re-runs the last lookup, bypassing any client-side reuse. */
    fun refreshProfile() = explore()

    /**
     * Runs the M69 flat scan for the current UID. Read-only.
     *
     * It is separate from [explore] on purpose: the scan never dispatches a like
     * and never asks for a credential, so it can run without the full profile
     * machinery. The region is passed as a hint only; the backend decides
     * whether it can be confirmed.
     */
    fun scan() {
        val current = _state.value
        val uid = current.uid.trim()
        if (uid.isEmpty()) {
            _state.update { it.copy(error = UiError("Introduce un UID.", retryable = false)) }
            return
        }
        if (!current.hasApiKey) {
            _state.update {
                it.copy(error = UiError("Configura la clave de API del backend.", retryable = false))
            }
            return
        }
        val region = current.region.trim().ifBlank { null }
        viewModelScope.launch {
            _state.update { it.copy(scanBusy = true, error = null) }
            repository.scan(uid, region)
                .onSuccess { result -> _state.update { it.copy(scan = result) } }
                .onFailure { t -> applyFailure(t) }
            _state.update { it.copy(scanBusy = false) }
        }
    }

    private fun applyProfile(response: ProfileResponseDto, requestedRegion: String?) {
        _state.update { state ->
            state.copy(
                profile = response,
                preview = response.profile?.let { repository.outfitPreview(it) },
                // The backend reports ambiguity explicitly; the app never
                // infers a region from prose.
                regionAmbiguous = response.regionAmbiguous,
                candidateRegions = response.candidateRegions,
                // Adopt the region only when the backend pinned a single one.
                region = response.region ?: state.region,
                notice = buildNotice(response),
                error = null,
            )
        }
    }

    private fun buildNotice(response: ProfileResponseDto): String = buildString {
        when {
            response.status == "completa" -> append("Perfil completo.")
            response.status == "parcial" -> append("Perfil parcial: faltan secciones.")
            response.status == "no_encontrado" -> append("UID no encontrado.")
            response.status == "no_consultado" -> append("Consulta no realizada.")
            else -> append("Estado: ${response.status}")
        }
        if (!response.isRealData) {
            append(" Datos de EJEMPLO (fuente ${response.source}); no es el perfil real.")
        }
        if (response.cache.hit) {
            append(" Servido desde cache (${response.cache.ageSeconds.toInt()} s).")
        }
    }

    private fun applyFailure(t: Throwable) {
        val error = when {
            t is retrofit2.HttpException && t.code() == 401 ->
                UiError("Clave de API ausente o rechazada.", retryable = false)
            t is retrofit2.HttpException && t.code() == 403 ->
                UiError("La clave no tiene permisos suficientes.", retryable = false)
            t is retrofit2.HttpException && t.code() == 429 ->
                UiError("El backend limito las peticiones. Intenta mas tarde.")
            t is java.io.IOException ->
                UiError("No se pudo contactar con el backend: ${t.message ?: "error de red"}")
            else -> UiError(t.message ?: "Error desconocido.")
        }
        _state.update { it.copy(error = error) }
    }

    /** Loads catalog provenance for the Objetos tab. */
    fun loadCatalogStats() {
        viewModelScope.launch {
            repository.stats().onSuccess { stats ->
                _state.update { it.copy(catalogStats = stats) }
            }
        }
    }

    fun onCatalogQueryChange(value: String) {
        _state.update { it.copy(catalogQuery = value) }
    }

    /** Searches the catalog. Pagination is explicit via [offset]. */
    fun searchCatalog(offset: Int = 0) {
        val current = _state.value
        viewModelScope.launch {
            _state.update { it.copy(catalogBusy = true) }
            repository.search(
                query = current.catalogQuery.trim(),
                limit = 30,
                offset = offset,
            )
                .onSuccess { page ->
                    _state.update {
                        it.copy(
                            catalogResults = page.items,
                            catalogTotal = page.total,
                            catalogBusy = false,
                        )
                    }
                }
                .onFailure { t ->
                    _state.update {
                        it.copy(catalogBusy = false, error = UiError(t.message ?: "Error de catalogo."))
                    }
                }
        }
    }
}
