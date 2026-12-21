package online.griid.app;

import android.content.Intent;
import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(GriidMediaPlugin.class);
        registerPlugin(GriidUpdaterPlugin.class);
        registerPlugin(GriidLinkPlugin.class);
        super.onCreate(savedInstanceState);
        GriidLinkPlugin.capture(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        GriidLinkPlugin.capture(intent);
    }
}
