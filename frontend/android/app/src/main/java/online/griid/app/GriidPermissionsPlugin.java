package online.griid.app;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.media.AudioAttributes;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.ContextCompat;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.util.ArrayList;
import java.util.List;

/**
 * Permisos y avisos del sistema sin depender de plugins que inicializan Firebase
 * o canales con sonidos inexistentes. El WebView solo pide lo que la app usa.
 */
@CapacitorPlugin(
    name = "GriidPermissions",
    permissions = {
        @Permission(alias = "notifications", strings = { Manifest.permission.POST_NOTIFICATIONS }),
        @Permission(alias = "media", strings = {
            Manifest.permission.READ_MEDIA_IMAGES,
            Manifest.permission.READ_MEDIA_VIDEO
        }),
        @Permission(alias = "mediaPartial", strings = { Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED }),
        @Permission(alias = "mediaLegacy", strings = { Manifest.permission.READ_EXTERNAL_STORAGE }),
        @Permission(alias = "microphone", strings = { Manifest.permission.RECORD_AUDIO })
    }
)
public class GriidPermissionsPlugin extends Plugin {
    private static final String CHANNEL_SOUND = "griid_activity_v2";
    private static final String CHANNEL_CHAT = "griid_chat_v2";
    private static final String CHANNEL_SILENT = "griid_activity_silent";
    private static final String EXTRA_LINK = "griid_link";

    private static GriidPermissionsPlugin instance;
    private static String pendingLink;

    @Override
    public void load() {
        super.load();
        instance = this;
        ensureChannels();
        if (pendingLink != null) {
            JSObject data = new JSObject().put("link", pendingLink);
            pendingLink = null;
            notifyListeners("notificationAction", data, true);
        }
    }

    @PluginMethod
    public void status(PluginCall call) {
        call.resolve(statusObject());
    }

    @PluginMethod
    public void request(PluginCall call) {
        List<String> aliases = new ArrayList<>();
        JSArray requested = call.getArray("permissions");
        List<String> only = new ArrayList<>();
        if (requested != null) {
            try {
                for (Object value : requested.toList()) only.add(String.valueOf(value));
            } catch (Exception ignored) {
                // Si el WebView manda una lista inválida, se piden todos.
            }
        }
        boolean all = only.isEmpty();
        if ((all || only.contains("notifications")) && !notificationsGranted()) aliases.add("notifications");
        if (all || only.contains("media")) {
            if (!mediaGranted()) {
                if (Build.VERSION.SDK_INT >= 34) {
                    aliases.add("media");
                    aliases.add("mediaPartial");
                } else if (Build.VERSION.SDK_INT >= 33) {
                    aliases.add("media");
                } else {
                    aliases.add("mediaLegacy");
                }
            }
        }
        if ((all || only.contains("microphone")) && !microphoneGranted()) aliases.add("microphone");
        if (aliases.isEmpty()) {
            call.resolve(statusObject());
            return;
        }
        requestPermissionForAliases(aliases.toArray(new String[0]), call, "permissionsCallback");
    }

    @PermissionCallback
    private void permissionsCallback(PluginCall call) {
        call.resolve(statusObject());
    }

    @PluginMethod
    public void openSettings(PluginCall call) {
        Intent intent = new Intent(
            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.parse("package:" + getContext().getPackageName())
        );
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        getContext().startActivity(intent);
        call.resolve();
    }

    @PluginMethod
    public void notify(PluginCall call) {
        if (!notificationsGranted()) {
            call.reject("notifications_denied");
            return;
        }
        int id = call.getInt("id", (int) (System.currentTimeMillis() & 0x7fffffff));
        String title = call.getString("title", "GRIID");
        String body = call.getString("body", "");
        String link = call.getString("link", "");
        String kind = call.getString("kind", "");
        boolean sound = call.getBoolean("sound", true);
        try {
            ensureChannels();
            Context context = getContext();
            Intent open = new Intent(context, MainActivity.class);
            open.setAction("online.griid.app.OPEN_NOTIFICATION");
            open.putExtra(EXTRA_LINK, link);
            open.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            PendingIntent pending = PendingIntent.getActivity(
                context,
                id,
                open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
            );
            boolean chat = "mensaje".equals(kind);
            NotificationCompat.Builder builder = new NotificationCompat.Builder(
                context,
                sound ? (chat ? CHANNEL_CHAT : CHANNEL_SOUND) : CHANNEL_SILENT
            )
                .setSmallIcon(R.drawable.ic_stat_griid)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new NotificationCompat.BigTextStyle().bigText(body))
                .setAutoCancel(true)
                .setContentIntent(pending)
                .setOnlyAlertOnce(true)
                .setCategory(chat ? NotificationCompat.CATEGORY_MESSAGE : NotificationCompat.CATEGORY_STATUS)
                .setColor(0xFFF59E0B);
            if (!sound) builder.setSilent(true);
            NotificationManagerCompat.from(context).notify(id, builder.build());
            call.resolve(new JSObject().put("ok", true).put("id", id));
        } catch (Exception error) {
            call.reject("notification_failed");
        }
    }

    @PluginMethod
    public void getPending(PluginCall call) {
        JSObject result = new JSObject();
        if (pendingLink != null) {
            result.put("link", pendingLink);
            pendingLink = null;
        }
        call.resolve(result);
    }

    @PluginMethod
    public void fcmReady(PluginCall call) {
        boolean ready = false;
        try {
            int id = getContext()
                .getResources()
                .getIdentifier("google_app_id", "string", getContext().getPackageName());
            ready = id != 0;
        } catch (Exception ignored) {
            // Sin google-services.json la APK no puede registrar el token FCM.
        }
        call.resolve(new JSObject().put("ready", ready));
    }

    public static void capture(Intent intent) {
        if (intent == null) return;
        String link = intent.getStringExtra(EXTRA_LINK);
        if (link == null || link.isEmpty()) return;
        intent.removeExtra(EXTRA_LINK);
        if (instance != null) {
            JSObject data = new JSObject().put("link", link);
            instance.notifyListeners("notificationAction", data, true);
        } else {
            pendingLink = link;
        }
    }

    private void ensureChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager manager = getContext().getSystemService(NotificationManager.class);
        if (manager == null) return;
        AudioAttributes audio = new AudioAttributes.Builder()
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .setUsage(AudioAttributes.USAGE_NOTIFICATION)
            .build();
        NotificationChannel sound = new NotificationChannel(
            CHANNEL_SOUND,
            "Actividad de GRIID",
            NotificationManager.IMPORTANCE_HIGH
        );
        sound.setDescription("Seguidores, comentarios, reacciones, torneos y avisos");
        sound.enableVibration(true);
        sound.setSound(Settings.System.DEFAULT_NOTIFICATION_URI, audio);
        manager.createNotificationChannel(sound);

        NotificationChannel chat = new NotificationChannel(
            CHANNEL_CHAT,
            "Mensajes del chat",
            NotificationManager.IMPORTANCE_HIGH
        );
        chat.setDescription("Mensajes privados y de grupos, con un tono propio");
        chat.enableVibration(true);
        chat.setVibrationPattern(new long[] { 0, 70, 55, 120 });
        chat.setSound(
            Uri.parse("android.resource://" + getContext().getPackageName() + "/" + R.raw.griid_chat),
            audio
        );
        manager.createNotificationChannel(chat);

        NotificationChannel silent = new NotificationChannel(
            CHANNEL_SILENT,
            "Actividad de GRIID (sin sonido)",
            NotificationManager.IMPORTANCE_LOW
        );
        silent.setDescription("Avisos de GRIID sin sonido");
        silent.setSound(null, null);
        silent.enableVibration(false);
        manager.createNotificationChannel(silent);
    }

    private JSObject statusObject() {
        JSObject out = new JSObject();
        out.put("notifications", notificationsGranted() ? "granted" : permissionState(Manifest.permission.POST_NOTIFICATIONS));
        String media = mediaState();
        out.put("media", media);
        out.put("microphone", microphoneGranted() ? "granted" : permissionState(Manifest.permission.RECORD_AUDIO));
        JSArray missing = new JSArray();
        if (!notificationsGranted()) missing.put("notifications");
        if (!"granted".equals(media) && !"partial".equals(media)) missing.put("media");
        if (!microphoneGranted()) missing.put("microphone");
        out.put("missing", missing);
        out.put("sdk", Build.VERSION.SDK_INT);
        return out;
    }

    private String permissionState(String permission) {
        if (Build.VERSION.SDK_INT < 23) return "granted";
        if (granted(permission)) return "granted";
        try {
            if (getActivity().shouldShowRequestPermissionRationale(permission)) return "prompt";
        } catch (Exception ignored) {
            // Sin actividad se trata como solicitable.
        }
        return "prompt";
    }

    private boolean notificationsGranted() {
        return Build.VERSION.SDK_INT < 33 || granted(Manifest.permission.POST_NOTIFICATIONS);
    }

    private boolean microphoneGranted() {
        return Build.VERSION.SDK_INT < 23 || granted(Manifest.permission.RECORD_AUDIO);
    }

    private String mediaState() {
        if (Build.VERSION.SDK_INT >= 34) {
            if (granted(Manifest.permission.READ_MEDIA_IMAGES) || granted(Manifest.permission.READ_MEDIA_VIDEO)) return "granted";
            if (granted(Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED)) return "partial";
            return "prompt";
        }
        if (Build.VERSION.SDK_INT >= 33) {
            return granted(Manifest.permission.READ_MEDIA_IMAGES) || granted(Manifest.permission.READ_MEDIA_VIDEO)
                ? "granted"
                : "prompt";
        }
        if (Build.VERSION.SDK_INT >= 23) {
            return granted(Manifest.permission.READ_EXTERNAL_STORAGE) ? "granted" : "prompt";
        }
        return "granted";
    }

    private boolean mediaGranted() {
        String state = mediaState();
        return "granted".equals(state) || "partial".equals(state);
    }

    private boolean granted(String permission) {
        return ContextCompat.checkSelfPermission(getContext(), permission) == PackageManager.PERMISSION_GRANTED;
    }

    @Override
    protected void handleOnDestroy() {
        if (instance == this) instance = null;
    }
}
