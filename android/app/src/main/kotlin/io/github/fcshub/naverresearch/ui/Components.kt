package io.github.fcshub.naverresearch.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier) {
  Text(
    text,
    modifier = modifier.padding(top = 28.dp, bottom = 10.dp),
    style = MaterialTheme.typography.labelLarge.copy(letterSpacing = 1.sp),
    color = MaterialTheme.colorScheme.onSurfaceVariant,
    fontWeight = FontWeight.Bold,
  )
}

@Composable
fun Caption(text: String, modifier: Modifier = Modifier) {
  Text(text, modifier = modifier, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

/** A label (and optional explanation) on the left, a switch on the right; the text wraps instead of being cut. */
@Composable
fun SwitchRow(
  title: String,
  checked: Boolean,
  onChange: (Boolean) -> Unit,
  modifier: Modifier = Modifier,
  subtitle: String? = null,
  enabled: Boolean = true,
) {
  Row(
    modifier = modifier
      .fillMaxWidth()
      .clickable(enabled = enabled, role = Role.Switch) { onChange(!checked) }
      .padding(vertical = 10.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(16.dp),
  ) {
    Column(Modifier.weight(1f)) {
      Text(title, style = MaterialTheme.typography.bodyLarge)
      if (subtitle != null) Caption(subtitle)
    }
    Switch(checked = checked, onCheckedChange = null, enabled = enabled)
  }
}

/** Single choice among a few values, as wrapping chips (no cut-off dropdown labels). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun <T> ChoiceChips(
  title: String,
  options: List<T>,
  selected: T,
  onSelect: (T) -> Unit,
  modifier: Modifier = Modifier,
  label: (T) -> String = { it.toString() },
  enabled: Boolean = true,
  caption: String? = null,
) {
  Column(modifier.padding(vertical = 8.dp)) {
    Text(title, style = MaterialTheme.typography.titleSmall)
    if (caption != null) Caption(caption, Modifier.padding(top = 2.dp))
    FlowRow(
      modifier = Modifier.padding(top = 6.dp),
      horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      options.forEach { option ->
        val isSelected = option == selected
        FilterChip(
          selected = isSelected,
          onClick = { onSelect(option) },
          enabled = enabled,
          label = { Text(label(option)) },
          leadingIcon = if (isSelected) {
            { Icon(Icons.Filled.Check, contentDescription = null, modifier = Modifier.size(FilterChipDefaults.IconSize)) }
          } else null,
        )
      }
    }
  }
}

/** A card that opens to show more. */
@Composable
fun ExpandableCard(title: String, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
  var open by rememberSaveable(title) { mutableStateOf(false) }
  OutlinedCard(modifier = modifier.fillMaxWidth().padding(vertical = 4.dp)) {
    Row(
      modifier = Modifier
        .fillMaxWidth()
        .clickable { open = !open }
        .padding(horizontal = 16.dp, vertical = 14.dp),
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Text(title, modifier = Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
      Icon(if (open) Icons.Filled.KeyboardArrowUp else Icons.Filled.KeyboardArrowDown, contentDescription = if (open) "접기" else "펼치기")
    }
    AnimatedVisibility(open) {
      Column(Modifier.padding(start = 16.dp, end = 16.dp, bottom = 16.dp)) { content() }
    }
  }
}

@Composable
fun NoticeCard(text: String, modifier: Modifier = Modifier, warning: Boolean = true) {
  Card(
    modifier = modifier.fillMaxWidth().padding(vertical = 4.dp),
    colors = CardDefaults.cardColors(
      containerColor = if (warning) MaterialTheme.colorScheme.tertiaryContainer else MaterialTheme.colorScheme.secondaryContainer,
      contentColor = if (warning) MaterialTheme.colorScheme.onTertiaryContainer else MaterialTheme.colorScheme.onSecondaryContainer,
    ),
  ) {
    Row(Modifier.padding(14.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
      if (warning) Icon(Icons.Filled.Warning, contentDescription = null, modifier = Modifier.size(20.dp))
      Text(text, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
    }
  }
}

@Composable
fun StatChip(label: String, value: Int) {
  Surface(
    shape = RoundedCornerShape(50),
    color = MaterialTheme.colorScheme.surfaceContainerLowest,
    border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
  ) {
    Row(Modifier.padding(horizontal = 12.dp, vertical = 5.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
      Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
      Text("$value", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold)
    }
  }
}

fun noteIcon(name: String): String = when (name) {
  "search" -> "🔍"
  "warning" -> "⚠️"
  "inventory_2" -> "📦"
  "article" -> "📄"
  "hourglass_top" -> "⏳"
  else -> "•"
}
