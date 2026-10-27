package com.kevin999.likes.data

import android.content.Context
import android.content.SharedPreferences
import android.util.Log
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/**
 * Android implementation of [ApiKeyStore] backed by EncryptedSharedPreferences.
 *
 * * Values are encrypted with an AES-256-GCM key held in the Android Keystore
 *   (hardware-backed where the device supports it), so a filesystem dump of the
 *   app sandbox does not reveal the key.
 * * Storage is app-private; the manifest also disables backup, so the key is
 *   not copied off-device by cloud backup.
 * * If encryption is unavailable (rare, broken Keystore), we fall back to an
 *   in-memory store rather than writing the key in cleartext to disk.
 */
class EncryptedApiKeyStore(context: Context) : ApiKeyStore {

    private val prefs: SharedPreferences? = runCatching {
        val masterKey = MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        EncryptedSharedPreferences.create(
            context,
            FILE_NAME,
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }.getOrElse { error ->
        // Deliberately does not include any key material in the log line.
        Log.w(TAG, "Almacenamiento cifrado no disponible; se usa memoria volatil.")
        null
    }

    private val fallback = InMemoryApiKeyStore()

    override fun load(): String? {
        val store = prefs ?: return fallback.load()
        return runCatching { store.getString(KEY_ENTRY, null) }.getOrNull()
            ?: fallback.load()
    }

    override fun save(key: String) {
        val trimmed = key.trim()
        if (trimmed.isEmpty()) {
            clear()
            return
        }
        val store = prefs
        if (store == null) {
            fallback.save(trimmed)
            return
        }
        runCatching { store.edit().putString(KEY_ENTRY, trimmed).apply() }
            .onFailure { fallback.save(trimmed) }
    }

    override fun clear() {
        fallback.clear()
        prefs?.let { store -> runCatching { store.edit().remove(KEY_ENTRY).apply() } }
    }

    private companion object {
        const val FILE_NAME = "kevin999_secure_keys"
        const val KEY_ENTRY = "backend_api_key"
        const val TAG = "Kevin999KeyStore"
    }
}
