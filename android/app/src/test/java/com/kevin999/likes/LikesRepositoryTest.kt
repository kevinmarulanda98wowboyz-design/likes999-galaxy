package com.kevin999.likes

import com.kevin999.likes.data.LikeRequestDto
import com.kevin999.likes.data.SubmitOutcome
import com.kevin999.likes.data.SubmitResponseDto
import com.kevin999.likes.data.LikesApi
import com.kevin999.likes.data.LikesRepository
import com.kevin999.likes.data.LikeRequestPayload
import com.kevin999.likes.data.ProviderDto
import com.kevin999.likes.data.HealthDto
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Repository tests against a fake [LikesApi]. They assert that the app never
 * treats a provider self-report as a confirmed delivery, mirroring the backend
 * invariant on the client side.
 */
class LikesRepositoryTest {

    private fun sample(id: Long, status: String, confirmed: Boolean) = LikeRequestDto(
        id = id,
        uid = "123456789",
        region = "BR",
        status = status,
        provider = "simulated",
        isConfirmed = confirmed,
        likesBefore = if (confirmed) 100 else null,
        likesAfter = if (confirmed) 130 else null,
        likesAdded = if (confirmed) 30 else null,
    )

    private inner class FakeApi(
        private val response: SubmitResponseDto? = null,
        private val throwOnSubmit: Boolean = false,
    ) : LikesApi {
        override suspend fun health() = HealthDto("ok", "LIKES 999", "0.1.0", "simulated", true, "sqlite")
        override suspend fun providers() = listOf(
            ProviderDto("simulated", "Proveedor simulado", "1.0.0", true, true, listOf("BR", "SAC")),
        )
        override suspend fun submit(payload: LikeRequestPayload): SubmitResponseDto {
            if (throwOnSubmit) throw RuntimeException("boom")
            return response!!
        }
        override suspend fun listRequests(limit: Int, region: String?) = emptyList<LikeRequestDto>()
        override suspend fun getRequest(id: Long) = sample(id, "simulado", confirmed = false)
    }

    @Test
    fun `accepted dry run is reported as accepted but not confirmed`() = runTest {
        val dto = SubmitResponseDto(
            accepted = true,
            request = sample(1, "simulado", confirmed = false),
        )
        val repo = LikesRepository(FakeApi(response = dto))
        val outcome = repo.submit("123456789", "BR", 50)
        assertTrue(outcome is SubmitOutcome.Accepted)
        val request = (outcome as SubmitOutcome.Accepted).response.request
        assertEquals("simulado", request.status)
        assertEquals(false, request.isConfirmed)
    }

    @Test
    fun `rejected response surfaces the backend code`() = runTest {
        val dto = SubmitResponseDto(
            accepted = false,
            rejectionCode = "duplicado_en_espera",
            rejectionMessage = "Ya existe una solicitud reciente.",
            request = sample(2, "rechazado", confirmed = false),
        )
        val repo = LikesRepository(FakeApi(response = dto))
        val outcome = repo.submit("123456789", "BR", 50)
        assertTrue(outcome is SubmitOutcome.Rejected)
        assertEquals("duplicado_en_espera", (outcome as SubmitOutcome.Rejected).code)
    }

    @Test
    fun `network failure is a network error, never a success`() = runTest {
        val repo = LikesRepository(FakeApi(throwOnSubmit = true))
        val outcome = repo.submit("123456789", "BR", 50)
        assertTrue(outcome is SubmitOutcome.NetworkError)
    }

    @Test
    fun `confirmed request exposes measured before and after`() = runTest {
        val dto = SubmitResponseDto(
            accepted = true,
            request = sample(3, "confirmado", confirmed = true),
        )
        val repo = LikesRepository(FakeApi(response = dto))
        val request = (repo.submit("123456789", "BR", 30) as SubmitOutcome.Accepted).response.request
        assertEquals(true, request.isConfirmed)
        assertEquals(100, request.likesBefore)
        assertEquals(130, request.likesAfter)
        assertEquals(30, request.likesAdded)
    }
}
