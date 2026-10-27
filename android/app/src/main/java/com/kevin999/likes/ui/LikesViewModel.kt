package com.kevin999.likes.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.kevin999.likes.BuildConfig
import com.kevin999.likes.data.ApiFactory
import com.kevin999.likes.data.HealthDto
import com.kevin999.likes.data.LikeRequestDto
import com.kevin999.likes.data.LikesRepository
import com.kevin999.likes.data.ProviderDto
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
)

class LikesViewModel : ViewModel() {

    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()

    private var repository: LikesRepository =
        LikesRepository(ApiFactory.create(BuildConfig.DEFAULT_API_BASE_URL))

    fun onBackendUrlChange(value: String) {
        _state.update { it.copy(backendUrl = value) }
        repository = LikesRepository(ApiFactory.create(value))
    }

    fun onUidChange(value: String) {
        // Digits only: the backend rejects anything else anyway.
        _state.update { it.copy(uid = value.filter { c -> c.isDigit() }) }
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
            repository.providers().onSuccess { p -> _state.update { it.copy(providers = p) } }
            repository.history().onSuccess { h -> _state.update { it.copy(history = h) } }
            _state.update { it.copy(busy = false) }
        }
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
