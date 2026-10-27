package com.kevin999.likes.data

/**
 * Local storage for the backend API key.
 *
 * The key is entered by the operator at runtime and is **never** compiled into
 * the APK, never written to logs and never included in error messages. The
 * production implementation uses [EncryptedApiKeyStore]; tests use an in-memory
 * fake so the logic can be exercised without the Android Keystore.
 */
interface ApiKeyStore {
    /** Returns the stored key, or null when none is configured. */
    fun load(): String?

    /** Persists the key. Blank input clears the stored value. */
    fun save(key: String)

    /** Removes the stored key. */
    fun clear()
}

/**
 * Shape validation for LIKES 999 API keys.
 *
 * Keys are issued by the backend as `k999_<prefix>_<secret>`. We validate the
 * shape locally purely to catch typos early; the backend remains the only
 * authority on whether a key is valid, active or sufficiently privileged.
 */
object ApiKeyValidator {

    const val PREFIX = "k999"
    private const val MIN_SECRET_LENGTH = 16

    /** True when [key] looks like a well-formed key. Never throws. */
    fun isValid(key: String?): Boolean = reason(key) == null

    /**
     * Returns null when [key] is acceptable, otherwise a user-facing explanation.
     * The message never repeats the key itself.
     */
    fun reason(key: String?): String? {
        val trimmed = key?.trim().orEmpty()
        if (trimmed.isEmpty()) return "Introduce la clave de API del backend."
        val parts = trimmed.split("_")
        if (parts.size != 3 || parts[0] != PREFIX) {
            return "El formato no es valido. Debe empezar por \"k999_\"."
        }
        if (parts[1].length < 4) return "El prefijo de la clave parece incompleto."
        if (parts[2].length < MIN_SECRET_LENGTH) {
            return "La clave parece incompleta (parte secreta demasiado corta)."
        }
        return null
    }

    /**
     * Masks a key for display. Only the public prefix is shown, so a screenshot
     * or a screen share cannot leak the secret part.
     */
    fun mask(key: String?): String {
        val trimmed = key?.trim().orEmpty()
        if (trimmed.isEmpty()) return ""
        val parts = trimmed.split("_")
        if (parts.size != 3) return "****"
        return "${parts[0]}_${parts[1]}_" + "*".repeat(parts[2].length.coerceAtMost(12))
    }
}

/** In-memory store used by tests and as a safe fallback if storage fails. */
class InMemoryApiKeyStore(initial: String? = null) : ApiKeyStore {
    private var value: String? = initial?.takeIf { it.isNotBlank() }

    override fun load(): String? = value

    override fun save(key: String) {
        value = key.trim().takeIf { it.isNotEmpty() }
    }

    override fun clear() {
        value = null
    }
}
