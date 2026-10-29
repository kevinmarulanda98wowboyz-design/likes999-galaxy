package com.kevin999.likes

import com.kevin999.likes.data.ApiFactory
import com.kevin999.likes.data.GalaxyRepository
import com.kevin999.likes.data.ScanPayload
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/**
 * HTTP tests for the M69 UID scan (`POST /api/scan`).
 *
 * They pin the read-only contract: the call is a POST to `api/scan`, carries
 * only the UID and an optional region, and parses the flat DTO back. They also
 * pin the honesty rules the UI relies on — an unconfirmed region is rendered as
 * unknown, and sample data is never presented as real.
 */
class ScanHttpTest {

    private lateinit var server: MockWebServer
    private val key = "k999_beef_" + "z".repeat(43)

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    private fun repo(): GalaxyRepository {
        val api = ApiFactory.create(server.url("/").toString(), apiKeyProvider = { key })
        return GalaxyRepository(api)
    }

    private val scanJson = """
        {
          "uid": "100000001",
          "region": "BR",
          "region_status": "confirmada",
          "region_note": "",
          "candidate_regions": [],
          "found": true,
          "data_status": "simulado",
          "nickname": "JugadorBR",
          "level": 65,
          "likes": 1234,
          "ranks": {"br": "318", "cs": "oculto"},
          "equipped": [
            {"slot": "torso", "item_id": "205000051", "name": "White Sport",
             "category": "CLOTHES", "rarity": "BLUE", "catalog_known": true,
             "image_url": "https://cdn.example/i.png"}
          ],
          "sections": {"basic": "disponible"},
          "source": "offline-sample",
          "is_real_data": false,
          "detail": "ok",
          "error_code": null,
          "cache": {"hit": false},
          "consulted_at": "2026-01-01T00:00:00+00:00"
        }
    """.trimIndent()

    @Test
    fun scanPostsToScanPathWithUidOnly() = runBlocking {
        server.enqueue(MockResponse().setBody(scanJson).setResponseCode(200))

        val result = repo().scan("100000001")

        val request = server.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/api/scan", request.path)
        assertEquals(key, request.getHeader("X-API-Key"))
        val body = request.body.readUtf8()
        assertTrue(body.contains("\"uid\":\"100000001\""))
        // No credential ever travels on this call.
        assertFalse(body.contains("password"))
        assertTrue(result.isSuccess)
    }

    @Test
    fun scanParsesFlatViewAndSampleLabel() = runBlocking {
        server.enqueue(MockResponse().setBody(scanJson).setResponseCode(200))

        val scan = repo().scan("100000001").getOrThrow()

        assertEquals("JugadorBR", scan.nickname)
        assertEquals(65, scan.level)
        assertEquals(1234, scan.likes)
        assertEquals("BR", scan.region)
        assertTrue(scan.hasConfirmedRegion)
        assertEquals("BR", scan.regionLabel())
        // Sample source: must never be presented as a real player.
        assertFalse(scan.isRealData)
        assertEquals("simulado", scan.dataStatus)
        assertEquals(1, scan.equipped.size)
        assertEquals("torso", scan.equipped.first().slot)
    }

    @Test
    fun scanParsesRankSummaryAndHidesOculto() = runBlocking {
        server.enqueue(MockResponse().setBody(scanJson).setResponseCode(200))

        val scan = repo().scan("100000001").getOrThrow()

        assertEquals("318", scan.rankLabel("br"))
        // A hidden rank stays "oculto": never replaced by a number.
        assertEquals("oculto", scan.rankLabel("cs"))
        assertNotEquals("0", scan.rankLabel("br"))
    }

    @Test
    fun absentRankIsReportedAsUnavailableNotZero() = runBlocking {
        server.enqueue(MockResponse().setBody(scanJson).setResponseCode(200))

        val scan = repo().scan("100000001").getOrThrow()

        // A slot the source did not answer is "no disponible", not "0".
        assertEquals("no disponible", scan.rankLabel("nope"))
    }

    @Test
    fun unknownRegionRendersAsUnknownNotACode() = runBlocking {
        val body = scanJson
            .replace("\"region\": \"BR\"", "\"region\": null")
            .replace("\"region_status\": \"confirmada\"", "\"region_status\": \"ambigua\"")
        server.enqueue(MockResponse().setBody(body).setResponseCode(200))

        val scan = repo().scan("100000001").getOrThrow()

        assertNull(scan.region)
        assertFalse(scan.hasConfirmedRegion)
        assertEquals("ambigua", scan.regionLabel())
    }

    @Test
    fun declaredRegionIsLabelledDeclared() = runBlocking {
        val body = scanJson.replace("\"region_status\": \"confirmada\"", "\"region_status\": \"declarada\"")
        server.enqueue(MockResponse().setBody(body).setResponseCode(200))

        val scan = repo().scan("100000001", "SAC").getOrThrow()

        assertFalse(scan.hasConfirmedRegion)
        assertEquals("BR (declarada)", scan.regionLabel())
    }

    @Test
    fun missingOptionalFieldsDoNotBreakParsing() = runBlocking {
        server.enqueue(
            MockResponse()
                .setBody("""{"uid":"1","found":false}""")
                .setResponseCode(200)
        )

        val scan = repo().scan("1").getOrThrow()

        assertFalse(scan.found)
        assertNull(scan.nickname)
        assertNull(scan.level)
        assertNull(scan.likes)
        assertEquals("desconocida", scan.regionLabel())
    }

    @Test
    fun regionHintIsSentWhenProvided() = runBlocking {
        server.enqueue(MockResponse().setBody(scanJson).setResponseCode(200))

        repo().scan("100000001", "SAC")

        val body = server.takeRequest().body.readUtf8()
        assertTrue(body.contains("\"region\":\"SAC\""))
    }
}
