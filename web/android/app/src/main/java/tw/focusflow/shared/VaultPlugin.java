package tw.focusflow.shared;

import android.os.SystemClock;
import android.provider.Settings;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

@CapacitorPlugin(name = "FocusFlowVault")
public class VaultPlugin extends Plugin {
    private static final String ALIAS = "focusflow_shared_vault";

    private synchronized SecretKey key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (store.containsAlias(ALIAS)) return (SecretKey) store.getKey(ALIAS, null);
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return generator.generateKey();
    }

    @PluginMethod
    public void seal(PluginCall call) {
        try {
            String purpose = call.getString("purpose"), value = call.getString("value");
            if (purpose == null || purpose.length() > 1024 || value == null || value.length() > 100000)
                throw new IllegalArgumentException();
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, key());
            cipher.updateAAD(purpose.getBytes(StandardCharsets.UTF_8));
            byte[] encrypted = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
            byte[] result = Arrays.copyOf(cipher.getIV(), 12 + encrypted.length);
            System.arraycopy(encrypted, 0, result, 12, encrypted.length);
            JSObject response = new JSObject();
            response.put("value", Base64.encodeToString(result, Base64.NO_WRAP));
            call.resolve(response);
        } catch (Exception error) { call.reject("無法加密本機資料"); }
    }

    @PluginMethod
    public void unseal(PluginCall call) {
        try {
            String purpose = call.getString("purpose"), value = call.getString("value");
            if (purpose == null || purpose.length() > 1024 || value == null || value.length() > 600000)
                throw new IllegalArgumentException();
            byte[] encrypted = Base64.decode(value, Base64.NO_WRAP);
            if (encrypted.length < 28) throw new IllegalArgumentException();
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, encrypted, 0, 12));
            cipher.updateAAD(purpose.getBytes(StandardCharsets.UTF_8));
            JSObject response = new JSObject();
            response.put("value", new String(cipher.doFinal(encrypted, 12, encrypted.length - 12), StandardCharsets.UTF_8));
            call.resolve(response);
        } catch (Exception error) { call.reject("本機資料驗證失敗"); }
    }

    @PluginMethod
    public void recognize(PluginCall call) {
        android.content.Intent intent = new android.content.Intent(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL, android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE, "zh-TW");
        intent.putExtra(android.speech.RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        try { startActivityForResult(call, intent, "recognitionResult"); }
        catch (Exception e) { call.reject("裝置沒有可用的語音辨識服務"); }
    }

    @com.getcapacitor.annotation.ActivityCallback
    private void recognitionResult(PluginCall call, androidx.activity.result.ActivityResult result) {
        if (call == null) return;
        if (result.getResultCode() != android.app.Activity.RESULT_OK || result.getData() == null) {
            call.reject("語音辨識已取消"); return;
        }
        java.util.ArrayList<String> values = result.getData().getStringArrayListExtra(android.speech.RecognizerIntent.EXTRA_RESULTS);
        if (values == null || values.isEmpty()) { call.reject("沒有辨識到語音"); return; }
        JSObject response = new JSObject();
        response.put("text", values.get(0));
        call.resolve(response);
    }

    @PluginMethod
    public void pictureInPicture(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            try {
                if (!getActivity().getPackageManager().hasSystemFeature(android.content.pm.PackageManager.FEATURE_PICTURE_IN_PICTURE))
                    throw new IllegalStateException();
                boolean entered = getActivity().enterPictureInPictureMode(new android.app.PictureInPictureParams.Builder()
                    .setAspectRatio(new android.util.Rational(16, 9)).build());
                if (!entered) throw new IllegalStateException();
                call.resolve();
            } catch (Exception e) { call.reject("此裝置無法使用子母畫面"); }
        });
    }

    @PluginMethod
    public void pipState(PluginCall call) {
        JSObject response = new JSObject();
        response.put("active", getActivity().isInPictureInPictureMode());
        call.resolve(response);
    }

    @PluginMethod
    public void clock(PluginCall call) {
        JSObject response = new JSObject();
        response.put("elapsed", SystemClock.elapsedRealtime());
        response.put("boot", Settings.Global.getInt(getContext().getContentResolver(), Settings.Global.BOOT_COUNT, -1));
        call.resolve(response);
    }
}
