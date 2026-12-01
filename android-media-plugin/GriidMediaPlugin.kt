package online.griid.app

import android.Manifest
import android.content.ContentUris
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.util.Base64
import androidx.core.content.ContextCompat
import com.getcapacitor.JSArray
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback
import java.io.File
import java.util.concurrent.Executors

/**
 * Galería real del dispositivo sobre MediaStore.
 *
 * - Nunca abre el archivo completo para listar: usa ID, miniatura, MIME y duración.
 * - La miniatura se sirve con `loadThumbnail` (Android 10+) o `_ID`/`media/thumbnails`.
 * - Pagina por `id < cursor` — MediaStore no garantiza offsets estables cuando
 *   cambia la galería.
 * - `toFile` (getFile) solo se usa al continuar al editor.
 */
@CapacitorPlugin(
    name = "GriidMedia",
    permissions = [
        Permission(alias = "images", strings = [Manifest.permission.READ_MEDIA_IMAGES]),
        Permission(alias = "videos", strings = [Manifest.permission.READ_MEDIA_VIDEO]),
        Permission(
            alias = "partial",
            strings = ["android.permission.READ_MEDIA_VISUAL_USER_SELECTED"]
        )
    ]
)
class GriidMediaPlugin : Plugin() {

    private val io = Executors.newSingleThreadExecutor()
    private val thumbCache = mutableMapOf<String, String>()

    private val collection: Uri
        get() = MediaStore.Files.getContentUri("external")

    private fun state(): String {
        val context = context
        if (Build.VERSION.SDK_INT >= 34) {
            val partial = ContextCompat.checkSelfPermission(
                context, "android.permission.READ_MEDIA_VISUAL_USER_SELECTED"
            ) == PackageManager.PERMISSION_GRANTED
            val full = ContextCompat.checkSelfPermission(
                context, Manifest.permission.READ_MEDIA_IMAGES
            ) == PackageManager.PERMISSION_GRANTED
            return when {
                full -> "granted"
                partial -> "partial"
                else -> "denied"
            }
        }
        val granted = ContextCompat.checkSelfPermission(
            context, Manifest.permission.READ_EXTERNAL_STORAGE
        ) == PackageManager.PERMISSION_GRANTED
        return if (granted) "granted" else "denied"
    }

    @PluginMethod
    fun permission(call: PluginCall) {
        call.resolve(JSObject().put("state", state()))
    }

    @PluginMethod
    fun requestPermission(call: PluginCall) {
        if (state() == "granted" || state() == "partial") {
            call.resolve(JSObject().put("state", state()))
            return
        }
        val aliases = if (Build.VERSION.SDK_INT >= 34) arrayOf("images", "videos", "partial")
        else arrayOf("images", "videos")
        requestPermissionForAliases(aliases, call, "permissionsCallback")
    }

    @PermissionCallback
    private fun permissionsCallback(call: PluginCall) {
        call.resolve(JSObject().put("state", state()))
    }

    private fun projection(): Array<String> {
        val base = mutableListOf(
            MediaStore.Files.FileColumns._ID,
            MediaStore.Files.FileColumns.DISPLAY_NAME,
            MediaStore.Files.FileColumns.MIME_TYPE,
            MediaStore.Files.FileColumns.DATE_MODIFIED,
            MediaStore.Files.FileColumns.MEDIA_TYPE,
            MediaStore.Files.FileColumns.WIDTH,
            MediaStore.Files.FileColumns.HEIGHT,
            MediaStore.Files.FileColumns.BUCKET_DISPLAY_NAME
        )
        if (Build.VERSION.SDK_INT >= 29) base.add(MediaStore.Files.FileColumns.DURATION)
        return base.toTypedArray()
    }

    private fun itemFrom(cursor: android.database.Cursor): JSObject? {
        val id = cursor.getLong(0)
        val mime = cursor.getString(2) ?: return null
        val type = cursor.getInt(4)
        val kind = when (type) {
            MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO -> "video"
            MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE -> "image"
            else -> return null
        }
        val durationMs = if (Build.VERSION.SDK_INT >= 29) cursor.getLong(8) else 0L
        val seconds = if (kind == "video" && durationMs > 0) (durationMs / 1000L).toInt() else -1
        val uri = ContentUris.withAppendedId(collection, id)
        val thumb = thumbCache.getOrPut(uri.toString()) { "$uri?thumb=1" }
        return JSObject()
            .put("id", uri.toString())
            .put("kind", kind)
            .put("uri", uri.toString())
            .put("thumbUri", thumb)
            .put("name", cursor.getString(1) ?: "")
            .put("modified", cursor.getLong(3) * 1000L)
            .put("seconds", if (seconds >= 0) seconds else null)
            .put("album", cursor.getString(7) ?: "")
            .put("width", cursor.getInt(5))
            .put("height", cursor.getInt(6))
    }

    @PluginMethod
    fun list(call: PluginCall) {
        if (state() == "denied") {
            call.resolve(JSObject().put("items", JSArray()).put("hasMore", false))
            return
        }
        val limit = call.getInt("limit") ?: 60
        val albumId = call.getString("albumId")
        val cursorId = call.getString("cursor")?.substringAfterLast('/')?.toLongOrNull()
        io.execute {
            try {
                val selection = StringBuilder("(media_type=? OR media_type=?)")
                val args = mutableListOf(
                    MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE.toString(),
                    MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO.toString()
                )
                if (!albumId.isNullOrEmpty()) {
                    selection.append(" AND bucket_display_name=?")
                    args.add(albumId)
                }
                if (cursorId != null) {
                    selection.append(" AND _id<?")
                    args.add(cursorId.toString())
                }
                val items = JSArray()
                var lastId: Long? = null
                context.contentResolver.query(
                    collection, projection(), selection.toString(), args.toTypedArray(),
                    "${MediaStore.Files.FileColumns._ID} DESC"
                )?.use { cursor ->
                    while (cursor.moveToNext() && items.length() < limit) {
                        itemFrom(cursor)?.let { items.put(it) }
                        lastId = cursor.getLong(0)
                    }
                }
                val result = JSObject()
                    .put("items", items)
                    .put("cursor", lastId?.let { "id:${it - 1}" })
                    .put("hasMore", items.length() >= limit)
                call.resolve(result)
            } catch (error: Exception) {
                call.reject("No se pudo leer la galería.", error)
            }
        }
    }

    @PluginMethod
    fun albums(call: PluginCall) {
        io.execute {
            try {
                val albums = JSArray()
                context.contentResolver.query(
                    collection,
                    arrayOf(
                        MediaStore.Files.FileColumns.BUCKET_DISPLAY_NAME,
                        "COUNT(*) AS total"
                    ),
                    "(media_type=? OR media_type=?)",
                    arrayOf(
                        MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE.toString(),
                        MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO.toString()
                    ),
                    MediaStore.Files.FileColumns.BUCKET_DISPLAY_NAME
                )?.use { cursor ->
                    while (cursor.moveToNext()) {
                        val name = cursor.getString(0) ?: continue
                        albums.put(
                            JSObject().put("id", name).put("name", name).put("count", cursor.getInt(1))
                        )
                    }
                }
                call.resolve(JSObject().put("albums", albums))
            } catch (error: Exception) {
                call.reject("No se pudieron leer los álbumes.", error)
            }
        }
    }

    /** Solo al continuar: convierte la pieza elegida en un archivo real. */
    @PluginMethod
    fun getFile(call: PluginCall) {
        val id = call.getString("id") ?: run {
            call.reject("Falta el id.")
            return
        }
        io.execute {
            try {
                val uri = Uri.parse(id)
                val mime = context.contentResolver.getType(uri) ?: "application/octet-stream"
                val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                    ?: throw IllegalStateException("No se pudo abrir la pieza.")
                val name = uri.lastPathSegment ?: "media"
                call.resolve(
                    JSObject()
                        .put("base64", Base64.encodeToString(bytes, Base64.NO_WRAP))
                        .put("mime", mime)
                        .put("name", if (File(name).extension.isEmpty()) "$name.bin" else name)
                )
            } catch (error: Exception) {
                call.reject("No se pudo leer la pieza.", error)
            }
        }
    }

    @PluginMethod
    fun release(call: PluginCall) {
        thumbCache.clear()
        call.resolve()
    }

    override fun handleOnDestroy() {
        thumbCache.clear()
        io.shutdown()
        super.handleOnDestroy()
    }
}
