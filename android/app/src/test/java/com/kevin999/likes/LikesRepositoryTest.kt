package com.kevin999.likes

import com.kevin999.likes.data.LikeRequestDto
import com.kevin999.likes.data.SubmitOutcome
import com.kevin999.likes.data.SubmitResponseDto
import com.kevin999.likes.data.LikesApi
import com.kevin999.likes.data.LikesRepository
import com.kevin999.likes.data.LikeRequestPayload
import com.kevin999.likes.data.ProviderDto
import com.kevin999.likes.data.ProfileDto
import com.kevin999.likes.data.ProfileRequestPayload
import com.kevin999.likes.data.ProfileResponseDto
import com.kevin999.likes.data.CatalogSearchDto
import com.kevin999.likes.data.CatalogStatsDto
import com.kevin999.likes.data.ResolvePayload
import com.kevin999.likes.data.ResolveResponseDto
import com.kevin999.likes.data.ScanPayload
import com.kevin999.likes.data.HealthDto
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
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
        private val resolveResponse: ResolveResponseDto? = null,
        private val throwOnResolve: Boolean = false,
    ) : LikesApi {
        override suspend fun health() = HealthDto("ok", "LIKES 999", "0.1.0", "simulated", true, "sqlite")
        override suspend fun providers() = listOf(
            ProviderDto(
                key = "simulated",
                displayName = "Proveedor simulado",
                version = "1.0.0",
                supportsReading = true,
                supportsDispatch = true,
                performsRealSideEffects = false,
                authorized = false,
                regions = listOf("BR", "SAC"),
            ),
        )
        override suspend fun submit(payload: LikeRequestPayload): SubmitResponseDto {
            if (throwOnSubmit) throw RuntimeException("boom")
            return response!!
        }
        override suspend fun resolve(payload: ResolvePayload): ResolveResponseDto {
            if (throwOnResolve) throw RuntimeException("boom")
            return resolveResponse!!
        }
        override suspend fun profile(payload: ProfileRequestPayload) =
            throw UnsupportedOperationException("no usado en este test")
        override suspend fun scan(payload: ScanPayload) =
            throw UnsupportedOperationException("no usado en este test")
        override suspend fun catalogSearch(
            query: String,
            slot: String?,
            category: String?,
            rarity: String?,
            limit: Int,
            offset: Int,
        ) = throw UnsupportedOperationException("no usado en este test")
        override suspend fun catalogStats() =
            throw UnsupportedOperationException("no usado en este test")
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

    // ------------------------------------------------------------------ //
    // Phase 2: profile/region resolution
    // ------------------------------------------------------------------ //

    @Test
    fun `resolved profile carries a single region`() = runTest {
        val dto = ResolveResponseDto(
            resolved = true,
            profile = ProfileDto(
                uid = "200000002",
                status = "resuelta",
                nickname = "IndiaPlayer",
                region = "IND",
                likes = 555,
                source = "offline-catalog:1.0.0",
                candidateRegions = listOf("IND"),
                likesVerified = true,
            ),
        )
        val repo = LikesRepository(FakeApi(resolveResponse = dto))
        val profile = repo.resolve("200000002").getOrThrow().profile
        assertEquals("resuelta", profile.status)
        assertEquals("IND", profile.region)
        assertEquals(true, profile.likesVerified)
    }

    @Test
    fun `ambiguous profile has no region and lists candidates`() = runTest {
        val dto = ResolveResponseDto(
            resolved = false,
            profile = ProfileDto(
                uid = "100000001",
                status = "ambigua",
                nickname = "JugadorBR",
                region = null,
                likes = 1234,
                source = "offline-catalog:1.0.0",
                candidateRegions = listOf("BR", "LATAM", "NA", "SAC", "US"),
                likesVerified = true,
            ),
        )
        val repo = LikesRepository(FakeApi(resolveResponse = dto))
        val profile = repo.resolve("100000001").getOrThrow().profile
        assertEquals("ambigua", profile.status)
        // The app must not substitute a default region.
        assertEquals(null, profile.region)
        assertTrue(profile.candidateRegions.contains("BR"))
    }

    @Test
    fun `resolve network failure is surfaced as a failure, not a profile`() = runTest {
        val repo = LikesRepository(FakeApi(throwOnResolve = true))
        assertTrue(repo.resolve("123456789").isFailure)
    }

    @Test
    fun `provider without real side effects is never reported as authorized`() = runTest {
        val repo = LikesRepository(FakeApi())
        val provider = repo.providers().getOrThrow().single()
        // The simulated provider must never look like a live dispatch path.
        assertFalse(provider.performsRealSideEffects)
        assertFalse(provider.authorized)
    }

    @Test
    fun `authorization flags survive deserialization from the backend JSON`() {
        val json = """
            {"key":"x","display_name":"X","version":"1.0.0",
             "supports_reading":true,"supports_dispatch":true,
             "performs_real_side_effects":true,"authorized":false,
             "regions":["BR"]}
        """.trimIndent()
        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        val dto = moshi.adapter(ProviderDto::class.java).fromJson(json)!!
        // A real-effects provider that is not authorized must be visibly blocked.
        assertTrue(dto.performsRealSideEffects)
        assertFalse(dto.authorized)
    }

    @Test
    fun `unknown provider fields from a newer backend do not crash the app`() {
        val json = """
            {"key":"x","display_name":"X","future_field":123,"regions":[]}
        """.trimIndent()
        val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()
        val dto = moshi.adapter(ProviderDto::class.java).fromJson(json)
        assertNotNull(dto)
    }
}
