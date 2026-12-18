package io.github.fcshub.naverresearch.ui

import android.graphics.text.LineBreakConfig
import android.os.Build
import android.util.TypedValue
import android.widget.TextView
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.viewinterop.AndroidView
import io.noties.markwon.Markwon
import io.noties.markwon.ext.tables.TablePlugin
import java.util.Locale

/**
 * Renders the Markdown the Python code produces (answers with [n] source links, tables, lists).
 * Links open in the browser.
 */
@Composable
fun Markdown(text: String, modifier: Modifier = Modifier, style: TextStyle = MaterialTheme.typography.bodyLarge) {
  val context = LocalContext.current
  val markwon = remember(context) { Markwon.builder(context).usePlugin(TablePlugin.create(context)).build() }
  val color = LocalContentColor.current.toArgb()
  val linkColor = MaterialTheme.colorScheme.primary.toArgb()
  val size = style.fontSize.value
  AndroidView(
    modifier = modifier,
    factory = { ctx ->
      TextView(ctx).apply {
        textLocale = Locale.KOREA
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
          lineBreakWordStyle = LineBreakConfig.LINE_BREAK_WORD_STYLE_PHRASE // wrap between Korean words
        }
        setTextIsSelectable(false)
      }
    },
    update = { view ->
      view.setTextColor(color)
      view.setLinkTextColor(linkColor)
      view.setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
      view.setLineSpacing(0f, 1.2f) // Korean glyphs are tall; more than this looks double-spaced
      markwon.setMarkdown(view, text)
    },
  )
}
