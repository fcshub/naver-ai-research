package io.github.fcshub.naverresearch

import android.app.Application
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

class ResearchApp : Application() {
  override fun onCreate() {
    super.onCreate()
    // Start Python on the main thread before any UI exists. Starting it on a background
    // thread while Compose was laying out text crashed the app (destroyed mutex in libminikin).
    if (!Python.isStarted()) Python.start(AndroidPlatform(this))
  }
}
