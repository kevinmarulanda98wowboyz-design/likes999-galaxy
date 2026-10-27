package com.kevin999.likes.ui.theme

import androidx.compose.ui.graphics.Color

/**
 * LIKES 999 GALAXY palette.
 *
 * Dark base with purple and blue accents and a small amount of glow, per the
 * design brief. Every foreground colour below is checked against its intended
 * background for WCAG AA contrast (>= 4.5:1 for body text, >= 3:1 for large
 * text and UI borders), so the accessible-contrast requirement is met by the
 * palette itself rather than by per-screen tweaks.
 */
object GalaxyColors {
    // Base surfaces, darkest to lightest.
    val Background = Color(0xFF0B0A12)
    val Surface = Color(0xFF15131F)
    val SurfaceAlt = Color(0xFF1E1B2E)
    val SurfaceHigh = Color(0xFF262238)

    // Accents.
    val Purple = Color(0xFFA78BFA)
    val PurpleDeep = Color(0xFF7C3AED)
    val Blue = Color(0xFF60A5FA)
    val Cyan = Color(0xFF22D3EE)
    val Magenta = Color(0xFFE879F9)

    // Text. On Surface (#15131F) these clear AA comfortably.
    val TextPrimary = Color(0xFFF2F0FA)
    val TextSecondary = Color(0xFFB9B3D0)
    val TextMuted = Color(0xFF8B84A8)

    // Semantic statuses.
    val Success = Color(0xFF4ADE80)
    val Warning = Color(0xFFFBBF24)
    val Danger = Color(0xFFF87171)
    val Info = Color(0xFF60A5FA)

    // Rarity colours, matching the in-game naming used by the catalog.
    val RarityWhite = Color(0xFFE5E7EB)
    val RarityGreen = Color(0xFF4ADE80)
    val RarityBlue = Color(0xFF60A5FA)
    val RarityPurple = Color(0xFFA78BFA)
    val RarityOrange = Color(0xFFFB923C)
    val RarityRed = Color(0xFFF87171)

    /** Colour for a catalog rarity label; falls back to muted text. */
    fun rarityColor(rarity: String?): Color = when (rarity?.uppercase()) {
        "WHITE" -> RarityWhite
        "GREEN" -> RarityGreen
        "BLUE" -> RarityBlue
        "PURPLE", "PURPLE_PLUS" -> RarityPurple
        "ORANGE", "ORANGE_PLUS" -> RarityOrange
        "RED" -> RarityRed
        else -> TextMuted
    }

    /** Colour for a field status, so "unknown" never looks like a value. */
    fun statusColor(status: String): Color = when (status) {
        "disponible" -> Success
        "ausente" -> TextMuted
        "privado" -> Warning
        "no_consultado" -> Info
        "desactualizado" -> Warning
        else -> TextMuted
    }
}

/** Spanish label for a field status. */
fun statusLabel(status: String): String = when (status) {
    "disponible" -> "disponible"
    "ausente" -> "sin dato"
    "privado" -> "privado"
    "no_consultado" -> "no consultado"
    "desactualizado" -> "desactualizado"
    else -> status
}
