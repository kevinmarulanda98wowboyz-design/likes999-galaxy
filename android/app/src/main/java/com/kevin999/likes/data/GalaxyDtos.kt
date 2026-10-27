package com.kevin999.likes.data

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

/**
 * Request for a full profile lookup.
 *
 * `region` is nullable because most documented services *require* it and
 * cannot detect it. Sending null lets the backend answer with an explicit
 * "region required" status instead of the app guessing one.
 */
@JsonClass(generateAdapter = true)
data class ProfileRequestPayload(
    val uid: String,
    val region: String? = null,
)

/**
 * One profile value plus whether it is actually known.
 *
 * `status` is one of: disponible, ausente, privado, no_consultado,
 * desactualizado. The UI must render anything that is not `disponible` as
 * unknown — never as a zero or a blank.
 */
@JsonClass(generateAdapter = true)
data class FieldDto(
    val value: Any? = null,
    val status: String = "no_consultado",
    val note: String = "",
) {
    val isKnown: Boolean get() = status == "disponible" && value != null

    /** Renders a scalar value, or null when the field is not known. */
    fun asText(): String? {
        if (!isKnown) return null
        return when (val v = value) {
            is Double -> if (v % 1.0 == 0.0) v.toLong().toString() else v.toString()
            is String -> v
            is Boolean -> v.toString()
            is List<*> -> v.joinToString(", ")
            else -> v?.toString()
        }
    }

    fun asInt(): Int? = when (val v = value) {
        is Double -> v.toInt()
        is String -> v.toIntOrNull()
        else -> null
    }
}

/** One equipped item, enriched from the backend catalog when known. */
@JsonClass(generateAdapter = true)
data class EquippedItemDto(
    val slot: String,
    @Json(name = "item_id") val itemId: String,
    val name: String? = null,
    val category: String? = null,
    val rarity: String? = null,
    val icon: String? = null,
    @Json(name = "image_status") val imageStatus: String = "desconocida",
    @Json(name = "catalog_known") val catalogKnown: Boolean = false,
    /**
     * Catalog reference image URL. Null means the client must show the
     * fallback icon; it must never invent a URL.
     */
    @Json(name = "image_url") val imageUrl: String? = null,
)

/** Normalized profile. Every section carries its own status map. */
@JsonClass(generateAdapter = true)
data class ProfileFullDto(
    val uid: String,
    val source: String = "",
    @Json(name = "fetched_at") val fetchedAt: String? = null,
    val basic: Map<String, FieldDto> = emptyMap(),
    val social: Map<String, FieldDto> = emptyMap(),
    val ranks: Map<String, FieldDto> = emptyMap(),
    val cosmetics: Map<String, FieldDto> = emptyMap(),
    val clan: Map<String, FieldDto> = emptyMap(),
    val pet: Map<String, FieldDto> = emptyMap(),
    val equipped: List<EquippedItemDto> = emptyList(),
    val sections: Map<String, String> = emptyMap(),
)

/** Result of a profile lookup. */
@JsonClass(generateAdapter = true)
data class ProfileResponseDto(
    val uid: String,
    val status: String,
    val region: String? = null,
    val detail: String = "",
    @Json(name = "http_status") val httpStatus: Int? = null,
    @Json(name = "latency_ms") val latencyMs: Int? = null,
    /**
     * False when the backend served sample data. The UI must label such a
     * profile as a demo and must not present it as a real player's data.
     */
    @Json(name = "is_real_data") val isRealData: Boolean = false,
    val source: String = "",
    val cache: CacheInfoDto = CacheInfoDto(),
    /** True when the region could not be pinned to one code. */
    @Json(name = "region_ambiguous") val regionAmbiguous: Boolean = false,
    @Json(name = "candidate_regions") val candidateRegions: List<String> = emptyList(),
    val profile: ProfileFullDto? = null,
) {
    val isUsable: Boolean get() = status == "completa" || status == "parcial"
}

/** Where the profile data came from and how old it is. */
@JsonClass(generateAdapter = true)
data class CacheInfoDto(
    val hit: Boolean = false,
    @Json(name = "age_seconds") val ageSeconds: Double = 0.0,
    @Json(name = "ttl_seconds") val ttlSeconds: Int = 0,
    @Json(name = "remaining_seconds") val remainingSeconds: Double = 0.0,
)

/** A catalog item. Fields are null when the catalog does not know the id. */
@JsonClass(generateAdapter = true)
data class CatalogItemDto(
    @Json(name = "item_id") val itemId: String,
    val name: String? = null,
    val category: String? = null,
    @Json(name = "collection_type") val collectionType: String = "",
    val rarity: String? = null,
    val slot: String = "",
    val icon: String = "",
    @Json(name = "image_url") val imageUrl: String? = null,
    @Json(name = "image_status") val imageStatus: String = "",
    @Json(name = "fallback_icon") val fallbackIcon: String = "fallback",
    val source: String = "",
    val known: Boolean = true,
)

/** A page of catalog search results plus the full match count. */
@JsonClass(generateAdapter = true)
data class CatalogSearchDto(
    val items: List<CatalogItemDto> = emptyList(),
    val total: Int = 0,
    val limit: Int = 0,
    val offset: Int = 0,
    val query: String = "",
    val available: Boolean = false,
)

/** Catalog provenance: version, counts and content hash. */
@JsonClass(generateAdapter = true)
data class CatalogStatsDto(
    val available: Boolean = false,
    val version: String = "",
    @Json(name = "item_count") val itemCount: Int = 0,
    val sources: Map<String, Int> = emptyMap(),
    val categories: Map<String, Int> = emptyMap(),
    val slots: Map<String, Int> = emptyMap(),
    @Json(name = "content_sha256") val contentSha256: String = "",
    @Json(name = "loaded_from") val loadedFrom: String = "",
    val problems: List<String> = emptyList(),
    @Json(name = "icon_cdn_template") val iconCdnTemplate: String = "",
)
