package com.kevin999.likes.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.kevin999.likes.BuildConfig
import com.kevin999.likes.data.ApiFactory
import com.kevin999.likes.data.ApiKeyStore
import com.kevin999.likes.data.ApiKeyValidator
import com.kevin999.likes.data.HealthDto
import com.kevin999.likes.data.InMemoryApiKeyStore
import com.kevin999.likes.data.LikeRequestDto
import com.kevin999.likes.data.LikesRepository
import com.kevin999.likes.data.ProviderDto
import com.kevin999.likes.data.ProfileDto
import com.kevin999.likes.data.SubmitOutcome
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** Immutable UI state. */
data class UiState(
    val backendUrl: String = BuildConfig.DEFAULT_API_BASE_URL,
    val uid: String = "",
    val region: String = "BR",
    val amount: String = "0",
    val busy: Boolean = false,
    val health: HealthDto? = null,
    val providers: List<ProviderDto> = emptyList(),
    val history: List<LikeRequestDto> = emptyList(),
    val lastMessage: String? = null,
    val lastMessageIsError: Boolean = false,
    //: True when a key is stored. The key itself is never held in UI state.
    val hasApiKey: Boolean = false,
    //: Masked key for display only (never the full secret).
    val apiKeyMasked: String = "",
    //: Set when the backend rejected our credentials; clears on a new key.
    val authError: String? = null,
    //: Result of the last read-only profile lookup, if any.
    val profile: ProfileDto? = null,
    //: True while a profile lookup is in flight.
    val resolving: Boolean = false,
    //: True when the backend could not pin a single region code.
    val regionAmbiguous: Boolean = false,
)

class LikesViewModel(
    private val keyStore: ApiKeyStore = InMemoryApiKeyStore(),
) : ViewModel() {

    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()

    // The key is read lazily per request from the store; it never lives in state.
    private var repository: LikesRepository =
        LikesRepository(ApiFactory.create(BuildConfig.DEFAULT_API_BASE_URL, apiKeyProvider = { keyStore.load() }))

    init {
        refreshApiKeyState()
    }

    private fun refreshApiKeyState() {
        val stored = keyStore.load()
        _state.update {
            it.copy(
                hasApiKey = !stored.isNullOrBlank(),
                apiKeyMasked = ApiKeyValidator.mask(stored),
            )
        }
    }

    fun onBackendUrlChange(value: String) {
        _state.update { it.copy(backendUrl = value) }
        repository = LikesRepository(ApiFactory.create(value, apiKeyProvider = { keyStore.load() }))
    }

    /**
     * Validates and stores the API key. Blank input clears it. The key is never
     * copied into [UiState] and never logged.
     */
    fun onApiKeySubmit(rawKey: String): Boolean {
        val reason = ApiKeyValidator.reason(rawKey)
        if (reason != null) {
            _state.update { it.copy(lastMessage = reason, lastMessageIsError = true) }
            return false
        }
        keyStore.save(rawKey)
        refreshApiKeyState()
        _state.update {
            it.copy(
                lastMessage = "Clave de API guardada de forma segura.",
                lastMessageIsError = false,
                authError = null,
            )
        }
        return true
    }

    fun onApiKeyClear() {
        keyStore.clear()
        refreshApiKeyState()
        _state.update {
            it.copy(
                lastMessage = "Clave de API eliminada.",
                lastMessageIsError = false,
                authError = null,
            )
        }
    }

    fun onUidChange(value: String) {
        // Digits only: the backend rejects anything else anyway.
        _state.update { it.copy(uid = value.filter { c -> c.isDigit() }) }
    }

    /**
     * Resolves the current UID to a profile and region via the read-only
     * backend endpoint.
     *
     * On a conclusive result the region field is filled in automatically. On an
     * ambiguous result the field is left untouched and the candidate regions
     * are surfaced, so the operator picks one deliberately instead of the app
     * guessing.
     */
    fun resolveProfile() {
        val uid = _state.value.uid.trim()
        if (uid.isEmpty()) {
            _state.update {
                it.copy(lastMessage = "Introduce un UID.", lastMessageIsError = true)
            }
            return
        }
        if (!_state.value.hasApiKey) {
            _state.update {
                it.copy(
                    lastMessage = "Configura primero la clave de API del backend.",
                    lastMessageIsError = true,
                )
            }
            return
        }

        viewModelScope.launch {
            _state.update { it.copy(resolving = true, lastMessage = null) }
            repository.resolve(uid)
                .onSuccess { response ->
                    val p = response.profile
                    val message = buildString {
                        append("Resolucion: ${p.status}")
                        if (!p.nickname.isNullOrBlank()) append(" | ${p.nickname}")
                        if (p.likesVerified && p.likes != null) {
                            append(" | ${p.likes} likes (medidos)")
                        } else {
                            append(" | contador no verificado")
                        }
                    }
                    _state.update {
                        it.copy(
                            profile = p,
                            resolving = false,
                            // Only adopt the region when it is a single code.
                            region = p.region ?: it.region,
                            regionAmbiguous = p.region == null,
                            lastMessage = message,
                            lastMessageIsError = false,
                        )
                    }
                }
                .onFailure { t ->
                    _state.update {
                        it.copy(
                            resolving = false,
                            regionAmbiguous = false,
                            lastMessage = "No se pudo resolver el perfil: " +
                                (t.message ?: "error desconocido"),
                            lastMessageIsError = true,
                            authError = authErrorFor(t) ?: it.authError,
                        )
                    }
                }
        }
    }

    fun onRegionChange(value: String) {
        _state.update { it.copy(region = value.uppercase()) }
    }

    fun onAmountChange(value: String) {
        _state.update { it.copy(amount = value.filter { c -> c.isDigit() }) }
    }

    fun refresh() {
        viewModelScope.launch {
            _state.update { it.copy(busy = true) }
            repository.health().onSuccess { h -> _state.update { it.copy(health = h) } }
            repository.providers()
                .onSuccess { p -> _state.update { it.copy(providers = p) } }
                .onFailure { t ->
                    _state.update {
                        it.copy(authError = authErrorFor(t) ?: it.authError)
                    }
                }
            repository.history()
                .onSuccess { h -> _state.update { it.copy(history = h) } }
                .onFailure { t ->
                    _state.update {
                        it.copy(authError = authErrorFor(t) ?: it.authError)
                    }
                }
            _state.update { it.copy(busy = false) }
        }
    }

    /** Maps an authentication/authorization failure to a user-facing banner. */
    private fun authErrorFor(error: Throwable): String? = when {
        error is retrofit2.HttpException && error.code() == 401 ->
            "Clave de API ausente o rechazada. Configura una clave valida."
        error is retrofit2.HttpException && error.code() == 403 ->
            "La clave no tiene permisos suficientes para esta operacion."
        else -> null
    }

    fun submit() {
        val current = _state.value
        val uid = current.uid.trim()
        if (uid.isEmpty()) {
            _state.update {
                it.copy(lastMessage = "Introduce un UID.", lastMessageIsError = true)
            }
            return
        }
        if (!current.hasApiKey) {
            _state.update {
                it.copy(
                    lastMessage = "Configura primero la clave de API del backend.",
                    lastMessageIsError = true,
                )
            }
            return
        }
        val amount = current.amount.toIntOrNull() ?: 0

        viewModelScope.launch {
            _state.update { it.copy(busy = true, lastMessage = null) }
            when (val outcome = repository.submit(uid, current.region, amount)) {
                is SubmitOutcome.Accepted -> {
                    val r = outcome.response.request
                    val message = buildString {
                        append("Estado: ${r.status}")
                        if (r.isConfirmed && r.likesBefore != null && r.likesAfter != null) {
                            append(" | ${r.likesBefore} -> ${r.likesAfter}")
                            append(" (+${r.likesAdded ?: 0} confirmados)")
                        } else {
                            append(" | sin evidencia de likes confirmados")
                        }
                        append(" | ")
                        append(
                            VerificationLabels.summary(
                                outcome.response.provenance.ifBlank { r.provenance },
                                r.evidenceKind,
                            )
                        )
                    }
                    _state.update {
                        it.copy(lastMessage = message, lastMessageIsError = false)
                    }
                }
                is SubmitOutcome.Rejected -> {
                    _state.update {
                        it.copy(
                            lastMessage = "Rechazado (${outcome.code}): ${outcome.message}",
                            lastMessageIsError = true,
                        )
                    }
                }
                is SubmitOutcome.Unauthorized -> {
                    _state.update {
                        it.copy(
                            lastMessage = outcome.message,
                            lastMessageIsError = true,
                            authError = outcome.message,
                        )
                    }
                }
                is SubmitOutcome.Forbidden -> {
                    _state.update {
                        it.copy(
                            lastMessage = outcome.message,
                            lastMessageIsError = true,
                            authError = outcome.message,
                        )
                    }
                }
                is SubmitOutcome.NetworkError -> {
                    _state.update {
                        it.copy(
                            lastMessage = "Error de red: ${outcome.message}",
                            lastMessageIsError = true,
                        )
                    }
                }
            }
            repository.history().onSuccess { h -> _state.update { it.copy(history = h) } }
            _state.update { it.copy(busy = false) }
        }
    }
}
