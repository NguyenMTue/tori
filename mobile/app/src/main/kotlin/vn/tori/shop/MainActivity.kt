package vn.tori.shop

import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.core.os.LocaleListCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation3.runtime.NavKey
import androidx.navigation3.runtime.entryProvider
import androidx.navigation3.runtime.rememberNavBackStack
import androidx.navigation3.ui.NavDisplay
import kotlinx.serialization.Serializable
import vn.tori.shop.data.api.BikeCard
import vn.tori.shop.feature.ar.ArScreen
import vn.tori.shop.feature.bike.Bike3dScreen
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
private data class Bike3d(val model: String) : NavKey

@Serializable
private data class BikeAr(val model: String) : NavKey

@Composable
private fun ToriNav() {
    val backStack = rememberNavBackStack(Catalogue)
    NavDisplay(
        backStack,
        entryProvider = entryProvider {
            entry<Catalogue> { CatalogueRoute(onOpen = {}, onOpen3dSample = { backStack.add(Bike3d(SAMPLE_MODEL)) }) }
            entry<Bike3d> { key -> Bike3dScreen(key.model, onOpenAr = { backStack.add(BikeAr(key.model)) }) }
            entry<BikeAr> { key -> ArScreen(key.model) }
        },
    )
}

@Composable
private fun CatalogueRoute(onOpen: (BikeCard) -> Unit, onOpen3dSample: () -> Unit) {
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
        // shortcut: a bundled bike, debug builds only, until the shop's data has 3D models
        onOpen3dSample = onOpen3dSample.takeIf { BuildConfig.DEBUG },
    )
}

private const val SAMPLE_MODEL = "models/city.glb"
