package io.github.fcshub.naverresearch.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.fcshub.naverresearch.MainViewModel
import io.github.fcshub.naverresearch.data.HistoryRecord

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HistoryScreen(vm: MainViewModel) {
  var pendingDelete by remember { mutableStateOf<HistoryRecord?>(null) }
  Scaffold(
    topBar = {
      TopAppBar(
        navigationIcon = {
          IconButton(onClick = { vm.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "뒤로") }
        },
        title = { Text("조사 기록") },
      )
    },
  ) { padding ->
    if (vm.history.isEmpty()) {
      Box(Modifier.fillMaxSize().padding(padding), contentAlignment = Alignment.Center) {
        Caption("아직 기록이 없습니다.")
      }
      return@Scaffold
    }
    LazyColumn(Modifier.fillMaxSize().padding(padding)) {
      items(vm.history, key = { it.id }) { record ->
        ListItem(
          modifier = Modifier.clickable { vm.openRun(record.id) },
          headlineContent = { Text(record.topic) },
          supportingContent = { Text("${record.created} · 자료 ${record.count}개") },
          trailingContent = {
            IconButton(onClick = { pendingDelete = record }) { Icon(Icons.Filled.Delete, contentDescription = "삭제") }
          },
        )
        HorizontalDivider(Modifier.padding(horizontal = 16.dp))
      }
    }
  }
  pendingDelete?.let { record ->
    AlertDialog(
      onDismissRequest = { pendingDelete = null },
      title = { Text("이 조사 기록을 삭제할까요?") },
      text = { Text(record.topic) },
      confirmButton = { TextButton(onClick = { pendingDelete = null; vm.deleteRun(record.id) }) { Text("삭제") } },
      dismissButton = { TextButton(onClick = { pendingDelete = null }) { Text("취소") } },
    )
  }
}
