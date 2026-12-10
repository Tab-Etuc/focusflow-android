package tw.focusflow.shared;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(android.os.Bundle state) {
        registerPlugin(VaultPlugin.class);
        super.onCreate(state);
    }
}
