package com.kevin999.likes.data

/**
 * The kind of outfit preview the app can honestly show.
 *
 * The ordering is deliberate: a real render is best, a composition of icons is
 * honest and useful, and when neither is possible we show nothing rather than
 * something misleading.
 */
enum class OutfitPreviewKind {
    /** A service returned a real rendered image of the equipped outfit. */
    RENDER,

    /** Individual, catalogued item icons laid out by slot. */
    ICON_COMPOSITION,

    /** No images are available for this profile's equipment. */
    NONE,
}

/**
 * How the outfit preview should be presented, plus the honesty label.
 *
 * [disclaimer] is always shown to the user. It exists so the composition case
 * can never be mistaken for an official render of the character — which is the
 * single easiest way to mislead someone with this screen.
 */
data class OutfitPreview(
    val kind: OutfitPreviewKind,
    val renderUrl: String? = null,
    val pieces: List<EquippedItemDto> = emptyList(),
    val disclaimer: String,
) {
    val hasImages: Boolean
        get() = kind == OutfitPreviewKind.RENDER || pieces.any { it.imageUrl != null }

    companion object {
        const val RENDER_DISCLAIMER =
            "Imagen renderizada por un servicio externo. No es una captura del juego."

        const val COMPOSITION_DISCLAIMER =
            "Composicion de iconos del catalogo, ordenados por ranura. " +
                "NO es un render oficial del personaje."

        const val NONE_DISCLAIMER =
            "No hay imagenes disponibles para el equipamiento de este perfil."

        /**
         * Builds a preview from a profile's equipment.
         *
         * [renderUrl] is only passed when a *verified* service returned an
         * image; this function never constructs a render URL itself.
         */
        fun from(
            equipped: List<EquippedItemDto>,
            renderUrl: String? = null,
        ): OutfitPreview {
            if (!renderUrl.isNullOrBlank()) {
                return OutfitPreview(
                    kind = OutfitPreviewKind.RENDER,
                    renderUrl = renderUrl,
                    pieces = equipped,
                    disclaimer = RENDER_DISCLAIMER,
                )
            }

            // Only pieces that actually have an image can be composed. Showing
            // a slot with no icon would just be an empty box pretending to be
            // equipment.
            val withImages = equipped.filter { !it.imageUrl.isNullOrBlank() }
            if (withImages.isEmpty()) {
                return OutfitPreview(
                    kind = OutfitPreviewKind.NONE,
                    pieces = equipped,
                    disclaimer = NONE_DISCLAIMER,
                )
            }
            return OutfitPreview(
                kind = OutfitPreviewKind.ICON_COMPOSITION,
                pieces = withImages,
                disclaimer = COMPOSITION_DISCLAIMER,
            )
        }
    }
}

/**
 * Read-only repository for the GALAXY profile and catalog features.
 *
 * Kept separate from [LikesRepository] on purpose: reading a profile and
 * requesting likes are different capabilities with different risk, and nothing
 * here can dispatch anything.
 */
class GalaxyRepository(private val api: LikesApi) {

    /** Fetches a full profile. Read-only. */
    suspend fun profile(uid: String, region: String?): Result<ProfileResponseDto> =
        runCatching { api.profile(ProfileRequestPayload(uid = uid, region = region)) }

    /**
     * Scans a UID into the flat view (M69). Read-only, no credential.
     *
     * Distinct from [profile]: this is the compact projection the premium
     * client renders, with an explicit region status and no dispatch vocabulary.
     */
    suspend fun scan(uid: String, region: String? = null): Result<ProfileScanDto> =
        runCatching { api.scan(ScanPayload(uid = uid, region = region)) }

    /** Searches the catalog. Read-only. */
    suspend fun search(
        query: String = "",
        slot: String? = null,
        rarity: String? = null,
        limit: Int = 30,
        offset: Int = 0,
    ): Result<CatalogSearchDto> =
        runCatching {
            api.catalogSearch(
                query = query,
                slot = slot,
                rarity = rarity,
                limit = limit,
                offset = offset,
            )
        }

    /** Catalog provenance. Read-only. */
    suspend fun stats(): Result<CatalogStatsDto> = runCatching { api.catalogStats() }

    /**
     * Builds the outfit preview for a profile.
     *
     * No render URL is ever synthesised here: the composition is the best we
     * can honestly do without a verified render service, and it says so.
     */
    fun outfitPreview(profile: ProfileFullDto): OutfitPreview =
        OutfitPreview.from(profile.equipped)
}
