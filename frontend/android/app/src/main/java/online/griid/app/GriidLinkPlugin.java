package online.griid.app;

import android.content.Intent;
import android.net.Uri;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * Recibe el code de Garena cuando Android abre GRIID desde gop100067://auth/.
 * Sin esto, la APK no tiene barra de direcciones de donde copiar el enlace.
 */
@CapacitorPlugin(name = "GriidLink")
public class GriidLinkPlugin extends Plugin {
    private static GriidLinkPlugin instance;
    private static String pendingUrl;

    @Override
    public void load() {
        instance = this;
    }

    @PluginMethod
    public void getPending(PluginCall call) {
        JSObject result = new JSObject();
        if (pendingUrl != null) {
            result.put("url", pendingUrl);
            String code = codeFrom(pendingUrl);
            if (code != null) result.put("code", code);
            pendingUrl = null;
        }
        call.resolve(result);
    }

    @PluginMethod
    public void clear(PluginCall call) {
        pendingUrl = null;
        call.resolve();
    }

    public static void capture(Intent intent) {
        if (intent == null || intent.getData() == null) return;
        String url = intent.getDataString();
        if (url == null) return;
        Uri uri = Uri.parse(url);
        if (!"gop100067".equalsIgnoreCase(uri.getScheme())
                || !"auth".equalsIgnoreCase(uri.getHost())) return;
        String code = codeFrom(url);
        if (code == null || code.isEmpty()) return;
        pendingUrl = url;
        if (instance != null) {
            JSObject data = new JSObject();
            data.put("url", url);
            data.put("code", code);
            instance.notifyListeners("ssoCode", data);
        }
    }

    private static String codeFrom(String url) {
        try {
            Uri uri = Uri.parse(url);
            String code = uri.getQueryParameter("code");
            if (code == null) code = uri.getQueryParameter("eat");
            return code;
        } catch (Exception ignored) {
            return null;
        }
    }

    @Override
    protected void handleOnDestroy() {
        if (instance == this) instance = null;
    }
}
