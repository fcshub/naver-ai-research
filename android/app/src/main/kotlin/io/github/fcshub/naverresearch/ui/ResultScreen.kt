package io.github.fcshub.naverresearch.ui

import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.FileProvider
import io.github.fcshub.naverresearch.ChatProgress
import io.github.fcshub.naverresearch.MainViewModel
import io.github.fcshub.naverresearch.VoiceTarget
import io.github.fcshub.naverresearch.data.ChatMessage
import io.github.fcshub.naverresearch.data.RunView
import io.github.fcshub.naverresearch.data.SourceItem
import kotlinx.coroutines.launch
import java.io.File

private const val PAGE_SIZE = 30

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ResultScreen(vm: MainViewModel, runId: String) {
  val view = vm.view?.takeIf { it.id == runId }
  val context = LocalContext.current
  val scope = rememberCoroutineScope()
  var menuOpen by remember { mutableStateOf(false) }
  var confirmDelete by remember { mutableStateOf(false) }

  fun share(kind: String, mime: String) {
    scope.launch {
      val path = vm.export(runId, kind)
      if (path.isBlank()) Toast.makeText(context, "파일을 만들지 못했습니다.", Toast.LENGTH_SHORT).show()
      else shareFile(context, File(path), mime)
    }
  }

  Scaffold(
    topBar = {
      TopAppBar(
        navigationIcon = {
          IconButton(onClick = { vm.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "뒤로") }
        },
        title = { Text(view?.topic ?: "조사 결과", maxLines = 1, overflow = TextOverflow.Ellipsis) },
        actions = {
          if (view != null) {
            Box {
              IconButton(onClick = { menuOpen = true }) { Icon(Icons.Filled.Share, contentDescription = "내보내기") }
              DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                DropdownMenuItem(text = { Text("보고서 (.md)") }, onClick = { menuOpen = false; share("md", "text/markdown") })
                DropdownMenuItem(text = { Text("엑셀용 표 (.csv)") }, onClick = { menuOpen = false; share("csv", "text/csv") })
                DropdownMenuItem(text = { Text("원본 데이터 (.json)") }, onClick = { menuOpen = false; share("json", "application/json") })
              }
            }
            IconButton(onClick = { confirmDelete = true }) { Icon(Icons.Filled.Delete, contentDescription = "기록 삭제") }
          }
        },
      )
    },
    bottomBar = {
      if (view != null) ChatInput(vm, enabled = vm.chat == null, onSend = vm::ask, onCancel = vm::cancel, busy = vm.chat != null)
    },
  ) { padding ->
    Box(Modifier.fillMaxSize().padding(padding)) {
      when {
        view != null -> ResultContent(vm, view)
        vm.viewError != null -> NoticeCard(vm.viewError ?: "", Modifier.padding(20.dp))
        else -> CircularProgressIndicator(Modifier.align(Alignment.Center))
      }
    }
  }

  if (confirmDelete) {
    AlertDialog(
      onDismissRequest = { confirmDelete = false },
      title = { Text("이 조사 기록을 삭제할까요?") },
      text = { Text(view?.topic ?: "") },
      confirmButton = { TextButton(onClick = { confirmDelete = false; vm.deleteRun(runId) }) { Text("삭제") } },
      dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("취소") } },
    )
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ResultContent(vm: MainViewModel, view: RunView) {
  val uri = LocalUriHandler.current
  var chosenLabels by rememberSaveable(view.id) { mutableStateOf(view.sourceLabels) }
  var hideAds by rememberSaveable(view.id) { mutableStateOf(false) }
  var limit by rememberSaveable(view.id) { mutableIntStateOf(PAGE_SIZE) }
  val visible = view.sources.filter { it.label in chosenLabels && !(hideAds && it.sponsored) }
  val listState = rememberLazyListState()
  val chat = vm.chat
  // Scroll to the conversation only when a question is asked here, not when an old record opens.
  val chatSizeAtOpen = remember(view.id) { view.chat.size }
  LaunchedEffect(view.chat.size, chat?.question) {
    if (chat != null || view.chat.size > chatSizeAtOpen) {
      listState.animateScrollToItem(listState.layoutInfo.totalItemsCount.coerceAtLeast(1) - 1)
    }
  }

  LazyColumn(
    state = listState,
    modifier = Modifier.fillMaxSize(),
    contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 20.dp, vertical = 12.dp),
  ) {
    item {
      Text(
        "RESULT",
        style = MaterialTheme.typography.labelMedium.copy(letterSpacing = 2.sp),
        color = MaterialTheme.colorScheme.primary,
        fontWeight = FontWeight.Bold,
      )
      Text(view.topic, style = MaterialTheme.typography.headlineSmall, modifier = Modifier.padding(top = 4.dp))
      Caption(view.meta, Modifier.padding(top = 4.dp))
      FlowRow(
        modifier = Modifier.padding(top = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
      ) { view.chips.forEach { (label, value) -> StatChip(label, value) } }
    }

    if (view.errors.isNotEmpty()) {
      item {
        ExpandableCard("일부 검색 실패 ${view.errors.size}건 — 나머지 결과로 분석했습니다", Modifier.padding(top = 12.dp)) {
          view.errors.forEach { Caption(it, Modifier.padding(vertical = 2.dp)) }
        }
      }
    }

    item { SectionTitle("AI 분석") }
    items(view.notices) { NoticeCard(it.text, warning = it.warning) }
    item {
      Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp)) {
          Markdown(view.answerMarkdown)
          if (view.modelLabel.isNotBlank()) Caption("분석 모델 ${view.modelLabel}", Modifier.padding(top = 10.dp))
        }
      }
    }
    item {
      Column(Modifier.padding(top = 8.dp)) {
        if (view.citedCount > 0) {
          ExpandableCard("인용된 출처 ${view.citedCount}개") { Markdown(view.citedMarkdown, style = MaterialTheme.typography.bodyMedium) }
        }
        if (view.placesCount > 0) {
          ExpandableCard("지도 정보 ${view.placesCount}곳") { Markdown(view.placesMarkdown, style = MaterialTheme.typography.bodyMedium) }
        } else if (view.mapNote.isNotBlank()) {
          Caption("🗺️ ${view.mapNote}", Modifier.padding(vertical = 6.dp))
        }
        if (view.extracts.isNotEmpty()) {
          ExpandableCard("1차 추출 자료 ${view.extracts.size}묶음") {
            view.extracts.forEachIndexed { index, text ->
              Text("묶음 ${index + 1}", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 8.dp))
              Markdown(text, style = MaterialTheme.typography.bodyMedium)
            }
          }
        }
        ExpandableCard("검색 상세") { Markdown(view.detailsMarkdown, style = MaterialTheme.typography.bodyMedium) }
      }
    }

    if (view.sources.isNotEmpty()) {
      item {
        SectionTitle("수집된 자료 ${view.sources.size}개")
        Caption("'본문' 표시는 원문까지 읽은 글입니다. 나머지는 네이버 검색 API의 짧은 요약문만 사용했습니다.")
        FlowRow(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          view.sourceLabels.forEach { label ->
            FilterChip(
              selected = label in chosenLabels,
              onClick = { chosenLabels = if (label in chosenLabels) chosenLabels - label else chosenLabels + label },
              label = { Text(label) },
            )
          }
        }
        SwitchRow("광고·협찬 의심 글 숨기기", hideAds, { hideAds = it })
      }
      items(visible.take(limit), key = { it.number }) { item -> SourceCard(item) { uri.openUri(item.url) } }
      if (visible.size > limit) {
        item {
          OutlinedButton(onClick = { limit += PAGE_SIZE }, modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
            Text("더 보기 (${visible.size - limit}개 남음)")
          }
        }
      }
    }

    item {
      SectionTitle("추가 질문")
      Caption("새로 검색하지 않고, 위에서 모은 자료 안에서 답합니다. 자료에 없는 내용은 '일반 정보'로 구분해 답합니다.")
    }
    items(view.chat) { ChatBubble(it) }
    if (chat != null) item { PendingChat(chat) }
    vm.chatError?.let { item { NoticeCard(it) } }
  }
}

@Composable
private fun SourceCard(item: SourceItem, onOpen: () -> Unit) {
  Card(
    modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp).clickable(onClick = onOpen),
  ) {
    Column(Modifier.padding(14.dp)) {
      Text(
        "[${item.number}] ${item.title}",
        style = MaterialTheme.typography.titleSmall,
        color = MaterialTheme.colorScheme.primary,
      )
      Text(
        item.meta,
        style = MaterialTheme.typography.labelMedium,
        color = if (item.sponsored) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(top = 4.dp),
      )
      if (item.description.isNotBlank()) {
        Text(item.description, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp))
      }
      if (!item.analyzed) Caption("AI 분석에 쓰지 않음", Modifier.padding(top = 4.dp))
    }
  }
}

@Composable
private fun ChatBubble(message: ChatMessage) {
  Row(
    Modifier.fillMaxWidth().padding(vertical = 4.dp),
    horizontalArrangement = if (message.fromUser) Arrangement.End else Arrangement.Start,
  ) {
    Surface(
      shape = RoundedCornerShape(16.dp),
      color = if (message.fromUser) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerHigh,
      modifier = Modifier.widthIn(max = 340.dp),
    ) {
      Box(Modifier.padding(12.dp)) {
        Markdown(message.markdown, style = MaterialTheme.typography.bodyMedium)
      }
    }
  }
}

@Composable
private fun PendingChat(chat: ChatProgress) {
  ChatBubble(ChatMessage(fromUser = true, markdown = chat.question))
  Surface(
    shape = RoundedCornerShape(16.dp),
    color = MaterialTheme.colorScheme.surfaceContainerHigh,
    modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
  ) {
    Column(Modifier.padding(12.dp)) {
      if (chat.answer.isBlank()) {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
          CircularProgressIndicator(Modifier.padding(2.dp).widthIn(max = 18.dp), strokeWidth = 2.dp)
          Caption(chat.retrying.ifBlank { "답을 쓰고 있습니다..." })
        }
      } else {
        Markdown(chat.answer, style = MaterialTheme.typography.bodyMedium)
      }
    }
  }
}

@Composable
private fun ChatInput(vm: MainViewModel, enabled: Boolean, busy: Boolean, onSend: (String) -> Unit, onCancel: () -> Unit) {
  var text by rememberSaveable { mutableStateOf("") }
  val focus = LocalFocusManager.current
  val send = {
    if (text.isNotBlank()) {
      onSend(text)
      text = ""
      focus.clearFocus()
    }
  }
  Surface(tonalElevation = 3.dp) {
    Column(Modifier.navigationBarsPadding().imePadding()) {
      HorizontalDivider()
      Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface).padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
      ) {
        OutlinedTextField(
          value = text,
          onValueChange = { text = it },
          modifier = Modifier.weight(1f),
          placeholder = {
            Text(
              vm.voice.let { if (it == null) "예: 주차 편한 곳만 골라줘" else if (it.listening) "듣고 있습니다. 다시 누르면 질문합니다" else "글로 옮기고 있습니다..." },
              maxLines = 1, overflow = TextOverflow.Ellipsis,
            )
          },
          trailingIcon = { if (!busy) VoiceButton(vm, VoiceTarget.QUESTION, enabled) },
          maxLines = 4,
          enabled = enabled,
          keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
          keyboardActions = KeyboardActions(onSend = { send() }),
        )
        if (busy) {
          TextButton(onClick = onCancel) { Text("멈추기") }
        } else {
          IconButton(onClick = send, enabled = enabled && text.isNotBlank()) {
            Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "질문 보내기")
          }
        }
      }
    }
  }
}

private fun shareFile(context: Context, file: File, mime: String) {
  val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", file)
  val intent = Intent(Intent.ACTION_SEND)
    .setType(mime)
    .putExtra(Intent.EXTRA_STREAM, uri)
    .putExtra(Intent.EXTRA_SUBJECT, file.nameWithoutExtension)
    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
  context.startActivity(Intent.createChooser(intent, "내보내기"))
}
