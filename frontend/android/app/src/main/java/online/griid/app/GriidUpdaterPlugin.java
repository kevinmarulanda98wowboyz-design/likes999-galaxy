package online.griid.app;

import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;

import androidx.core.content.FileProvider;
import androidx.core.content.pm.PackageInfoCompat;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.File;

/** Descarga el APK publicado y abre el instalador del sistema. */
@CapacitorPlugin(name = "GriidUpdater")
public class GriidUpdaterPlugin extends Plugin {
    private static final String MIME = "application/vnd.android.package-archive";
    private final Handler handler = new Handler(Looper.getMainLooper());
    private long downloadId = -1;
    private Runnable poller;

    @PluginMethod
    public void getInfo(PluginCall call) {
        try {
            PackageInfo packageInfo = getContext().getPackageManager()
                .getPackageInfo(getContext().getPackageName(), 0);
            JSObject info = new JSObject();
            info.put("versionCode", PackageInfoCompat.getLongVersionCode(packageInfo));
            info.put("versionName", packageInfo.versionName);
            call.resolve(info);
        } catch (Exception error) {
            call.reject("No se pudo leer la versión instalada.");
        }
    }

    @PluginMethod
    public void install(PluginCall call) {
        String url = call.getString("url");
        if (url == null || !url.startsWith("https://")) {
            call.reject("La actualización debe usar HTTPS.");
            return;
        }
        Context context = getContext();
        File directory = context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
        if (directory == null) {
            call.reject("No hay almacenamiento para la actualización.");
            return;
        }
        if (!directory.exists() && !directory.mkdirs()) {
            call.reject("No se pudo preparar la descarga.");
            return;
        }
        File target = new File(directory, "griid-update.apk");
        if (target.exists()) target.delete();

        DownloadManager manager = (DownloadManager) context.getSystemService(Context.DOWNLOAD_SERVICE);
        if (manager == null) {
            call.reject("El descargador del sistema no está disponible.");
            return;
        }
        DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
        request.setMimeType(MIME);
        request.setTitle("GRIID");
        request.setDescription("Descargando actualización");
        request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        request.setDestinationInExternalFilesDir(context, Environment.DIRECTORY_DOWNLOADS, target.getName());
        downloadId = manager.enqueue(request);
        call.resolve(new JSObject().put("started", true));
        poll(manager, target);
    }

    private void poll(DownloadManager manager, File target) {
        if (poller != null) handler.removeCallbacks(poller);
        final int[] attempts = {0};
        poller = new Runnable() {
            @Override
            public void run() {
                attempts[0]++;
                DownloadManager.Query query = new DownloadManager.Query().setFilterById(downloadId);
                try (android.database.Cursor cursor = manager.query(query)) {
                    if (cursor == null || !cursor.moveToFirst()) {
                        if (attempts[0] < 300) handler.postDelayed(this, 1000);
                        return;
                    }
                    int status = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
                    if (status == DownloadManager.STATUS_SUCCESSFUL) {
                        installDownloaded(target);
                        return;
                    }
                    if (status == DownloadManager.STATUS_FAILED || attempts[0] >= 300) {
                        notifyListeners("error", new JSObject().put("message", "download_failed"));
                        return;
                    }
                }
                handler.postDelayed(this, 1000);
            }
        };
        handler.postDelayed(poller, 1000);
    }

    private void installDownloaded(File target) {
        if (!target.exists() || target.length() == 0) {
            notifyListeners("error", new JSObject().put("message", "empty_apk"));
            return;
        }
        Context context = getContext();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !context.getPackageManager().canRequestPackageInstalls()) {
            Intent settings = new Intent(
                Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + context.getPackageName())
            );
            settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            context.startActivity(settings);
        }
        Uri uri = FileProvider.getUriForFile(
            context,
            context.getPackageName() + ".fileprovider",
            target
        );
        Intent intent = new Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, MIME)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            context.startActivity(intent);
        } catch (ActivityNotFoundException error) {
            notifyListeners("error", new JSObject().put("message", "installer_missing"));
        }
    }

    @Override
    protected void handleOnDestroy() {
        if (poller != null) handler.removeCallbacks(poller);
        super.handleOnDestroy();
    }
}
