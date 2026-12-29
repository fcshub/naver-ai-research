package io.github.fcshub.naverresearch.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** API keys and model choice. Stored only on this phone. */
data class Settings(
  val naverId: String = "",
  val naverSecret: String = "",
  val geminiKey: String = "",
  val model: String = AUTO_MODEL,
  val freeModels: String = "",
) {
  val complete: Boolean
    get() = naverId.isNotBlank() && naverSecret.isNotBlank() && geminiKey.isNotBlank()

  /** The keys JSON mobile_bridge.py expects. */
  fun toKeysJson(): String =
    JSONObject()
      .put("naver_id", naverId.trim())
      .put("naver_secret", naverSecret.trim())
      .put("gemini_key", geminiKey.trim())
      .put("model", model.ifBlank { AUTO_MODEL })
      .put("free_models", freeModels.trim())
      .toString()

  companion object {
    const val AUTO_MODEL = "auto-free"

    fun fromJson(text: String): Settings {
      val o = JSONObject(text)
      return Settings(
        naverId = o.optString("naver_id"),
        naverSecret = o.optString("naver_secret"),
        geminiKey = o.optString("gemini_key"),
        model = o.optString("model", AUTO_MODEL).ifBlank { AUTO_MODEL },
        freeModels = o.optString("free_models"),
      )
    }
  }
}

/** Encrypts the settings with an AES key kept in the Android Keystore (it never leaves the phone). */
class SecureSettings(context: Context) {
  private val prefs = context.getSharedPreferences("secure_settings", Context.MODE_PRIVATE)

  fun load(): Settings {
    val stored = prefs.getString(PREF_KEY, null) ?: return Settings()
    return try {
      val bytes = Base64.decode(stored, Base64.NO_WRAP)
      val cipher = Cipher.getInstance(TRANSFORMATION)
      cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes, 0, IV_SIZE))
      Settings.fromJson(String(cipher.doFinal(bytes, IV_SIZE, bytes.size - IV_SIZE), Charsets.UTF_8))
    } catch (e: Exception) {
      Settings() // key lost (e.g. restored to a new phone): ask again
    }
  }

  fun save(settings: Settings) {
    val cipher = Cipher.getInstance(TRANSFORMATION)
    cipher.init(Cipher.ENCRYPT_MODE, key())
    val encrypted = cipher.iv + cipher.doFinal(settings.toKeysJson().toByteArray(Charsets.UTF_8))
    prefs.edit().putString(PREF_KEY, Base64.encodeToString(encrypted, Base64.NO_WRAP)).apply()
  }

  private fun key(): SecretKey {
    val store = KeyStore.getInstance(KEYSTORE).apply { load(null) }
    (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
    val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE)
    generator.init(
      KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
        .setKeySize(256)
        .build()
    )
    return generator.generateKey()
  }

  private companion object {
    const val KEYSTORE = "AndroidKeyStore"
    const val ALIAS = "naver_research_settings"
    const val TRANSFORMATION = "AES/GCM/NoPadding"
    const val IV_SIZE = 12
    const val PREF_KEY = "settings"
  }
}
