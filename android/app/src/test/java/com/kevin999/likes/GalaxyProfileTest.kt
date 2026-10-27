package com.kevin999.likes

import com.kevin999.likes.data.CacheInfoDto
import com.kevin999.likes.data.EquippedItemDto
import com.kevin999.likes.data.FieldDto
import com.kevin999.likes.data.OutfitPreview
import com.kevin999.likes.data.OutfitPreviewKind
import com.kevin999.likes.data.ProfileFullDto
import com.kevin999.likes.data.ProfileResponseDto
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Tests for the profile normalization and outfit-preview logic.
 *
 * The theme running through them: an unknown value must never be presented as
 * a real one. That is the failure mode this whole feature could most easily
 * have, so it gets the most coverage.
 */
class GalaxyProfileTest {

    private fun item(
        slot: String,
        id: String,
        name: String? = null,
        rarity: String? = null,
        imageUrl: String? = null,
        known: Boolean = imageUrl != null,
    ) = EquippedItemDto(
        slot = slot,
        itemId = id,
        name = name,
        rarity = rarity,
        imageUrl = imageUrl,
        catalogKnown = known,
    )

    // ------------------------------------------------------------------ //
    // FieldDto
    // ------------------------------------------------------------------ //

    @Test
    fun `available field reports its value as text`() {
        val field = FieldDto(value = 65.0, status = "disponible")
        assertTrue(field.isKnown)
        assertEquals("65", field.asText())
    }

    @Test
    fun `absent field is not known and renders nothing`() {
        val field = FieldDto(value = null, status = "ausente")
        assertFalse(field.isKnown)
        assertNull(field.asText())
    }

    @Test
    fun `not consulted field is not known`() {
        val field = FieldDto(value = null, status = "no_consultado")
        assertFalse(field.isKnown)
    }

    @Test
    fun `a value with a non-available status is still not known`() {
        // Defensive: a provider that sends a stale value must not have it
        // treated as current.
        val field = FieldDto(value = 10.0, status = "desactualizado")
        assertFalse(field.isKnown)
        assertNull(field.asText())
    }

    @Test
    fun `integral doubles render without a decimal point`() {
        assertEquals("318", FieldDto(value = 318.0, status = "disponible").asText())
    }

    @Test
    fun `fractional doubles keep their decimal`() {
        assertEquals("1.5", FieldDto(value = 1.5, status = "disponible").asText())
    }

    @Test
    fun `lists render comma separated`() {
        val field = FieldDto(value = listOf("a", "b"), status = "disponible")
        assertEquals("a, b", field.asText())
    }

    @Test
    fun `asInt handles double and string forms`() {
        assertEquals(65, FieldDto(value = 65.0, status = "disponible").asInt())
        assertEquals(65, FieldDto(value = "65", status = "disponible").asInt())
        assertNull(FieldDto(value = null, status = "ausente").asInt())
    }

    // ------------------------------------------------------------------ //
    // Outfit preview
    // ------------------------------------------------------------------ //

    @Test
    fun `icons compose when images are present`() {
        val preview = OutfitPreview.from(
            listOf(
                item("torso", "1", imageUrl = "https://cdn.example/1.webp"),
                item("piernas", "2", imageUrl = "https://cdn.example/2.webp"),
            )
        )
        assertEquals(OutfitPreviewKind.ICON_COMPOSITION, preview.kind)
        assertTrue(preview.hasImages)
        assertEquals(2, preview.pieces.size)
    }

    @Test
    fun `composition never claims to be an official render`() {
        val preview = OutfitPreview.from(
            listOf(item("torso", "1", imageUrl = "https://cdn.example/1.webp"))
        )
        assertTrue(preview.disclaimer.contains("NO es un render oficial"))
    }

    @Test
    fun `pieces without images are excluded from the composition`() {
        val preview = OutfitPreview.from(
            listOf(
                item("torso", "1", imageUrl = "https://cdn.example/1.webp"),
                item("piernas", "2", imageUrl = null),
            )
        )
        assertEquals(OutfitPreviewKind.ICON_COMPOSITION, preview.kind)
        assertEquals(1, preview.pieces.size)
        assertEquals("1", preview.pieces[0].itemId)
    }

    @Test
    fun `no images yields the none kind not an empty composition`() {
        val preview = OutfitPreview.from(
            listOf(item("torso", "1", imageUrl = null), item("piernas", "2", imageUrl = null))
        )
        assertEquals(OutfitPreviewKind.NONE, preview.kind)
        assertFalse(preview.hasImages)
        // The pieces are still carried so the UI can list what is equipped.
        assertEquals(2, preview.pieces.size)
    }

    @Test
    fun `empty equipment yields the none kind`() {
        assertEquals(OutfitPreviewKind.NONE, OutfitPreview.from(emptyList()).kind)
    }

    @Test
    fun `a render url produces the render kind`() {
        val preview = OutfitPreview.from(
            listOf(item("torso", "1", imageUrl = "https://cdn.example/1.webp")),
            renderUrl = "https://render.example/outfit.png",
        )
        assertEquals(OutfitPreviewKind.RENDER, preview.kind)
        assertEquals("https://render.example/outfit.png", preview.renderUrl)
        assertTrue(preview.disclaimer.contains("servicio externo"))
    }

    @Test
    fun `a blank render url is ignored`() {
        val preview = OutfitPreview.from(
            listOf(item("torso", "1", imageUrl = "https://cdn.example/1.webp")),
            renderUrl = "   ",
        )
        assertEquals(OutfitPreviewKind.ICON_COMPOSITION, preview.kind)
    }

    @Test
    fun `no preview invents a render url`() {
        // The library must never synthesise a render URL: only a verified
        // service may supply one.
        val preview = OutfitPreview.from(
            listOf(item("torso", "1", imageUrl = "https://cdn.example/1.webp"))
        )
        assertNull(preview.renderUrl)
    }

    // ------------------------------------------------------------------ //
    // Profile response
    // ------------------------------------------------------------------ //

    @Test
    fun `usable statuses are completa and parcial`() {
        assertTrue(response("completa").isUsable)
        assertTrue(response("parcial").isUsable)
        assertFalse(response("no_encontrado").isUsable)
        assertFalse(response("error").isUsable)
    }

    @Test
    fun `sample data is flagged as not real`() {
        val dto = response("completa", isRealData = false)
        assertFalse(dto.isRealData)
    }

    @Test
    fun `ambiguity is carried explicitly`() {
        val dto = response("no_consultado", ambiguous = true, candidates = listOf("BR", "SAC"))
        assertTrue(dto.regionAmbiguous)
        assertEquals(listOf("BR", "SAC"), dto.candidateRegions)
        assertNull(dto.region)
    }

    private fun response(
        status: String,
        isRealData: Boolean = true,
        ambiguous: Boolean = false,
        candidates: List<String> = emptyList(),
    ) = ProfileResponseDto(
        uid = "100000001",
        status = status,
        region = if (ambiguous) null else "BR",
        isRealData = isRealData,
        cache = CacheInfoDto(),
        regionAmbiguous = ambiguous,
        candidateRegions = candidates,
        profile = ProfileFullDto(uid = "100000001"),
    )
}
