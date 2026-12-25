package vn.tori.shop.feature.web

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.serialization.json.JsonPrimitive
import vn.tori.shop.R
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.ui.common.BackButton
import vn.tori.shop.ui.common.ErrorWithRetry
import vn.tori.shop.ui.common.Loading
import vn.tori.shop.ui.common.pageBar

/** What the app does with an address that a page wants to go to. */
enum class Way { STAY, NO_SOCIAL, NOWHERE }

/**
 * The bank's pages for a card payment can be on any site, so every secure address stays here.
 * Google refuses to sign anyone in inside an app, and its page would be a dead end.
 */
fun way(origin: String, address: String): Way = when {
    address.startsWith("$origin/api/auth/") -> Way.NO_SOCIAL
    address.startsWith("https://") || address == origin || address.startsWith("$origin/") -> Way.STAY
    else -> Way.NOWHERE
}

/**
 * A first page that sets the language the website keeps in the browser, then goes to [path].
 * It is loaded with the shop's own address, so it may write there.
 */
fun entryPage(path: String, locale: String): String {
    fun quoted(text: String) = JsonPrimitive(text).toString().replace("<", "\\u003c")
    return "<!doctype html><script>localStorage.setItem('tori-locale',${quoted(locale)});location.replace(${quoted(path)})</script>"
}

/** One page of the shop with the app's cart and sign-in, see WebCookies. The app never sees a card number. */
@OptIn(ExperimentalMaterial3Api::class)
@SuppressLint("SetJavaScriptEnabled") // The shop's page is a script; the app gives it no functions of its own.
@Composable
fun WebScreen(origin: String, path: String, locale: String, title: String, onBack: () -> Unit) {
    var page by remember { mutableStateOf<WebView?>(null) }
    var failed by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var canGoBack by remember { mutableStateOf(false) }
    BackHandler(canGoBack && !failed) { page?.goBack() }
    Scaffold(
        topBar = { TopAppBar(title = { Text(title) }, navigationIcon = { BackButton(onBack) }, colors = pageBar()) },
    ) { padding ->
        Box(Modifier.padding(padding).imePadding().fillMaxSize(), Alignment.Center) {
            AndroidView(
                factory = { context ->
                    WebView(context).apply {
                        settings.javaScriptEnabled = true
                        settings.domStorageEnabled = true
                        settings.allowFileAccess = false
                        settings.allowContentAccess = false
                        webViewClient = object : WebViewClient() {
                            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                                if (!request.isForMainFrame) return false
                                val way = way(origin, request.url.toString())
                                if (way == Way.NO_SOCIAL) Toast.makeText(context, R.string.social_in_app, Toast.LENGTH_LONG).show()
                                return way != Way.STAY
                            }

                            override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
                                loading = true
                            }

                            override fun onPageFinished(view: WebView, url: String) {
                                loading = false
                            }

                            override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) {
                                canGoBack = view.canGoBack()
                            }

                            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                                if (request.isForMainFrame) failed = true
                            }
                        }
                        loadDataWithBaseURL("$origin/", entryPage(path, locale), "text/html", "utf-8", null)
                        page = this
                    }
                },
                modifier = Modifier.fillMaxSize(),
                onRelease = { it.destroy() },
            )
            if (failed) {
                Surface(Modifier.fillMaxSize()) {
                    ErrorWithRetry(LoadError.OFFLINE, {
                        failed = false
                        page?.loadDataWithBaseURL("$origin/", entryPage(path, locale), "text/html", "utf-8", null)
                    })
                }
            } else if (loading) {
                Loading()
            }
        }
    }
}
