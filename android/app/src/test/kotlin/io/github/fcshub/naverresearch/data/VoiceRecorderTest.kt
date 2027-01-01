package io.github.fcshub.naverresearch.data

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.ByteArrayInputStream
import javax.sound.sampled.AudioSystem

class VoiceRecorderTest {
  /** Read back by Java's own WAV reader. */
  @Test fun aRecordingIsAWavFile() {
    val sound = ByteArray(3200) { it.toByte() }
    val read = AudioSystem.getAudioInputStream(ByteArrayInputStream(VoiceRecorder.wav(sound)))
    assertEquals(16_000f, read.format.sampleRate)
    assertEquals(16, read.format.sampleSizeInBits)
    assertEquals(1, read.format.channels)
    assertEquals(1600L, read.frameLength)
    assertArrayEquals(sound, read.readBytes())
  }
}
