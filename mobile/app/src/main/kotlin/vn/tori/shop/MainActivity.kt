package vn.tori.shop

import android.content.ActivityNotFoundException
import android.content.Context
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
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
import vn.tori.shop.feature.account.AccountScreen
import vn.tori.shop.feature.account.AccountViewModel
import vn.tori.shop.feature.account.OrderScreen
import vn.tori.shop.feature.account.OrderViewModel
import vn.tori.shop.feature.ar.ArScreen
import vn.tori.shop.feature.bike.Bike3dScreen
import vn.tori.shop.feature.bike.BikeScreen
import vn.tori.shop.feature.bike.BikeViewModel
import vn.tori.shop.feature.cart.CartScreen
import vn.tori.shop.feature.cart.CartViewModel
import vn.tori.shop.feature.catalogue.CatalogueScreen
import vn.tori.shop.feature.catalogue.CatalogueViewModel
import vn.tori.shop.feature.web.WebScreen
import vn.tori.shop.ui.common.Tab
import vn.tori.shop.ui.common.Tabs
import vn.tori.shop.ui.theme.ToriTheme

// AppCompatActivity, because setApplicationLocales needs it before Android 13.
class MainActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { ToriTheme { ToriNav() } }
    }
}

/** One of the four main pages. Bikes is always the lowest, so "back" from the others leads there. */
@Serializable
private data class Main(val tab: Tab) : NavKey

@Serializable
private data class Product(val slug: String, val gear: Boolean) : NavKey

@Serializable
private data class Bike3d(val model: String, val name: String) : NavKey

@Serializable
private data class BikeAr(val model: String) : NavKey

@Serializable
private data class Order(val id: String) : NavKey

/** A page of the website inside the app, with the app's cart and sign-in. */
@Serializable
private data class Web(val path: String, val title: Int) : NavKey

@Composable
private fun ToriNav() {
    val context = LocalContext.current
    val api = (context.applicationContext as App).api
    val cart = viewModel { CartViewModel(api) }
    val account = viewModel { AccountViewModel(api, onSession = cart::restart) }
    val cartState by cart.state.collectAsStateWithLifecycle()

    val backStack = rememberNavBackStack(Main(Tab.BIKES))
    fun back() {
        backStack.removeLastOrNull()
    }
    fun select(tab: Tab) {
        while (backStack.size > 1) backStack.removeLastOrNull()
        if (tab != Tab.BIKES) backStack.add(Main(tab))
    }
    fun open3d(model: String, name: String) {
        assetUrl(BuildConfig.ORIGIN, model)?.let { backStack.add(Bike3d(it, name)) }
    }

    LaunchedEffect(Unit) { cart.refresh() }
    val tab = (backStack.lastOrNull() as? Main)?.tab
    Column {
        // The bar stands on the phone's own buttons, so the page above it must not leave room for them again.
        Box(Modifier.weight(1f).then(if (tab == null) Modifier else Modifier.consumeWindowInsets(WindowInsets.navigationBars))) {
            NavDisplay(
                backStack,
                entryProvider = entryProvider {
                    entry<Main> { key ->
                        when (key.tab) {
                            Tab.BIKES, Tab.GEAR -> {
                                val gear = key.tab == Tab.GEAR
                                CatalogueRoute(gear, onOpen = { backStack.add(Product(it.slug, gear)) }, ::open3d)
                            }
                            Tab.CART -> CartRoute(
                                cart,
                                onOpen = { slug, gear -> backStack.add(Product(slug, gear)) },
                                onSelect = ::select,
                                onCheckout = { backStack.add(Web("/checkout", R.string.checkout_title)) },
                            )
                            Tab.ACCOUNT -> AccountRoute(account, onOpenOrder = { backStack.add(Order(it)) }, onOpenWeb = context::openShopPage)
                        }
                    }
                    entry<Product> { key -> ProductRoute(key.slug, key.gear, cart, ::back, ::open3d, onOpenCart = { select(Tab.CART) }) }
                    entry<Bike3d> { key -> Bike3dScreen(key.model, key.name, ::back, onOpenAr = { backStack.add(BikeAr(key.model)) }) }
                    entry<BikeAr> { key -> ArScreen(key.model, ::back) }
                    entry<Order> { key -> OrderRoute(key.id, ::back, onOpenPage = { path, title -> backStack.add(Web(path, title)) }, onSignIn = { select(Tab.ACCOUNT) }) }
                    entry<Web> { key ->
                        WebScreen(BuildConfig.ORIGIN, key.path, stringResource(R.string.api_locale), stringResource(key.title), ::back)
                    }
                },
            )
        }
        if (tab != null) Tabs(tab, cartState.cart?.count ?: 0, ::select)
    }
}

@Composable
private fun CatalogueRoute(gear: Boolean, onOpen: (BikeCard) -> Unit, onOpen3dSample: (model: String, name: String) -> Unit) {
    val api = (LocalContext.current.applicationContext as App).api
    val catalogue = viewModel(key = "catalogue-$gear") { CatalogueViewModel(api, gear) }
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
        onOpen3dSample = onOpen3dSample.takeIf { BuildConfig.DEBUG && !gear },
    )
}

@Composable
private fun ProductRoute(
    slug: String,
    gear: Boolean,
    cart: CartViewModel,
    onBack: () -> Unit,
    onOpen3d: (model: String, name: String) -> Unit,
    onOpenCart: () -> Unit,
) {
    val api = (LocalContext.current.applicationContext as App).api
    // shortcut: kept per product until the app closes; add lifecycle-viewmodel-navigation3 when a page holds more than text
    val model = viewModel(key = slug) { BikeViewModel(api, slug, gear) }
    val state by model.state.collectAsStateWithLifecycle()
    val cartState by cart.state.collectAsStateWithLifecycle()
    val locale = stringResource(R.string.api_locale)
    LaunchedEffect(locale) { model.show(locale) }
    BikeScreen(
        state = state,
        onBack = onBack,
        onRetry = { model.show(locale) },
        onChoose = model::choose,
        onRetryNearby = model::loadNearby,
        onOpen3d = { path -> onOpen3d(path, state.bike.data?.name.orEmpty()) },
        cart = cartState,
        onAdd = cart::add,
        onOpenCart = onOpenCart,
    )
}

@Composable
private fun CartRoute(cart: CartViewModel, onOpen: (slug: String, gear: Boolean) -> Unit, onSelect: (Tab) -> Unit, onCheckout: () -> Unit) {
    val state by cart.state.collectAsStateWithLifecycle()
    val locale = stringResource(R.string.api_locale)
    // Also after checkout, which leaves an empty cart.
    LaunchedEffect(Unit) { cart.refresh() }
    LaunchedEffect(locale) { cart.loadCards(locale) }
    CartScreen(
        state = state,
        onRefresh = cart::refresh,
        onQuantity = cart::setQuantity,
        onRemoveService = cart::removeService,
        onOpen = { line -> line.productSlug?.let { onOpen(it, !line.includesBike) } },
        onShop = { onSelect(Tab.BIKES) },
        onSignIn = { onSelect(Tab.ACCOUNT) },
        onCheckout = onCheckout,
    )
}

@Composable
private fun AccountRoute(account: AccountViewModel, onOpenOrder: (String) -> Unit, onOpenWeb: (String) -> Unit) {
    val state by account.state.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { account.refresh() }
    AccountScreen(state, account::refresh, account::signIn, account::signOut, onOpenOrder, onOpenWeb)
}

@Composable
private fun OrderRoute(id: String, onBack: () -> Unit, onOpenPage: (path: String, title: Int) -> Unit, onSignIn: () -> Unit) {
    val api = (LocalContext.current.applicationContext as App).api
    val model = viewModel(key = id) { OrderViewModel(api, id) }
    val state by model.state.collectAsStateWithLifecycle()
    // Also after the web page, which may have changed or paid it.
    LaunchedEffect(Unit) { model.refresh() }
    OrderScreen(
        state = state,
        onBack = onBack,
        onRefresh = model::refresh,
        onOpenPage = { onOpenPage("/orders/${Uri.encode(id)}", R.string.order) },
        onPay = { onOpenPage("/checkout?payment=${Uri.encode(id)}", R.string.checkout_title) },
        onSignIn = onSignIn,
    )
}

/** In the phone's browser, where the links of the shop's mails open too. It does not share the app's sign-in. */
private fun Context.openShopPage(path: String) {
    val page = BuildConfig.ORIGIN.toUri().buildUpon().appendEncodedPath(path).build()
    try {
        CustomTabsIntent.Builder().build().launchUrl(this, page)
    } catch (_: ActivityNotFoundException) {
        Toast.makeText(this, R.string.browser_none, Toast.LENGTH_LONG).show()
    }
}
