package com.kevin999.likes

import com.kevin999.likes.data.LikeRequestDto
import com.kevin999.likes.data.SubmitResponseDto
import com.kevin999.likes.ui.VerificationLabels
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * M51 client-side checks: the app must render provenance and evidence without
 * inventing a confirmation. A JSON payload that omits the new fields must still
 * parse, and it must default to "no evidence".
 */
class VerificationLabelsTest {

    private val moshi = Moshi.Builder().add(KotlinJsonAdapterFactory()).build()

    @Test
    fun `real provenance is labelled real`() {
        assertEquals("Real", VerificationLabels.provenance("real"))
        assertTrue(VerificationLabels.isRealProvenance("real"))
    }

    @Test
    fun `sandbox provenance is never labelled real`() {
        val label = VerificationLabels.provenance("sandbox")
        assertFalse(VerificationLabels.isRealProvenance("sandbox"))
        assertTrue(label.contains("Simulacion"))
    }

    @Test
    fun `empty provenance falls back to desconocida, unknown passes through`() {
        assertEquals("Desconocida", VerificationLabels.provenance(""))
        // An unrecognised code is shown verbatim rather than hidden.
        assertEquals("futuro-x", VerificationLabels.provenance("futuro-x"))
    }

    @Test
    fun `only provider ack reads as provider evidence`() {
        assertEquals("Acuse del proveedor", VerificationLabels.evidence("provider_ack"))
        assertEquals("Sin evidencia", VerificationLabels.evidence("none"))
        assertEquals("Solo referencia del llamador", VerificationLabels.evidence("caller_claim"))
    }

    @Test
    fun `summary combines provenance and evidence`() {
        val s = VerificationLabels.summary("sandbox", "none")
        assertTrue(s.contains("Simulacion"))
        assertTrue(s.contains("Sin evidencia"))
    }

    @Test
    fun `response without the new fields defaults to no evidence`() {
        val json = """
            {
              "accepted": true,
              "request": {
                "id": 1,
                "uid": "100000001",
                "region": "BR",
                "status": "simulado",
                "provider": "simulated",
                "is_confirmed": false
              }
            }
        """.trimIndent()
        val dto = moshi.adapter(SubmitResponseDto::class.java).fromJson(json)!!
        assertEquals("none", dto.request.evidenceKind)
        assertEquals("", dto.provenance)
        assertFalse(dto.request.isConfirmed)
        assertNull(dto.request.reportedMatchesMeasurement)
    }

    @Test
    fun `response with evidence fields parses them`() {
        val json = """
            {
              "accepted": true,
              "provenance": "sandbox",
              "trace": [{"kind": "dispatch", "provenance": "sandbox"}],
              "request": {
                "id": 2,
                "uid": "100000001",
                "region": "BR",
                "status": "confirmado",
                "provider": "simulated",
                "is_confirmed": true,
                "evidence_kind": "provider_ack",
                "provenance": "sandbox",
                "reported_likes": 30,
                "likes_added": 30,
                "reported_matches_measurement": true
              }
            }
        """.trimIndent()
        val dto = moshi.adapter(SubmitResponseDto::class.java).fromJson(json)!!
        assertEquals("sandbox", dto.provenance)
        assertEquals(1, dto.trace.size)
        assertEquals("provider_ack", dto.request.evidenceKind)
        assertEquals(true, dto.request.reportedMatchesMeasurement)
    }

    @Test
    fun `dto defaults keep existing call sites compiling`() {
        // Constructed without the new fields, as older call sites do.
        val dto = LikeRequestDto(
            id = 1, uid = "1", region = "BR", status = "simulado", provider = "simulated",
        )
        assertEquals("none", dto.evidenceKind)
        assertEquals("", dto.provenance)
        assertEquals("", dto.providerRequestId)
    }
}
