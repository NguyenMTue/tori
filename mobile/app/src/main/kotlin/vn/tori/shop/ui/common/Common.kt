package vn.tori.shop.ui.common

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import vn.tori.shop.R
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.data.api.UsdRate
import java.text.NumberFormat
import java.util.Currency
import java.util.Locale

/** True when the app speaks Vietnamese. Follows the texts, so it can never disagree with them. */
@Composable
fun isVietnamese() = stringResource(R.string.api_locale) == "vi"

@Composable
fun Loading(modifier: Modifier = Modifier) {
    val loading = stringResource(R.string.loading)
    CircularProgressIndicator(modifier.semantics { contentDescription = loading })
}

@Composable
fun ErrorWithRetry(error: LoadError, onRetry: () -> Unit, modifier: Modifier = Modifier) {
    Centred(modifier) {
        Text(
            stringResource(
                when (error) {
                    LoadError.OFFLINE -> R.string.error_offline
                    LoadError.BUSY -> R.string.error_busy
                    LoadError.MISSING -> R.string.error_missing
                    LoadError.SERVER -> R.string.error_server
                },
            ),
            Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            textAlign = TextAlign.Center,
        )
        if (error != LoadError.MISSING) Button(onRetry) { Text(stringResource(R.string.retry)) }
    }
}

@Composable
fun Centred(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) { content() }
}

@Composable
fun BackButton(onBack: () -> Unit, modifier: Modifier = Modifier) {
    IconButton(onBack, modifier) { Icon(painterResource(R.drawable.ic_back), stringResource(R.string.back)) }
}

/** One of several answers to a question; [description] replaces the label for TalkBack. */
@Composable
fun Choice(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    description: String? = null,
) {
    FilterChip(
        selected = selected,
        onClick = onClick,
        label = { Text(label, if (description == null) Modifier else Modifier.semantics { contentDescription = description }) },
        modifier = modifier.semantics { role = Role.RadioButton },
        enabled = enabled,
        shape = MaterialTheme.shapes.extraLarge,
    )
}

/** Dong in Vietnamese and dollars in English, as on the web; ≈ marks a price converted from the maker's price abroad. */
@Composable
fun priceText(vnd: Long?, usdMinor: Long?, converted: Boolean): String {
    val vi = isVietnamese()
    val amount = if (vi) vnd else usdMinor
    return when {
        amount != null -> (if (converted) "≈\u00a0" else "") + if (vi) formatVnd(amount, true) else formatUsd(amount)
        vnd == null -> stringResource(R.string.price_unverified)
        else -> stringResource(R.string.price_no_usd)
    }
}

fun formatVnd(amount: Long, vi: Boolean): String =
    NumberFormat.getCurrencyInstance(if (vi) Locale.forLanguageTag("vi-VN") else Locale.US).apply {
        currency = Currency.getInstance("VND")
        maximumFractionDigits = 0
    }.format(amount)

private fun formatUsd(minor: Long): String = NumberFormat.getCurrencyInstance(Locale.US).format(minor.toBigDecimal().movePointLeft(2))

/** Whose exchange rate the dollar prices use. The source asks for this line. */
@Composable
fun RateCredit(rate: UsdRate?, modifier: Modifier = Modifier) {
    if (rate == null || isVietnamese()) return
    val source = if (rate.source == "ExchangeRate-API") "Rates By Exchange Rate API (exchangerate-api.com)" else rate.source
    Text(
        stringResource(R.string.rate_credit, source, rate.effectiveOn),
        modifier,
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
}
