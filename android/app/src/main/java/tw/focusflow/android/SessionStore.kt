package tw.focusflow.android

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import java.security.MessageDigest
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class SessionStore(context: Context) {
    private val prefs = context.getSharedPreferences("focusflow",Context.MODE_PRIVATE)
    private val alias = "focusflow_session_v1"
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias,null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").run {
            init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
            generateKey()
        }
    }
    fun endpoint() = prefs.getString("endpoint",BuildConfig.API_URL) ?: BuildConfig.API_URL
    fun saveEndpoint(endpoint: String) {
        if(endpoint()!=endpoint) clear()
        prefs.edit().putString("endpoint",endpoint).apply()
    }
    fun save(credential: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE,key())
        cipher.updateAAD(endpoint().toByteArray())
        val encrypted = cipher.iv + cipher.doFinal(credential.toByteArray())
        prefs.edit().putString("session",Base64.encodeToString(encrypted,Base64.NO_WRAP)).apply()
    }
    fun restore(): String? = runCatching {
        val data = Base64.decode(prefs.getString("session",null) ?: return null,Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,data.copyOfRange(0,12)))
        cipher.updateAAD(endpoint().toByteArray())
        cipher.doFinal(data.copyOfRange(12,data.size)).toString(Charsets.UTF_8)
    }.getOrNull()
    fun rememberIdentity(userId: Long, expiresAt: Long) {
        prefs.edit().putLong("owner",userId).putLong("expiry",expiresAt).apply()
    }
    fun offlineOwner(): Long? =
        prefs.getLong("owner",0L).takeIf { it>0 && restore()!=null &&
            prefs.getLong("expiry",0L)>System.currentTimeMillis()/1000 }

    private fun noteKey(owner:Long):String {
        val digest=MessageDigest.getInstance("SHA-256").digest("${endpoint()}:$owner".toByteArray())
        return "note_"+Base64.encodeToString(digest,Base64.NO_WRAP or Base64.URL_SAFE)
    }
    fun saveNote(owner:Long,text:String) {
        require(text.length<=20000)
        val name=noteKey(owner)
        if(text.isEmpty()) { prefs.edit().remove(name).apply();return }
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE,key())
        cipher.updateAAD(name.toByteArray())
        prefs.edit().putString(name,Base64.encodeToString(cipher.iv+cipher.doFinal(text.toByteArray()),Base64.NO_WRAP)).apply()
    }
    fun loadNote(owner:Long):String=runCatching {
        val name=noteKey(owner)
        val value=prefs.getString(name,null) ?: return ""
        val data=Base64.decode(value,Base64.NO_WRAP)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,data.copyOfRange(0,12)))
        cipher.updateAAD(name.toByteArray())
        cipher.doFinal(data.copyOfRange(12,data.size)).toString(Charsets.UTF_8)
    }.getOrDefault("")
    fun clear() { prefs.edit().remove("session").remove("owner").remove("expiry").apply() }
}
