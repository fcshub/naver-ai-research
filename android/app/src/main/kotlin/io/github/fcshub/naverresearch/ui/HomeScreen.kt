package io.github.fcshub.naverresearch.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.fcshub.naverresearch.MainViewModel
import io.github.fcshub.naverresearch.Progress
import io.github.fcshub.naverresearch.Screen
import io.github.fcshub.naverresearch.VoiceTarget

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun HomeScreen(vm: MainViewModel) {
  val form = vm.form
  val meta = vm.meta
  val progress = vm.progress
  val running = progress != null
  val focus = LocalFocusManager.current
  var showOptions by rememberSaveable { mutableStateOf(false) }
  val start = {
    focus.clearFocus()
    vm.startResearch()
  }

  Scaffold(
    topBar = {
      TopAppBar(
        title = { Text("네이버 리서치", fontWeight = FontWeight.Bold) },
        actions = {
          IconButton(onClick = { vm.refreshHistory(); vm.navigate(Screen.History) }) {
            Icon(Icons.AutoMirrored.Filled.List, contentDescription = "조사 기록")
          }
          IconButton(onClick = { vm.navigate(Screen.Settings) }) {
            Icon(Icons.Filled.Settings, contentDescription = "설정")
          }
        },
      )
    },
  ) { padding ->
    Column(
      modifier = Modifier
        .fillMaxSize()
        .padding(padding)
        .imePadding()
        .verticalScroll(rememberScrollState())
        .padding(horizontal = 20.dp)
        .padding(bottom = 32.dp),
    ) {
      if (!vm.settings.complete) {
        Card(
          modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
        ) {
          Column(Modifier.padding(16.dp)) {
            Text("API 키가 필요합니다", style = MaterialTheme.typography.titleMedium)
            Text(
              "NAVER API HUB 키와 Gemini API 키를 한 번만 입력하면 됩니다. 키는 이 폰에만 암호화되어 저장됩니다.",
              style = MaterialTheme.typography.bodyMedium,
              modifier = Modifier.padding(top = 4.dp, bottom = 8.dp),
            )
            Button(onClick = { vm.navigate(Screen.Settings) }) { Text("키 입력하기") }
          }
        }
      }

      Text(
        "NAVER RESEARCH",
        modifier = Modifier.padding(top = 16.dp),
        style = MaterialTheme.typography.labelMedium.copy(letterSpacing = 2.sp),
        color = MaterialTheme.colorScheme.primary,
        fontWeight = FontWeight.Bold,
      )
      Text(
        "무엇이든 찾아서 근거와 함께 정리해 드려요",
        modifier = Modifier.padding(top = 6.dp),
        style = MaterialTheme.typography.headlineMedium,
      )
      Text(
        "네이버 블로그 본문과 지도 정보를 읽고, 출처를 달아 요약합니다.",
        modifier = Modifier.padding(top = 6.dp),
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
      )

      FlowRow(
        modifier = Modifier.padding(top = 20.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
      ) {
        meta?.modes?.forEach { mode ->
          FilterChip(
            selected = form.mode == mode.key,
            onClick = { vm.setMode(mode.key) },
            enabled = !running,
            label = { Text(mode.label) },
          )
        }
      }

      OutlinedTextField(
        value = form.topic,
        onValueChange = { form.topic = it },
        modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
        label = { Text("조사 주제") },
        placeholder = { Text("예: 삼척 해변 맛집") },
        trailingIcon = { VoiceButton(vm, VoiceTarget.TOPIC, enabled = !running && vm.ready) },
        supportingText = vm.voice?.let { { Text(if (it.listening) "듣고 있습니다. 다 말하면 마이크를 다시 누르세요." else "글로 옮기고 있습니다...") } },
        singleLine = true,
        enabled = !running,
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        keyboardActions = KeyboardActions(onSearch = { start() }),
      )
      OutlinedTextField(
        value = form.request,
        onValueChange = { form.request = it },
        modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
        label = { Text("추가 요청 (선택)") },
        placeholder = { Text("예: 주차 편하고 조용한 곳으로 2~3곳만") },
        minLines = 2,
        enabled = !running,
      )

      Button(
        onClick = start,
        enabled = !running && vm.ready,
        modifier = Modifier.fillMaxWidth().padding(top = 14.dp).height(54.dp),
      ) {
        Icon(Icons.Filled.Search, contentDescription = null)
        Spacer(Modifier.size(8.dp))
        Text("조사 시작", style = MaterialTheme.typography.titleMedium)
      }
      OutlinedButton(
        onClick = { showOptions = true },
        enabled = !running,
        modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
      ) {
        Icon(Icons.Filled.Build, contentDescription = null, modifier = Modifier.size(18.dp))
        Spacer(Modifier.size(8.dp))
        Text("상세 설정 · ${optionsSummary(vm)}", maxLines = 2)
      }

      vm.message?.let { NoticeCard(it, Modifier.padding(top = 12.dp)) }

      if (progress != null) ProgressCard(progress, onCancel = vm::cancel)

      vm.direct?.let { direct ->
        Card(Modifier.fillMaxWidth().padding(top = 16.dp)) {
          Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
              Text(direct.question, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
              IconButton(onClick = vm::dismissDirect) { Icon(Icons.Filled.Close, contentDescription = "닫기") }
            }
            Markdown(direct.reply)
          }
        }
      }
    }
  }

  if (showOptions && meta != null) {
    ModalBottomSheet(
      onDismissRequest = { showOptions = false },
      sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    ) {
      OptionsSheet(vm, onDone = { showOptions = false })
    }
  }
}

private fun optionsSummary(vm: MainViewModel): String {
  val meta = vm.meta ?: return ""
  val form = vm.form
  val sources = meta.sources.filter { it.key in form.sources }.joinToString(", ") { it.label }.ifEmpty { "검색할 곳 없음" }
  return listOfNotNull(sources, if (form.useBody) "본문 읽기" else null, form.recencyLabel).joinToString(" · ")
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun OptionsSheet(vm: MainViewModel, onDone: () -> Unit) {
  val form = vm.form
  val meta = vm.meta ?: return
  Column(
    Modifier
      .fillMaxWidth()
      .verticalScroll(rememberScrollState())
      .padding(horizontal = 20.dp)
      .navigationBarsPadding()
      .imePadding()
      .padding(bottom = 24.dp),
  ) {
    Text("상세 설정", style = MaterialTheme.typography.titleLarge)

    Text("검색할 곳", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 16.dp))
    FlowRow(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
      meta.sources.forEach { source ->
        FilterChip(
          selected = source.key in form.sources,
          onClick = { form.sources = if (source.key in form.sources) form.sources - source.key else form.sources + source.key },
          label = { Text(source.label) },
        )
      }
    }
    Caption("카페·지식iN·뉴스는 NAVER API HUB의 Application에서 해당 API를 켜야 결과가 나옵니다. 웹문서·카페·지식iN은 날짜가 없습니다.")

    HorizontalDivider(Modifier.padding(vertical = 12.dp))
    SwitchRow("블로그 본문까지 읽기", form.useBody, { form.useBody = it }, subtitle = "더 정확합니다. 1~2분 걸립니다.")
    SwitchRow("네이버 지도 정보 함께 보기", form.useLocal(meta), { form.useLocalOverride = it })
    SwitchRow("AI가 검색어와 확인 항목 만들기", form.useAiPlan, { form.useAiPlan = it })
    HorizontalDivider(Modifier.padding(vertical = 12.dp))

    ChoiceChips("검색어당 수집 개수", meta.displayOptions, form.display, { form.display = it })
    ChoiceChips("정렬", meta.sortOptions, form.sortLabel, { form.sortLabel = it })
    ChoiceChips(
      "분석할 글 수", meta.analyzeOptions, form.analyzeCount, { form.analyzeCount = it },
      enabled = form.useBody,
      caption = "본문 읽기를 켰을 때 시기별로 고르게(최근 3개월 40% · 1년 이내 40% · 그 이전 20%) 뽑습니다.",
    )
    ChoiceChips(
      "기간", meta.recencyOptions, form.recencyLabel, { form.recencyLabel = it },
      caption = "웹문서·카페·지식iN은 날짜가 없어 항상 포함됩니다.",
    )

    HorizontalDivider(Modifier.padding(vertical = 12.dp))
    SwitchRow("검색어를 직접 입력", form.customQueriesOn, {
      form.customQueriesOn = it
      if (it) vm.prefillCustomQueries()
    }, subtitle = if (form.useAiPlan && !form.customQueriesOn) "끄면 AI가 주제에 맞는 검색어를 만듭니다." else null)
    if (form.customQueriesOn) {
      OutlinedTextField(
        value = form.customQueries,
        onValueChange = { form.customQueries = it },
        modifier = Modifier.fillMaxWidth(),
        label = { Text("검색어 (한 줄에 하나)") },
        minLines = 3,
      )
    }
    SwitchRow("AI 분석 질문을 직접 쓰기", form.customQuestionOn, {
      form.customQuestionOn = it
      if (it) vm.prefillCustomQuestion()
    })
    if (form.customQuestionOn) {
      OutlinedTextField(
        value = form.customQuestion,
        onValueChange = { form.customQuestion = it },
        modifier = Modifier.fillMaxWidth(),
        label = { Text("AI 분석 질문") },
        minLines = 3,
      )
    }

    Caption(
      "조사 1번에 Gemini 호출 약 ${vm.estimatedCalls()}회 · 모델: " +
        (if (vm.settings.model == meta.autoModel) "자동 선택" else vm.settings.model) + " (설정에서 변경)",
      Modifier.padding(top = 12.dp),
    )
    Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.End) {
      TextButton(onClick = onDone) { Text("완료") }
    }
  }
}

@Composable
private fun ProgressCard(progress: Progress, onCancel: () -> Unit) {
  // Keep the screen on while a 1–2 minute research runs.
  val view = LocalView.current
  DisposableEffect(Unit) {
    view.keepScreenOn = true
    onDispose { view.keepScreenOn = false }
  }
  Card(Modifier.fillMaxWidth().padding(top = 16.dp)) {
    Column(Modifier.padding(16.dp)) {
      Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.5.dp)
        Text(progress.stage, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
      }
      progress.fraction?.let { fraction ->
        LinearProgressIndicator(progress = { fraction }, modifier = Modifier.fillMaxWidth().padding(top = 12.dp))
        Caption(progress.fractionText, Modifier.padding(top = 4.dp))
      }
      if (progress.notes.isNotEmpty()) {
        Column(Modifier.padding(top = 10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
          progress.notes.forEach { (icon, text) ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
              Text(noteIcon(icon), style = MaterialTheme.typography.bodySmall)
              Caption(text, Modifier.weight(1f))
            }
          }
        }
      }
      if (progress.retrying.isNotBlank()) Caption(progress.retrying, Modifier.padding(top = 8.dp))
      if (progress.answer.isNotBlank()) {
        HorizontalDivider(Modifier.padding(vertical = 12.dp))
        Markdown(progress.answer)
      }
      OutlinedButton(
        onClick = onCancel,
        enabled = !progress.stopping,
        modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
      ) { Text(if (progress.stopping) "멈추는 중..." else "멈추기") }
    }
  }
}
