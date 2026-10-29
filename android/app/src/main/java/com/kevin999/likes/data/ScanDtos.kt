package com.kevin999.likes.data

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

/**
 * Request body for `POST /api/scan` (M69). Read-only: the only input is the UID
 * and an optional region hint. No credential is ever sent.
 */
@JsonClass(generateAdapter = true)
data class ScanPayload(
    val uid: String,
    val region: String? = null,
)

/** One equipped item from a scan. `imageUrl` is null when the catalog has none. */
@JsonClass(generateAdapter = true)
data class ScanEquippedItemDto(
    val slot: String,
    @Json(name = "item_id") val itemId: String,
    val name: String? = null,
    val category: String? = null,
    val rarity: String? = null,
    @Json(name = "catalog_known") val catalogKnown: Boolean = false,
    @Json(name = "image_url") val imageUrl: String? = null,
)

/**
 * Mirrors the backend `ProfileScanOut` schema (M69).
 *
 * Honesty rules the UI must honour:
 *
 * * `region` is null when the backend could not pin one code; render it as
 *   "region desconocida", never substitute a default.
 * * `isRealData` is false for sample data; such a scan must be labelled a demo.
 * * `dataStatus` is `real_verificado` / `simulado` / `no_disponible`.
 */
@JsonClass(generateAdapter = true)
data class ProfileScanDto(
    val uid: String,
    val region: String? = null,
    @Json(name = "region_status") val regionStatus: String = "desconocida",
    @Json(name = "region_note") val regionNote: String = "",
    @Json(name = "candidate_regions") val candidateRegions: List<String> = emptyList(),
    val found: Boolean = false,
    @Json(name = "data_status") val dataStatus: String = "no_disponible",
    val nickname: String? = null,
    val level: Int? = null,
    val likes: Int? = null,
    /**
     * BR/CS rank summary from the scan (M72). A key is *absent* when the source
     * did not answer; the value `oculto` means the player hides that rank. It is
     * never `"0"`, so the UI must not print a zero as if it were a real rank.
     */
    val ranks: Map<String, String> = emptyMap(),
    val equipped: List<ScanEquippedItemDto> = emptyList(),
    val sections: Map<String, String> = emptyMap(),
    val source: String = "",
    @Json(name = "is_real_data") val isRealData: Boolean = false,
    val detail: String = "",
    @Json(name = "error_code") val errorCode: String? = null,
    val cache: Map<String, Any?> = emptyMap(),
    @Json(name = "consulted_at") val consultedAt: String? = null,
) {
    /** True only when a single region code was confirmed. */
    val hasConfirmedRegion: Boolean get() = regionStatus == "confirmada"

    /** The label the UI must show for the region, never a fabricated code. */
    fun regionLabel(): String = when {
        hasConfirmedRegion && region != null -> region
        regionStatus == "declarada" && region != null -> "$region (declarada)"
        regionStatus == "ambigua" -> "ambigua"
        else -> "desconocida"
    }

    /**
     * Human label for one rank slot, honest about the two special cases:
     * an unanswered slot is "no disponible" and a hidden rank is "oculto".
     * A real rank code is shown as-is (the code -> name map is not confirmed).
     */
    fun rankLabel(key: String): String {
        val value = ranks[key]
        return when {
            value == null || value.isBlank() -> "no disponible"
            value == "oculto" -> "oculto"
            else -> value
        }
    }
}
