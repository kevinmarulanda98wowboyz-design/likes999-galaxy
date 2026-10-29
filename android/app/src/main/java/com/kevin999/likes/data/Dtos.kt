package com.kevin999.likes.data

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

/** Request body sent to POST /api/requests. */
@JsonClass(generateAdapter = true)
data class LikeRequestPayload(
    val uid: String,
    val region: String,
    val amount: Int,
)

/** Mirrors the backend `LikeRequestOut` schema. */
@JsonClass(generateAdapter = true)
data class LikeRequestDto(
    val id: Long,
    val uid: String,
    val region: String,
    val status: String,
    val provider: String,
    @Json(name = "provider_version") val providerVersion: String = "",
    val source: String = "",
    @Json(name = "requested_amount") val requestedAmount: Int = 0,
    @Json(name = "likes_before") val likesBefore: Int? = null,
    @Json(name = "likes_after") val likesAfter: Int? = null,
    @Json(name = "likes_added") val likesAdded: Int? = null,
    @Json(name = "provider_outcome") val providerOutcome: String = "",
    @Json(name = "verification_outcome") val verificationOutcome: String = "",
    @Json(name = "provider_request_id") val providerRequestId: String = "",
    @Json(name = "reported_likes") val reportedLikes: Int? = null,
    //: Strength of the evidence behind this result (see the backend M51
    //: contract). "provider_ack" is the only value that can confirm a
    //: delivery; "caller_claim" and "none" never do.
    @Json(name = "evidence_kind") val evidenceKind: String = "none",
    //: "sandbox" / "sample" / "cache" / "real". Rendered verbatim so a
    //: simulated run is never presented as a real one.
    val provenance: String = "",
    @Json(name = "http_status") val httpStatus: Int? = null,
    @Json(name = "latency_ms") val latencyMs: Int? = null,
    @Json(name = "error_code") val errorCode: String = "",
    @Json(name = "error_message") val errorMessage: String = "",
    @Json(name = "response_excerpt") val responseExcerpt: String = "",
    @Json(name = "is_confirmed") val isConfirmed: Boolean = false,
    @Json(name = "reported_matches_measurement") val reportedMatchesMeasurement: Boolean? = null,
    @Json(name = "created_at") val createdAt: String? = null,
    @Json(name = "updated_at") val updatedAt: String? = null,
)

/** Mirrors the backend `SubmitResponse` schema. */
@JsonClass(generateAdapter = true)
data class SubmitResponseDto(
    val accepted: Boolean,
    @Json(name = "rejection_code") val rejectionCode: String = "",
    @Json(name = "rejection_message") val rejectionMessage: String = "",
    val request: LikeRequestDto,
    //: Where the data came from: "sandbox" / "sample" / "cache" / "real".
    val provenance: String = "",
    //: Ordered, secret-free operation trace. Rendered only as counts/summary;
    //: the app never needs to display raw trace lines.
    val trace: List<Map<String, Any?>> = emptyList(),
)

/** Mirrors the backend `ProviderOut` schema. */
@JsonClass(generateAdapter = true)
data class ProviderDto(
    val key: String,
    @Json(name = "display_name") val displayName: String,
    val version: String = "",
    @Json(name = "supports_reading") val supportsReading: Boolean = false,
    @Json(name = "supports_dispatch") val supportsDispatch: Boolean = false,
    // Authorization contract (Phase 3). A provider with real side effects that
    // is not authorized can never dispatch, so the UI must say so plainly.
    @Json(name = "performs_real_side_effects") val performsRealSideEffects: Boolean = false,
    val authorized: Boolean = false,
    val regions: List<String> = emptyList(),
)

/** Mirrors the backend `HealthOut` schema. */
@JsonClass(generateAdapter = true)
data class HealthDto(
    val status: String,
    val app: String,
    val version: String,
    val provider: String,
    @Json(name = "dry_run") val dryRun: Boolean,
    val database: String,
)

/** Request body sent to POST /api/resolve. The only input is the UID. */
@JsonClass(generateAdapter = true)
data class ResolvePayload(
    val uid: String,
)

/**
 * Mirrors the backend `ProfileOut` schema.
 *
 * `region` is null whenever the backend could not pin a single code. Callers
 * must render null as "region desconocida", never substitute a default.
 */
@JsonClass(generateAdapter = true)
data class ProfileDto(
    val uid: String,
    val status: String,
    val nickname: String? = null,
    val region: String? = null,
    val likes: Int? = null,
    val source: String = "",
    @Json(name = "candidate_regions") val candidateRegions: List<String> = emptyList(),
    val detail: String = "",
    @Json(name = "likes_verified") val likesVerified: Boolean = false,
    val resolver: String = "",
)

/** Mirrors the backend `ResolveResponse` schema. */
@JsonClass(generateAdapter = true)
data class ResolveResponseDto(
    val resolved: Boolean,
    val profile: ProfileDto,
)
