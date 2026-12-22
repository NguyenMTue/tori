package vn.tori.shop.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import vn.tori.shop.R

// Values from frontend/src/tokens.css.
private val Light = lightColorScheme(
    background = Color(0xFFF6F8F9),
    onBackground = Color(0xFF20282D),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF20282D),
    surfaceVariant = Color(0xFFE7ECEE),
    onSurfaceVariant = Color(0xFF4E5B63),
    primary = Color(0xFF50591B),
    onPrimary = Color(0xFFFFFFFF),
    outline = Color(0xFF65737A),
    outlineVariant = Color(0xFFCBD4D8),
    error = Color(0xFFB3261E),
)

private val Dark = darkColorScheme(
    background = Color(0xFF171C20),
    onBackground = Color(0xFFF5F8F9),
    surface = Color(0xFF222A30),
    onSurface = Color(0xFFF5F8F9),
    surfaceVariant = Color(0xFF48545B),
    onSurfaceVariant = Color(0xFFC0CCD2),
    primary = Color(0xFFD5E67D),
    onPrimary = Color(0xFF252C0B),
    outline = Color(0xFF9BAFB9),
    outlineVariant = Color(0xFF4A5C66),
    error = Color(0xFFFFB4AB),
)

@OptIn(ExperimentalTextApi::class)
private val Manrope = FontFamily(
    listOf(FontWeight.SemiBold, FontWeight.Bold).map {
        Font(R.font.manrope, it, variationSettings = FontVariation.Settings(FontVariation.weight(it.weight)))
    },
)

private val BeVietnamPro = FontFamily(
    Font(R.font.be_vietnam_pro_regular),
    Font(R.font.be_vietnam_pro_semibold, FontWeight.SemiBold),
    Font(R.font.be_vietnam_pro_bold, FontWeight.Bold),
)

private fun TextStyle.heading() = copy(fontFamily = Manrope, fontWeight = FontWeight.Bold)
private fun TextStyle.body() = copy(fontFamily = BeVietnamPro)
private fun TextStyle.label() = copy(fontFamily = BeVietnamPro, fontWeight = FontWeight.SemiBold)

private val ToriTypography = Typography().run {
    copy(
        headlineLarge = headlineLarge.heading(),
        headlineMedium = headlineMedium.heading(),
        headlineSmall = headlineSmall.heading(),
        titleLarge = titleLarge.heading(),
        titleMedium = titleMedium.heading(),
        titleSmall = titleSmall.heading(),
        bodyLarge = bodyLarge.body(),
        bodyMedium = bodyMedium.body(),
        bodySmall = bodySmall.body(),
        labelLarge = labelLarge.label(),
        labelMedium = labelMedium.label(),
        labelSmall = labelSmall.label(),
    )
}

@Composable
fun ToriTheme(content: @Composable () -> Unit) = MaterialTheme(
    colorScheme = if (isSystemInDarkTheme()) Dark else Light,
    shapes = Shapes(medium = RoundedCornerShape(16.dp)),
    typography = ToriTypography,
    content = content,
)
