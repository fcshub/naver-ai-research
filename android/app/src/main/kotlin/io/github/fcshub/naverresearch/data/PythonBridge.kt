package io.github.fcshub.naverresearch.data

import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

/**
 * Runs the shared Python research code (mobile_bridge.py → research.py, naver.py, gemini.py ...).
 * Every function returns a JSON string; call it off the main thread.
 */
object PythonBridge {
  @Volatile private var module: PyObject? = null

  fun start(context: Context) {
    synchronized(this) {
      if (module != null) return
      // Normally already started in ResearchApp.onCreate (main thread).
      if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
      val bridge = Python.getInstance().getModule("mobile_bridge")
      bridge.callAttr("setup", context.filesDir.absolutePath, context.cacheDir.absolutePath)
      module = bridge
    }
  }

  private val bridge: PyObject
    get() = module ?: error("Python is not started")

  fun call(name: String, vararg args: Any?): String = bridge.callAttr(name, *args)?.toString() ?: ""

  fun callInt(name: String, vararg args: Any?): Int = bridge.callAttr(name, *args)?.toInt() ?: 0
}

/** Progress events the Python Reporter sends while a research or follow-up runs. */
sealed interface ProgressEvent {
  data class Stage(val label: String) : ProgressEvent
  data class Note(val text: String, val icon: String) : ProgressEvent
  data class Progress(val fraction: Float, val text: String) : ProgressEvent
  data class Delta(val text: String) : ProgressEvent
  data class Reset(val message: String) : ProgressEvent
}

/** Passed to Python; mobile_bridge._ListenerReporter calls these methods by name. */
class ResearchListener(
  private val onEvent: (ProgressEvent) -> Unit,
  private val cancelled: () -> Boolean,
) {
  fun onStage(label: String) = onEvent(ProgressEvent.Stage(label))
  fun onNote(text: String, icon: String) = onEvent(ProgressEvent.Note(text, icon))
  fun onProgress(fraction: Double, text: String) = onEvent(ProgressEvent.Progress(fraction.toFloat(), text))
  fun onDelta(text: String) = onEvent(ProgressEvent.Delta(text))
  fun onReset(message: String) = onEvent(ProgressEvent.Reset(message))
  fun isCancelled(): Boolean = cancelled()
}
