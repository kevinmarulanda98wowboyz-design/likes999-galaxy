package com.kevin999.likes

import com.kevin999.likes.data.ApiFactory
import com.kevin999.likes.data.GalaxyRepository
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.concurrent.TimeUnit

/**
 * End-to-end HTTP tests for the GALAXY profile and catalog calls.
 *
 * These run against a real [MockWebServer] so they exercise the actual wire
 * behaviour a fake API cannot: the request path, the query parameters, the
 * method, and the way the DTOs are parsed back. They also pin the read-only
 * contract — every GALAXY call must be a GET or a POST to a read endpoint, and
 * must carry the API key.
 */
class GalaxyHttpTest {

    private lateinit var server: MockWebServer
    private val key = "k999_beef_" + "y".repeat(43)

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

    private val profileJson = """
        {
          "uid": "100000001",
          "status": "completa",
          "region": "BR",
          "detail": "",
          "http_status": 200,
          "latency_ms": 41,
          "is_real_data": true,
          "source": "remote-http",
          "cache": {"hit": false, "age_seconds": 0.0, "ttl_seconds": 300, "remaining_seconds": 300.0},
          "region_ambiguous": false,
          "candidate_regions": [],
          "profile": {
            "uid": "100000001",
            "source": "remote-http",
            "fetched_at": "2026-01-01T00:00:00+00:00",
            "basic": {
              "nickname": {"value": "Harold", "status": "disponible", "note": ""},
              "likes": {"value": 61695, "status": "disponible", "note": ""}
            },
            "social": {},
            "ranks": {
              "matches": {"value": null, "status": "no_consultado", "note": ""}
            },
            "cosmetics": {},
            "clan": {},
            "pet": {},
            "equipped": [
              {"slot": "torso", "item_id": "203000001", "name": "Singlet",
               "rarity": "GREEN", "catalog_known": true,
               "image_url": "https://cdn.example/203000001.webp",
               "image_status": "referencia"},
              {"slot": "piernas", "item_id": "204000001", "name": null,
               "catalog_known": false, "image_url": null, "image_status": "ausente"}
            ],
            "sections": {"basico": "disponible"}
          }
        }
    """.trimIndent()

    @Test
    fun `profile request is a POST to api profile carrying the key`() = runBlocking {
        server.enqueue(MockResponse().setBody(profileJson).setResponseCode(200))

        val result = repo().profile("100000001", "BR")

        assertTrue(result.isSuccess)
        val sent = server.takeRequest(2, TimeUnit.SECONDS)!!
        assertEquals("POST", sent.method)
        assertEquals("/api/profile", sent.path)
        assertEquals(key, sent.getHeader("X-API-Key"))
        val body = sent.body.readUtf8()
        assertTrue(body.contains("100000001"))
        assertTrue(body.contains("BR"))
    }

    @Test
    fun `profile response is parsed including unknown equipment`() = runBlocking {
        server.enqueue(MockResponse().setBody(profileJson).setResponseCode(200))

        val dto = repo().profile("100000001", "BR").getOrThrow()

        assertTrue(dto.isUsable)
        assertTrue(dto.isRealData)
        assertEquals("BR", dto.region)
        val profile = dto.profile!!
        assertEquals("Harold", profile.basic["nickname"]!!.asText())
        assertEquals("61695", profile.basic["likes"]!!.asText())
        // A stats field nobody queried must stay unknown on the client too.
        assertNull(profile.ranks["matches"]!!.asText())
        assertEquals(2, profile.equipped.size)
        val legs = profile.equipped.first { it.slot == "piernas" }
        assertFalse(legs.catalogKnown)
        assertNull(legs.imageUrl)
    }

    @Test
    fun `ambiguity is surfaced without a guessed region`() = runBlocking {
        server.enqueue(
            MockResponse().setBody(
                """
                {"uid":"100000001","status":"no_consultado","region":null,
                 "detail":"Region ambigua","is_real_data":true,"source":"remote-http",
                 "cache":{"hit":false,"ttl_seconds":300},
                 "region_ambiguous":true,"candidate_regions":["BR","LATAM","NA","SAC","US"],
                 "profile":null}
                """.trimIndent()
            ).setResponseCode(200)
        )

        val dto = repo().profile("100000001", null).getOrThrow()

        assertTrue(dto.regionAmbiguous)
        assertEquals(listOf("BR", "LATAM", "NA", "SAC", "US"), dto.candidateRegions)
        assertNull(dto.region)
        assertFalse(dto.isUsable)
    }

    @Test
    fun `catalog search sends query parameters as a GET`() = runBlocking {
        server.enqueue(
            MockResponse().setBody(
                """{"items":[{"item_id":"1300000126","name":"Pug","slot":"mascota",
                   "rarity":"ORANGE","known":true}],"total":1,"limit":30,"offset":0,
                   "query":"pug","available":true}"""
            ).setResponseCode(200)
        )

        val page = repo().search(query = "pug", slot = "mascota", limit = 30).getOrThrow()

        val sent = server.takeRequest(2, TimeUnit.SECONDS)!!
        assertEquals("GET", sent.method)
        assertTrue(sent.path!!.startsWith("/api/catalog/search"))
        assertTrue(sent.path!!.contains("q=pug"))
        assertTrue(sent.path!!.contains("slot=mascota"))
        assertEquals(1, page.total)
        assertEquals("Pug", page.items[0].name)
    }

    @Test
    fun `catalog stats are parsed with provenance`() = runBlocking {
        server.enqueue(
            MockResponse().setBody(
                """{"available":true,"version":"2025-09-06","item_count":30588,
                   "sources":{"jinix6/ItemID":30588},"categories":{"CLOTHES":100},
                   "slots":{"torso":2147},"content_sha256":"e3634963",
                   "loaded_from":"catalog.json","problems":[],
                   "icon_cdn_template":"https://cdn.example/{id}.webp"}"""
            ).setResponseCode(200)
        )

        val stats = repo().stats().getOrThrow()

        assertTrue(stats.available)
        assertEquals(30588, stats.itemCount)
        assertEquals("2025-09-06", stats.version)
        assertEquals(2147, stats.slots["torso"])
    }

    @Test
    fun `an unknown item parses as not known with no image`() = runBlocking {
        server.enqueue(
            MockResponse().setBody(
                """{"items":[{"item_id":"999","name":null,"category":null,"rarity":null,
                   "slot":"otro","known":false,"image_url":null,"image_status":"ausente"}],
                   "total":1,"limit":30,"offset":0,"query":"999","available":true}"""
            ).setResponseCode(200)
        )

        val page = repo().search(query = "999").getOrThrow()

        val item = page.items.single()
        assertFalse(item.known)
        assertNull(item.name)
        assertNull(item.imageUrl)
    }

    @Test
    fun `a 401 surfaces as a failure not a silent empty profile`() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(401))

        val result = repo().profile("100000001", "BR")

        assertTrue(result.isFailure)
    }

    @Test
    fun `profile lookup never issues a mutating verb other than the read POST`() = runBlocking {
        server.enqueue(MockResponse().setBody(profileJson).setResponseCode(200))
        repo().profile("100000001", "BR").getOrThrow()
        val sent = server.takeRequest(2, TimeUnit.SECONDS)!!
        // The profile endpoint is a POST by design (the UID is in the body),
        // but it is a read; what matters is that it is not one of the
        // request-creation paths.
        assertFalse(sent.path!!.contains("/api/requests"))
    }
}
