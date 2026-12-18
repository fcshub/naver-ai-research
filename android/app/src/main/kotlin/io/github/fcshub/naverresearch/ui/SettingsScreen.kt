package io.github.fcshub.naverresearch.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import io.github.fcshub.naverresearch.MainViewModel
import io.github.fcshub.naverresearch.data.Settings

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(vm: MainViewModel) {
  val saved = vm.settings
  var naverId by rememberSaveable { mutableStateOf(saved.naverId) }
  var naverSecret by rememberSaveable { mutableStateOf(saved.naverSecret) }
  var geminiKey by rememberSaveable { mutableStateOf(saved.geminiKey) }
  var model by rememberSaveable { mutableStateOf(saved.model) }
  var freeModels by rememberSaveable { mutableStateOf(saved.freeModels) }
  var showKeys by rememberSaveable { mutableStateOf(false) }
  val uriHandler = LocalUriHandler.current
  val edited = Settings(naverId.trim(), naverSecret.trim(), geminiKey.trim(), model, freeModels.trim())
  val save: () -> Unit = {
    vm.saveSettings(edited)
    vm.back()
  }

  Scaffold(
    topBar = {
      TopAppBar(
        navigationIcon = {
          IconButton(onClick = { vm.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "뒤로") }
        },
        title = { Text("설정") },
        actions = { TextButton(onClick = save, enabled = edited != saved) { Text("저장") } },
      )
    },
  ) { padding ->
    Column(
      Modifier
        .fillMaxSize()
        .padding(padding)
        .imePadding()
        .verticalScroll(rememberScrollState())
        .padding(horizontal = 20.dp)
        .padding(bottom = 32.dp),
    ) {
      Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(top = 4.dp)) {
        Icon(Icons.Filled.Lock, contentDescription = null, modifier = Modifier.size(20.dp), tint = MaterialTheme.colorScheme.primary)
        Text(
          "키는 이 폰 안에만 암호화되어 저장됩니다. 검색과 AI 사용량은 지금처럼 본인 키의 한도에서 빠집니다.",
          style = MaterialTheme.typography.bodyMedium,
          modifier = Modifier.weight(1f),
        )
      }

      SectionTitle("NAVER API HUB")
      KeyField("Client ID", naverId, { naverId = it }, secret = false, show = true)
      KeyField("Client Secret", naverSecret, { naverSecret = it }, secret = true, show = showKeys)
      Caption("NCP 콘솔 > AI·NAVER API > Application의 인증 정보입니다. 예전 이름 NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 값과 같습니다.")

      SectionTitle("Google Gemini")
      KeyField("Gemini API Key", geminiKey, { geminiKey = it }, secret = true, show = showKeys)
      Caption("Google AI Studio(aistudio.google.com)에서 발급한 키입니다.")
      TextButton(onClick = { showKeys = !showKeys }) { Text(if (showKeys) "키 숨기기" else "키 보기") }

      SectionTitle("AI 모델")
      ModelRow("자동 선택 · 무료 등급 우선 (권장)", model == Settings.AUTO_MODEL) { model = Settings.AUTO_MODEL }
      vm.models.forEach { choice ->
        ModelRow("${choice.displayName} · ${choice.id}", model == choice.id) { model = choice.id }
      }
      if (model != Settings.AUTO_MODEL && vm.models.none { it.id == model }) {
        ModelRow(model, true) {}
      }
      OutlinedButton(
        onClick = { vm.loadModels(geminiKey.trim()) },
        enabled = !vm.modelsLoading,
        modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
      ) {
        if (vm.modelsLoading) {
          CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
          Spacer(Modifier.size(8.dp))
        }
        Text("이 키로 쓸 수 있는 모델 불러오기")
      }
      vm.modelsMessage?.let { Caption(it, Modifier.padding(top = 6.dp)) }
      if (model != Settings.AUTO_MODEL) {
        Caption("직접 고른 모델은 무료 한도가 작거나 유료일 수 있습니다. Google AI Studio의 Rate limits를 확인하세요.", Modifier.padding(top = 6.dp))
      }
      OutlinedTextField(
        value = freeModels,
        onValueChange = { freeModels = it },
        modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
        label = { Text("자동 선택 순서 (선택)") },
        placeholder = { Text("비우면 기본 순서") },
        supportingText = { Text("쉼표로 구분한 모델 ID. 웹 앱의 GEMINI_FREE_MODELS와 같습니다.") },
      )

      val usageLinks = vm.meta?.usageLinks.orEmpty()
      if (usageLinks.isNotEmpty()) {
        SectionTitle("API 사용량 확인")
        Caption("한도는 키 기준으로 Google·네이버가 셉니다. 웹과 폰 앱에서 쓴 양이 함께 보입니다.")
        usageLinks.forEach { link ->
          OutlinedButton(
            onClick = { runCatching { uriHandler.openUri(link.url) } },
            modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
          ) { Text(link.label) }
          Caption(link.hint, Modifier.padding(top = 4.dp))
        }
      }

      Spacer(Modifier.height(16.dp))
      Button(onClick = save, enabled = edited != saved, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text("저장") }
    }
  }
}

@Composable
private fun KeyField(label: String, value: String, onChange: (String) -> Unit, secret: Boolean, show: Boolean) {
  OutlinedTextField(
    value = value,
    onValueChange = onChange,
    modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
    label = { Text(label) },
    singleLine = true,
    visualTransformation = if (secret && !show) PasswordVisualTransformation() else VisualTransformation.None,
    keyboardOptions = KeyboardOptions(keyboardType = if (secret) KeyboardType.Password else KeyboardType.Ascii, autoCorrectEnabled = false),
  )
}

@Composable
private fun ModelRow(label: String, selected: Boolean, onSelect: () -> Unit) {
  Row(
    Modifier.fillMaxWidth().clickable(role = Role.RadioButton, onClick = onSelect).padding(vertical = 6.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    RadioButton(selected = selected, onClick = null)
    Text(label, modifier = Modifier.padding(start = 12.dp).weight(1f), style = MaterialTheme.typography.bodyMedium)
  }
}
