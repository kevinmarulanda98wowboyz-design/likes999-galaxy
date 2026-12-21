package online.griid.app;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(GriidMediaPlugin.class);
        registerPlugin(GriidUpdaterPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
