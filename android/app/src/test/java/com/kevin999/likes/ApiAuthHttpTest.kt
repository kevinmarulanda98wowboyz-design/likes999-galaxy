package com.kevin999.likes

import com.kevin999.likes.data.ApiFactory
import com.kevin999.likes.data.LikesRepository
import com.kevin999.likes.data.SubmitOutcome
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.concurrent.TimeUnit

/**
 * End-to-end tests of the HTTP layer against a real [MockWebServer].
 *
 * These verify the parts a fake API cannot: that the API key is actually put on
 * the wire as `X-API-Key`, that it is omitted when unset, and that 401/403 are
 * classified as authentication/authorization failures rather than generic
 * network errors.
 *
 * Uses [runBlocking] rather than `runTest`: these tests do real socket I/O, and
 * `runTest`'s virtual clock would skip the waits that the server needs, which
 * deadlocks `takeRequest()`.
 */
class ApiAuthHttpTest {

    private lateinit var server: MockWebServer
    private val key = "k999_beef_" + "x".repeat(43)

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    private fun repoWithKey(provider: () -> String?) =
        LikesRepository(ApiFactory.create(server.url("/").toString(), apiKeyProvider = provider))

    private fun acceptedBody() = """
        {"accepted":true,"rejection_code":"","rejection_message":"",
         "request":{"id":1,"uid":"123456789","region":"BR","status":"simulado",
         "provider":"simulated","is_confirmed":false}}
    """.trimIndent()

    @Test
    fun `api key is sent as X-API-Key header`() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(200).setBody(acceptedBody()))
        val repo = repoWithKey { key }

        repo.submit("123456789", "BR", 10)

        val recorded = server.takeRequest(10, TimeUnit.SECONDS)
        assertEquals(key, recorded?.getHeader("X-API-Key"))
    }

    @Test
    fun `no key header is sent when none is configured`() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"No autorizado."}"""))
        val repo = repoWithKey { null }

        repo.submit("123456789", "BR", 10)

        val recorded = server.takeRequest(10, TimeUnit.SECONDS)
        assertNull(recorded?.getHeader("X-API-Key"))
    }

    @Test
    fun `401 becomes unauthorized, not a generic network error`() = runBlocking {
        server.enqueue(
            MockResponse().setResponseCode(401)
                .setBody("""{"detail":"No autorizado."}"""),
        )
        val repo = repoWithKey { key }
        val outcome = repo.submit("123456789", "BR", 10)
        assertTrue(outcome is SubmitOutcome.Unauthorized)
    }

    @Test
    fun `403 becomes forbidden`() = runBlocking {
        server.enqueue(
            MockResponse().setResponseCode(403)
                .setBody("""{"detail":"Permisos insuficientes."}"""),
        )
        val repo = repoWithKey { key }
        val outcome = repo.submit("123456789", "BR", 10)
        assertTrue(outcome is SubmitOutcome.Forbidden)
    }

    @Test
    fun `auth failure message never echoes the key`() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"No autorizado."}"""))
        val repo = repoWithKey { key }
        val outcome = repo.submit("123456789", "BR", 10) as SubmitOutcome.Unauthorized
        assertTrue(!outcome.message.contains(key))
        assertTrue(!outcome.message.contains("x".repeat(43)))
    }

    @Test
    fun `successful dry-run response is accepted but not confirmed`() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(200).setBody(acceptedBody()))
        val repo = repoWithKey { key }
        val outcome = repo.submit("123456789", "BR", 10) as SubmitOutcome.Accepted
        assertEquals("simulado", outcome.response.request.status)
        assertEquals(false, outcome.response.request.isConfirmed)
    }

    @Test
    fun `server error becomes a network error with the status code`() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(500).setBody("""{"detail":"boom"}"""))
        val repo = repoWithKey { key }
        val outcome = repo.submit("123456789", "BR", 10)
        assertTrue(outcome is SubmitOutcome.NetworkError)
        assertTrue((outcome as SubmitOutcome.NetworkError).message.contains("500"))
    }
}
