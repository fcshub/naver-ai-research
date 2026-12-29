package io.github.fcshub.naverresearch

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.fcshub.naverresearch.ui.Caption
import io.github.fcshub.naverresearch.ui.HistoryScreen
import io.github.fcshub.naverresearch.ui.HomeScreen
import io.github.fcshub.naverresearch.ui.ResultScreen
import io.github.fcshub.naverresearch.ui.SettingsScreen
import io.github.fcshub.naverresearch.ui.theme.Theme

class MainActivity : ComponentActivity() {
  private val vm: MainViewModel by viewModels()

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge()
    setContent {
      Theme {
        Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) { App(vm) }
      }
    }
  }
}

@Composable
private fun App(vm: MainViewModel) {
  if (!vm.ready) {
    Column(
      Modifier.fillMaxSize().padding(32.dp),
      verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
      horizontalAlignment = Alignment.CenterHorizontally,
    ) {
      val error = vm.startupError
      if (error == null) {
        CircularProgressIndicator()
        Caption("준비하고 있습니다...")
      } else {
        Text("앱을 시작하지 못했습니다", style = MaterialTheme.typography.titleMedium)
        Caption(error)
      }
    }
    return
  }
  BackHandler(enabled = vm.backStack.size > 1) { vm.back() }
  when (val screen = vm.screen) {
    Screen.Home -> HomeScreen(vm)
    is Screen.Result -> ResultScreen(vm, screen.runId)
    Screen.History -> HistoryScreen(vm)
    Screen.Settings -> SettingsScreen(vm)
  }
}
