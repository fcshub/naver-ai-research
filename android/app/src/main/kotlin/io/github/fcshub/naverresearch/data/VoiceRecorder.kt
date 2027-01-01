package io.github.fcshub.naverresearch.data

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread

/** One recording, held in memory only: 16 kHz, 16 bit, mono, which is what speech recognition needs. */
class VoiceRecorder private constructor(private val source: AudioRecord, private val onFull: () -> Unit) {
  private val sound = ByteArrayOutputStream()
  @Volatile private var running = true
  private val worker = thread(name = "voice") {
    val part = ByteArray(PART)
    try {
      while (running) {
        val size = source.read(part, 0, part.size)
        if (size < 0) break
        sound.write(part, 0, size)
        if (sound.size() >= MAX_SECONDS * BYTES_PER_SECOND) {
          if (running) onFull()
          break
        }
      }
    } finally {
      runCatching { source.stop() }
      source.release()
    }
  }

  /** Ends the recording and returns it as a WAV file. Waits a moment for the last part: call it off the main thread. */
  fun finish(): ByteArray {
    running = false
    worker.join()
    return wav(sound.toByteArray())
  }

  fun cancel() {
    running = false
  }

  companion object {
    private const val RATE = 16_000
    private const val BYTES_PER_SECOND = RATE * 2
    private const val PART = BYTES_PER_SECOND / 10
    private const val MAX_SECONDS = 120 // research.MAX_RECORDING_SECONDS

    /** Null when the microphone cannot be used now. [onFull] is called from another thread. */
    @SuppressLint("MissingPermission") // the button asks for it first
    fun start(onFull: () -> Unit): VoiceRecorder? {
      val channel = AudioFormat.CHANNEL_IN_MONO
      val encoding = AudioFormat.ENCODING_PCM_16BIT
      val buffer = maxOf(AudioRecord.getMinBufferSize(RATE, channel, encoding), PART * 4)
      val source = try {
        AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, channel, encoding, buffer)
      } catch (e: RuntimeException) {
        return null
      }
      runCatching { source.startRecording() }
      if (source.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
        source.release()
        return null
      }
      return VoiceRecorder(source, onFull)
    }

    internal fun wav(sound: ByteArray): ByteArray = ByteBuffer.allocate(44 + sound.size).order(ByteOrder.LITTLE_ENDIAN)
      .put("RIFF".toByteArray()).putInt(36 + sound.size).put("WAVE".toByteArray())
      .put("fmt ".toByteArray()).putInt(16).putShort(1).putShort(1).putInt(RATE).putInt(BYTES_PER_SECOND).putShort(2).putShort(16)
      .put("data".toByteArray()).putInt(sound.size).put(sound)
      .array()
  }
}
