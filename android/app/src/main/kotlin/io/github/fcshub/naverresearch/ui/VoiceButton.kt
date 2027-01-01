package io.github.fcshub.naverresearch.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.size
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LifecycleStartEffect
import io.github.fcshub.naverresearch.MainViewModel
import io.github.fcshub.naverresearch.R
import io.github.fcshub.naverresearch.VoiceTarget

/** Press to speak, press again when done. Leaving the screen or the app drops the recording. */
@Composable
fun VoiceButton(vm: MainViewModel, target: VoiceTarget, enabled: Boolean) {
  val context = LocalContext.current
  val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
    if (granted) vm.startVoice(target) else vm.voiceProblem(target, "마이크 권한이 있어야 말로 입력할 수 있습니다. 폰의 앱 설정에서 허용할 수 있습니다.")
  }
  LifecycleStartEffect(target) { onStopOrDispose { vm.cancelVoice() } }
  val voice = vm.voice
  if (voice != null && !voice.listening) {
    CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp)
    return
  }
  IconButton(
    enabled = enabled,
    onClick = {
      when {
        voice != null -> vm.finishVoice()
        ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED -> vm.startVoice(target)
        else -> permission.launch(Manifest.permission.RECORD_AUDIO)
      }
    },
  ) {
    Icon(
      painterResource(R.drawable.ic_mic), if (voice != null) "말하기 끝내기" else "말로 입력",
      tint = if (voice != null) MaterialTheme.colorScheme.error else LocalContentColor.current,
    )
  }
}
