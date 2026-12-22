package online.griid.app;

import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebViewClient;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(GriidMediaPlugin.class);
        registerPlugin(GriidUpdaterPlugin.class);
        registerPlugin(GriidLinkPlugin.class);
        registerPlugin(GriidPermissionsPlugin.class);
        super.onCreate(savedInstanceState);
        // Android estira/ilumina el WebView al llegar al borde (overscroll).
        // La app ya dibuja su propio pull-to-refresh, así que el efecto nativo
        // deforma la pagina y se desactiva aqui.
        getBridge().getWebView().setOverScrollMode(View.OVER_SCROLL_NEVER);
        getBridge().getWebView().setVerticalScrollBarEnabled(false);
        getBridge().getWebView().setHorizontalScrollBarEnabled(false);
        // Capacitor intercepts a remote server.url document to inject the
        // bridge, but that path adds a sandbox CSP and breaks the app. Let the
        // WebView load the document directly; the bridge still arrives through
        // the document-start script on current WebViews.
        if (getBridge().getServerUrl() != null) {
            getBridge().setWebViewClient(new BridgeWebViewClient(getBridge()) {
                @Override
                public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                    if (request.isForMainFrame()) return null;
                    return super.shouldInterceptRequest(view, request);
                }
            });
        }
        GriidLinkPlugin.capture(getIntent());
        GriidPermissionsPlugin.capture(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        GriidLinkPlugin.capture(intent);
        GriidPermissionsPlugin.capture(intent);
    }
}
