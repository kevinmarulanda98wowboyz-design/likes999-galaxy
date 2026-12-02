package online.griid.storiestest;

import android.Manifest;
import android.content.ContentUris;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.Size;

import androidx.core.content.ContextCompat;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Galería real sobre MediaStore.
 *
 * - Listar nunca abre el archivo: usa columnas de metadatos y una miniatura
 *   de 256 px en data URL (se cachea mientras viva el plugin).
 * - La pieza completa se copia al almacenamiento privado de la app
 *   (`copyToCache`) y el WebView la descarga por streaming; base64 del archivo
 *   entero queda solo como respaldo de versiones viejas.
 * - Pagina por `_id < cursor`: MediaStore no garantiza offsets estables.
 */
@CapacitorPlugin(
    name = "GriidMedia",
    permissions = {
        @Permission(alias = "images", strings = { Manifest.permission.READ_MEDIA_IMAGES }),
        @Permission(alias = "videos", strings = { Manifest.permission.READ_MEDIA_VIDEO }),
        @Permission(alias = "partial", strings = { "android.permission.READ_MEDIA_VISUAL_USER_SELECTED" })
    }
)
public class GriidMediaPlugin extends Plugin {

    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Map<String, String> thumbCache = new HashMap<>();

    private Uri collection() {
        return MediaStore.Files.getContentUri("external");
    }

    private String state() {
        if (Build.VERSION.SDK_INT >= 34) {
            boolean partial = ContextCompat.checkSelfPermission(
                getContext(), "android.permission.READ_MEDIA_VISUAL_USER_SELECTED"
            ) == PackageManager.PERMISSION_GRANTED;
            boolean full = ContextCompat.checkSelfPermission(
                getContext(), Manifest.permission.READ_MEDIA_IMAGES
            ) == PackageManager.PERMISSION_GRANTED;
            if (full) return "granted";
            return partial ? "partial" : "denied";
        }
        boolean granted = ContextCompat.checkSelfPermission(
            getContext(), Manifest.permission.READ_EXTERNAL_STORAGE
        ) == PackageManager.PERMISSION_GRANTED;
        return granted ? "granted" : "denied";
    }

    @PluginMethod
    public void permission(PluginCall call) {
        call.resolve(new JSObject().put("state", state()));
    }

    @PluginMethod
    public void requestPermission(PluginCall call) {
        if ("granted".equals(state()) || "partial".equals(state())) {
            call.resolve(new JSObject().put("state", state()));
            return;
        }
        if (Build.VERSION.SDK_INT >= 34) {
            requestPermissionForAliases(new String[] { "images", "videos", "partial" }, call, "permissionsCallback");
        } else {
            requestPermissionForAliases(new String[] { "images", "videos" }, call, "permissionsCallback");
        }
    }

    @PermissionCallback
    private void permissionsCallback(PluginCall call) {
        call.resolve(new JSObject().put("state", state()));
    }

    @PluginMethod
    public void list(final PluginCall call) {
        if ("denied".equals(state())) {
            call.resolve(new JSObject().put("items", new JSArray()).put("hasMore", false));
            return;
        }
        final int limit = call.getInt("limit", 60);
        final String albumId = call.getString("albumId");
        String rawCursor = call.getString("cursor");
        final Long cursorId = rawCursor == null ? null : parseCursor(rawCursor);
        io.execute(() -> {
            try {
                StringBuilder selection = new StringBuilder("(media_type=? OR media_type=?)");
                List<String> args = new ArrayList<>();
                args.add(String.valueOf(MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE));
                args.add(String.valueOf(MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO));
                if (albumId != null && !albumId.isEmpty()) {
                    selection.append(" AND bucket_display_name=?");
                    args.add(albumId);
                }
                if (cursorId != null) {
                    selection.append(" AND _id<?");
                    args.add(String.valueOf(cursorId));
                }
                JSArray items = new JSArray();
                Long lastId = null;
                try (Cursor cursor = getContext().getContentResolver().query(
                    collection(), projection(), selection.toString(),
                    args.toArray(new String[0]), MediaStore.Files.FileColumns._ID + " DESC"
                )) {
                    if (cursor != null) {
                        while (cursor.moveToNext() && items.length() < limit) {
                            JSObject item = itemFrom(cursor);
                            if (item != null) items.put(item);
                            lastId = cursor.getLong(0);
                        }
                    }
                }
                JSObject result = new JSObject();
                result.put("items", items);
                result.put("cursor", lastId == null ? null : "id:" + (lastId - 1));
                result.put("hasMore", items.length() >= limit);
                call.resolve(result);
            } catch (Exception error) {
                call.reject("No se pudo leer la galería.", error);
            }
        });
    }

    private Long parseCursor(String raw) {
        try {
            return Long.parseLong(raw.substring(raw.lastIndexOf('/') + 1));
        } catch (Exception ignored) {
            return null;
        }
    }

    private String[] projection() {
        List<String> base = new ArrayList<>();
        base.add(MediaStore.Files.FileColumns._ID);
        base.add(MediaStore.Files.FileColumns.DISPLAY_NAME);
        base.add(MediaStore.Files.FileColumns.MIME_TYPE);
        base.add(MediaStore.Files.FileColumns.DATE_MODIFIED);
        base.add(MediaStore.Files.FileColumns.MEDIA_TYPE);
        base.add(MediaStore.Files.FileColumns.WIDTH);
        base.add(MediaStore.Files.FileColumns.HEIGHT);
        base.add(MediaStore.Files.FileColumns.BUCKET_DISPLAY_NAME);
        if (Build.VERSION.SDK_INT >= 29) base.add(MediaStore.Files.FileColumns.DURATION);
        return base.toArray(new String[0]);
    }

    private JSObject itemFrom(Cursor cursor) {
        int type = cursor.getInt(4);
        String kind = type == MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO ? "video"
            : type == MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE ? "image" : null;
        if (kind == null) return null;
        long id = cursor.getLong(0);
        long durationMs = Build.VERSION.SDK_INT >= 29 ? cursor.getLong(8) : 0L;
        Integer seconds = null;
        if ("video".equals(kind) && durationMs > 0) seconds = (int) (durationMs / 1000L);
        Uri uri = ContentUris.withAppendedId(collection(), id);
        String key = uri.toString();
        String thumb = thumbCache.get(key);
        if (thumb == null) {
            thumb = thumbnailData(uri);
            thumbCache.put(key, thumb);
        }
        return new JSObject()
            .put("id", key)
            .put("kind", kind)
            .put("uri", key)
            .put("thumbUri", thumb)
            .put("name", cursor.getString(1) == null ? "" : cursor.getString(1))
            .put("modified", cursor.getLong(3) * 1000L)
            .put("seconds", seconds)
            .put("album", cursor.getString(7) == null ? "" : cursor.getString(7))
            .put("width", cursor.getInt(5))
            .put("height", cursor.getInt(6));
    }

    private String thumbnailData(Uri uri) {
        try {
            Bitmap bitmap;
            if (Build.VERSION.SDK_INT >= 29) {
                bitmap = getContext().getContentResolver().loadThumbnail(uri, new Size(256, 256), null);
            } else {
                bitmap = MediaStore.Images.Thumbnails.getThumbnail(
                    getContext().getContentResolver(), ContentUris.parseId(uri),
                    MediaStore.Images.Thumbnails.MINI_KIND, null
                );
            }
            if (bitmap == null) return "";
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            bitmap.compress(Bitmap.CompressFormat.JPEG, 72, out);
            bitmap.recycle();
            return "data:image/jpeg;base64," + Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP);
        } catch (Exception error) {
            return "";
        }
    }

    @PluginMethod
    public void albums(final PluginCall call) {
        io.execute(() -> {
            try {
                JSArray albums = new JSArray();
                String[] projection = {
                    MediaStore.Files.FileColumns.BUCKET_DISPLAY_NAME,
                    "COUNT(*) AS total"
                };
                try (Cursor cursor = getContext().getContentResolver().query(
                    collection(), projection, "(media_type=? OR media_type=?)",
                    new String[] {
                        String.valueOf(MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE),
                        String.valueOf(MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO)
                    },
                    MediaStore.Files.FileColumns.BUCKET_DISPLAY_NAME
                )) {
                    if (cursor != null) {
                        while (cursor.moveToNext()) {
                            String name = cursor.getString(0);
                            if (name == null) continue;
                            albums.put(new JSObject().put("id", name).put("name", name).put("count", cursor.getInt(1)));
                        }
                    }
                }
                call.resolve(new JSObject().put("albums", albums));
            } catch (Exception error) {
                call.reject("No se pudieron leer los álbumes.", error);
            }
        });
    }

    /** Copia la pieza a cache privada y devuelve la ruta; nunca devuelve el archivo entero en base64. */
    @PluginMethod
    public void copyToCache(final PluginCall call) {
        final String id = call.getString("id");
        if (id == null) {
            call.reject("Falta el id.");
            return;
        }
        io.execute(() -> {
            try {
                Uri uri = Uri.parse(id);
                String mime = getContext().getContentResolver().getType(uri);
                if (mime == null) mime = "application/octet-stream";
                String extension = android.webkit.MimeTypeMap.getSingleton().getExtensionFromMimeType(mime);
                if (extension == null) extension = "bin";
                File dir = new File(getContext().getCacheDir(), "griid-media");
                if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("Sin cache.");
                File target = new File(dir, "media-" + System.currentTimeMillis() + "." + extension);
                InputStream input = getContext().getContentResolver().openInputStream(uri);
                if (input == null) throw new IllegalStateException("No se pudo abrir la pieza.");
                try (InputStream in = input; FileOutputStream out = new FileOutputStream(target)) {
                    byte[] buffer = new byte[256 * 1024];
                    int read;
                    while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
                }
                call.resolve(new JSObject()
                    .put("path", target.getAbsolutePath())
                    .put("mime", mime)
                    .put("name", target.getName())
                    .put("size", target.length()));
            } catch (Exception error) {
                call.reject("No se pudo preparar la pieza.", error);
            }
        });
    }

    /** Respaldo heredado: base64 completo. Solo se usa si `copyToCache` no existe. */
    @PluginMethod
    public void getFile(final PluginCall call) {
        final String id = call.getString("id");
        if (id == null) {
            call.reject("Falta el id.");
            return;
        }
        io.execute(() -> {
            try {
                Uri uri = Uri.parse(id);
                String mime = getContext().getContentResolver().getType(uri);
                if (mime == null) mime = "application/octet-stream";
                InputStream input = getContext().getContentResolver().openInputStream(uri);
                if (input == null) throw new IllegalStateException("No se pudo abrir la pieza.");
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                try (InputStream in = input) {
                    byte[] buffer = new byte[256 * 1024];
                    int read;
                    while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
                }
                String name = uri.getLastPathSegment();
                call.resolve(new JSObject()
                    .put("base64", Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP))
                    .put("mime", mime)
                    .put("name", name == null ? "media.bin" : name));
            } catch (Exception error) {
                call.reject("No se pudo leer la pieza.", error);
            }
        });
    }

    @PluginMethod
    public void release(PluginCall call) {
        thumbCache.clear();
        call.resolve();
    }

    @Override
    protected void handleOnDestroy() {
        thumbCache.clear();
        io.shutdown();
        super.handleOnDestroy();
    }
}
