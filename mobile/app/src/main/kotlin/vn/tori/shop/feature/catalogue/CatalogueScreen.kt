package vn.tori.shop.feature.catalogue

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import vn.tori.shop.BuildConfig
import vn.tori.shop.R
import vn.tori.shop.data.api.BikeCard
import vn.tori.shop.data.api.pictureUrl
import java.text.NumberFormat
import java.util.Currency
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CatalogueScreen(
    state: CatalogueState,
    onRetry: () -> Unit,
    onSwitchLanguage: () -> Unit,
    onOpen3d: (() -> Unit)?,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.bikes)) },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                actions = {
                    onOpen3d?.let { TextButton(it) { Text(stringResource(R.string.bike_view_3d)) } }
                    TextButton(onSwitchLanguage) { Text(stringResource(R.string.other_language)) }
                },
            )
        },
    ) { padding ->
        when (state) {
            CatalogueState.Loading -> Centred(padding) {
                val loading = stringResource(R.string.loading)
                CircularProgressIndicator(Modifier.semantics { contentDescription = loading })
            }

            is CatalogueState.Error -> Centred(padding) {
                Text(
                    stringResource(
                        when (state.kind) {
                            LoadError.OFFLINE -> R.string.error_offline
                            LoadError.BUSY -> R.string.error_busy
                            LoadError.SERVER -> R.string.error_server
                        },
                    ),
                    textAlign = TextAlign.Center,
                )
                Button(onRetry) { Text(stringResource(R.string.retry)) }
            }

            is CatalogueState.Content ->
                if (state.bikes.isEmpty()) {
                    Centred(padding) { Text(stringResource(R.string.bikes_empty), textAlign = TextAlign.Center) }
                } else {
                    BikeGrid(state.bikes, padding)
                }
        }
    }
}

@Composable
private fun Centred(padding: PaddingValues, content: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxSize().padding(padding).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) { content() }
}

@Composable
private fun BikeGrid(bikes: List<BikeCard>, padding: PaddingValues) {
    LazyVerticalGrid(
        GridCells.Adaptive(minSize = 260.dp),
        Modifier.fillMaxSize().padding(padding),
        contentPadding = PaddingValues(16.dp),
        horizontalArrangement = Arrangement.spacedBy(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        items(bikes, key = { it.slug }) { BikeTile(it) }
    }
}

@Composable
private fun BikeTile(bike: BikeCard) {
    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Box(Modifier.fillMaxWidth().aspectRatio(4f / 3f).background(MaterialTheme.colorScheme.surfaceVariant)) {
            bike.posterPath?.let {
                // The name right below already says what the picture shows.
                AsyncImage(pictureUrl(BuildConfig.ORIGIN, it), contentDescription = null, Modifier.fillMaxSize())
            }
        }
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(bike.name, style = MaterialTheme.typography.titleMedium)
            Text(
                bike.fromPriceVnd?.let { stringResource(R.string.price_from, formatVnd(it)) }
                    ?: stringResource(R.string.price_missing),
            )
            Text(
                stringResource(if (bike.available > 0) R.string.in_stock else R.string.out_of_stock),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun formatVnd(amount: Long): String =
    NumberFormat.getCurrencyInstance(Locale.forLanguageTag(stringResource(R.string.api_locale)))
        .apply {
            currency = Currency.getInstance("VND")
            maximumFractionDigits = 0
        }
        .format(amount)
