package com.kevin999.likes.data

import retrofit2.HttpException
import java.io.IOException

/**
 * Result of a submission attempt, in a form the UI can render directly.
 *
 * Authentication failures are modelled explicitly so the UI can tell the
 * operator *why* nothing was sent, instead of collapsing everything into a
 * generic network error.
 */
sealed interface SubmitOutcome {
    data class Accepted(val response: SubmitResponseDto) : SubmitOutcome
    data class Rejected(val code: String, val message: String) : SubmitOutcome
    data class NetworkError(val message: String) : SubmitOutcome

    /** 401: no key configured, or the key was rejected by the backend. */
    data class Unauthorized(val message: String) : SubmitOutcome

    /** 403: the key is valid but lacks the required role. */
    data class Forbidden(val message: String) : SubmitOutcome
}

/**
 * Classifies a throwable into a [SubmitOutcome] without ever echoing a
 * credential. Only the HTTP status and a short, static explanation are used.
 */
object OutcomeClassifier {

    fun classify(error: Throwable): SubmitOutcome = when {
        error is HttpException -> when (error.code()) {
            401 -> SubmitOutcome.Unauthorized(
                "No autorizado: configura una clave de API valida en el backend.",
            )
            403 -> SubmitOutcome.Forbidden(
                "Permisos insuficientes: la clave no puede realizar esta operacion.",
            )
            else -> SubmitOutcome.NetworkError("El backend respondio ${error.code()}.")
        }
        error is IOException -> SubmitOutcome.NetworkError(
            "No se pudo contactar con el backend: ${error.message ?: "error de red"}",
        )
        else -> SubmitOutcome.NetworkError(error.message ?: "Error desconocido.")
    }
}

class LikesRepository(private val api: LikesApi) {

    suspend fun health(): Result<HealthDto> = runCatching { api.health() }

    suspend fun providers(): Result<List<ProviderDto>> = runCatching { api.providers() }

    /** Read-only profile/region lookup. Performs no dispatch. */
    suspend fun resolve(uid: String): Result<ResolveResponseDto> =
        runCatching { api.resolve(ResolvePayload(uid = uid)) }

    suspend fun history(limit: Int = 50, region: String? = null): Result<List<LikeRequestDto>> =
        runCatching { api.listRequests(limit = limit, region = region) }

    suspend fun submit(uid: String, region: String, amount: Int): SubmitOutcome {
        return try {
            val response = api.submit(LikeRequestPayload(uid = uid, region = region, amount = amount))
            if (response.accepted) {
                SubmitOutcome.Accepted(response)
            } else {
                SubmitOutcome.Rejected(response.rejectionCode, response.rejectionMessage)
            }
        } catch (t: Throwable) {
            OutcomeClassifier.classify(t)
        }
    }
}
