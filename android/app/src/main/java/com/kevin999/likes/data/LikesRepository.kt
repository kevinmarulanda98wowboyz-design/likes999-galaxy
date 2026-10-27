package com.kevin999.likes.data

/** Result of a submission attempt, in a form the UI can render directly. */
sealed interface SubmitOutcome {
    data class Accepted(val response: SubmitResponseDto) : SubmitOutcome
    data class Rejected(val code: String, val message: String) : SubmitOutcome
    data class NetworkError(val message: String) : SubmitOutcome
}

class LikesRepository(private val api: LikesApi) {

    suspend fun health(): Result<HealthDto> = runCatching { api.health() }

    suspend fun providers(): Result<List<ProviderDto>> = runCatching { api.providers() }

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
            SubmitOutcome.NetworkError(t.message ?: "Error de red desconocido.")
        }
    }
}
