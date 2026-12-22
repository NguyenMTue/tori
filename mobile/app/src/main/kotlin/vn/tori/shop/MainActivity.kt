package vn.tori.shop

import android.content.ActivityNotFoundException
import android.content.Context
import android.os.Bundle
import android.widget.Toast
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.core.net.toUri
import androidx.core.os.LocaleListCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation3.runtime.NavKey
import androidx.navigation3.runtime.entryProvider
import androidx.navigation3.runtime.rememberNavBackStack
import androidx.navigation3.ui.NavDisplay
import kotlinx.serialization.Serializable
import vn.tori.shop.data.api.BikeCard
import vn.tori.shop.data.api.assetUrl
import vn.tori.shop.data.api.data
import vn.tori.shop.feature.ar.ArScreen
import vn.tori.shop.feature.bike.Bike3dScreen
import vn.tori.shop.feature.bike.BikeScreen
import vn.tori.shop.feature.bike.BikeViewModel
import vn.tori.shop.feature.catalogue.CatalogueScreen
import vn.tori.shop.feature.catalogue.CatalogueViewModel
import vn.tori.shop.ui.theme.ToriTheme

// AppCompatActivity, because setApplicationLocales needs it before Android 13.
class MainActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { ToriTheme { ToriNav() } }
    }
}

@Serializable
private data object Catalogue : NavKey

@Serializable
private data class Bike(val slug: String) : NavKey

@Serializable
private data class Bike3d(val model: String, val name: String) : NavKey

@Serializable
private data class BikeAr(val model: String) : NavKey

@Composable
private fun ToriNav() {
    val backStack = rememberNavBackStack(Catalogue)
    fun back() {
        backStack.removeLastOrNull()
    }
    fun open3d(model: String, name: String) {
        assetUrl(BuildConfig.ORIGIN, model)?.let { backStack.add(Bike3d(it, name)) }
    }
    NavDisplay(
        backStack,
        entryProvider = entryProvider {
            entry<Catalogue> { CatalogueRoute(onOpen = { backStack.add(Bike(it.slug)) }, ::open3d) }
            entry<Bike> { key -> BikeRoute(key.slug, ::back, ::open3d) }
            entry<Bike3d> { key -> Bike3dScreen(key.model, key.name, ::back, onOpenAr = { backStack.add(BikeAr(key.model)) }) }
            entry<BikeAr> { key -> ArScreen(key.model, ::back) }
        },
    )
}

@Composable
private fun CatalogueRoute(onOpen: (BikeCard) -> Unit, onOpen3dSample: (model: String, name: String) -> Unit) {
    val api = (LocalContext.current.applicationContext as App).api
    val catalogue = viewModel { CatalogueViewModel(api) }
    val state by catalogue.state.collectAsStateWithLifecycle()
    val locale = stringResource(R.string.api_locale)
    LaunchedEffect(locale) { catalogue.show(locale) }
    CatalogueScreen(
        state = state,
        onFilter = catalogue::filter,
        onRetry = { catalogue.reload() },
        onSwitchLanguage = {
            val other = if (locale == "vi") "en" else "vi"
            AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(other))
        },
        onOpen = onOpen,
        // Until the shop's data has 3D models, testers need another way to reach 3D and AR.
        onOpen3dSample = onOpen3dSample.takeIf { BuildConfig.DEBUG },
    )
}

@Composable
private fun BikeRoute(slug: String, onBack: () -> Unit, onOpen3d: (model: String, name: String) -> Unit) {
    val context = LocalContext.current
    val api = (context.applicationContext as App).api
    // shortcut: kept per bike until the app closes; add lifecycle-viewmodel-navigation3 when a page holds more than text
    val model = viewModel(key = slug) { BikeViewModel(api, slug) }
    val state by model.state.collectAsStateWithLifecycle()
    val locale = stringResource(R.string.api_locale)
    LaunchedEffect(locale) { model.show(locale) }
    BikeScreen(
        state = state,
        onBack = onBack,
        onRetry = { model.show(locale) },
        onChoose = model::choose,
        onRetryNearby = model::loadNearby,
        onOpen3d = { path -> onOpen3d(path, state.bike.data?.name.orEmpty()) },
        onBuy = { context.openShopPage(slug) },
    )
}

/** Buying happens on the web until the app has its own cart (slice E1). */
private fun Context.openShopPage(slug: String) {
    val page = BuildConfig.ORIGIN.toUri().buildUpon().appendPath("bikes").appendPath(slug).build()
    try {
        CustomTabsIntent.Builder().build().launchUrl(this, page)
    } catch (_: ActivityNotFoundException) {
        Toast.makeText(this, R.string.browser_none, Toast.LENGTH_LONG).show()
    }
}
