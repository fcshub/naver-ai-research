package io.github.fcshub.naverresearch.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.intl.LocaleList
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.unit.sp

// Same green as the web app (.streamlit/config.toml).
private val Light = lightColorScheme(
  primary = Color(0xFF1F6F5C),
  onPrimary = Color.White,
  primaryContainer = Color(0xFFD3EBE2),
  onPrimaryContainer = Color(0xFF0A372C),
  secondary = Color(0xFF4D625A),
  onSecondary = Color.White,
  secondaryContainer = Color(0xFFDDE8E2),
  onSecondaryContainer = Color(0xFF1C2B26),
  tertiary = Color(0xFF8A5A00),
  tertiaryContainer = Color(0xFFFFE6C2),
  onTertiaryContainer = Color(0xFF3D2700),
  background = Color(0xFFFAFAF8),
  onBackground = Color(0xFF1D2321),
  surface = Color(0xFFFAFAF8),
  onSurface = Color(0xFF1D2321),
  surfaceVariant = Color(0xFFE7EAE5),
  onSurfaceVariant = Color(0xFF59615D),
  surfaceContainerLowest = Color.White,
  surfaceContainerLow = Color(0xFFF4F5F1),
  surfaceContainer = Color(0xFFEFF1EC),
  surfaceContainerHigh = Color(0xFFE9EBE6),
  surfaceContainerHighest = Color(0xFFE3E5DF),
  outline = Color(0xFF7A827E),
  outlineVariant = Color(0xFFDDE0DA),
)

private val Dark = darkColorScheme(
  primary = Color(0xFF8AD3BC),
  onPrimary = Color(0xFF00382D),
  primaryContainer = Color(0xFF125142),
  onPrimaryContainer = Color(0xFFA7F0D8),
  secondary = Color(0xFFB3CCC2),
  secondaryContainer = Color(0xFF354A42),
  onSecondaryContainer = Color(0xFFCFE8DE),
  tertiary = Color(0xFFFFBA4A),
  tertiaryContainer = Color(0xFF5C3C00),
  onTertiaryContainer = Color(0xFFFFDDB0),
  background = Color(0xFF111413),
  onBackground = Color(0xFFE1E3E0),
  surface = Color(0xFF111413),
  onSurface = Color(0xFFE1E3E0),
  surfaceVariant = Color(0xFF3F4945),
  onSurfaceVariant = Color(0xFFBFC9C3),
  surfaceContainerLowest = Color(0xFF0C0F0E),
  surfaceContainerLow = Color(0xFF191C1B),
  surfaceContainer = Color(0xFF1D201F),
  surfaceContainerHigh = Color(0xFF272B29),
  surfaceContainerHighest = Color(0xFF323634),
  outline = Color(0xFF89938E),
  outlineVariant = Color(0xFF3F4945),
)

/** Korean: wrap between words (phrase style, Android 13+), never inside one. */
private val KoreanLineBreak = LineBreak(
  strategy = LineBreak.Strategy.HighQuality,
  strictness = LineBreak.Strictness.Strict,
  wordBreak = LineBreak.WordBreak.Phrase,
)

private fun TextStyle.korean(): TextStyle = copy(lineBreak = KoreanLineBreak, localeList = LocaleList("ko-KR"))

private val Base = Typography()
private val AppTypography = Typography(
  displayLarge = Base.displayLarge.korean(),
  displayMedium = Base.displayMedium.korean(),
  displaySmall = Base.displaySmall.korean(),
  headlineLarge = Base.headlineLarge.korean(),
  headlineMedium = Base.headlineMedium.korean().copy(fontWeight = FontWeight.Bold, lineHeight = 36.sp),
  headlineSmall = Base.headlineSmall.korean().copy(fontWeight = FontWeight.Bold),
  titleLarge = Base.titleLarge.korean().copy(fontWeight = FontWeight.Bold),
  titleMedium = Base.titleMedium.korean().copy(fontWeight = FontWeight.SemiBold),
  titleSmall = Base.titleSmall.korean().copy(fontWeight = FontWeight.SemiBold),
  bodyLarge = Base.bodyLarge.korean().copy(lineHeight = 26.sp),
  bodyMedium = Base.bodyMedium.korean().copy(lineHeight = 22.sp),
  bodySmall = Base.bodySmall.korean().copy(lineHeight = 18.sp),
  labelLarge = Base.labelLarge.korean(),
  labelMedium = Base.labelMedium.korean(),
  labelSmall = Base.labelSmall.korean(),
)

@Composable
fun Theme(content: @Composable () -> Unit) {
  MaterialTheme(
    colorScheme = if (isSystemInDarkTheme()) Dark else Light,
    typography = AppTypography,
    content = content,
  )
}
