package vn.tori.shop

import android.app.Application
import android.content.Context
import androidx.core.app.NotificationManagerCompat
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import vn.tori.shop.data.Visits
import vn.tori.shop.data.api.AssistantClient
import vn.tori.shop.data.api.ToriApi
import vn.tori.shop.data.api.WebCookies
import vn.tori.shop.data.api.toriApi
import vn.tori.shop.data.api.toriClient
import vn.tori.shop.feature.visit.setAlarm

class App : Application() {
    private val mutableUnauthorized = MutableSharedFlow<String>(extraBufferCapacity = 8, onBufferOverflow = BufferOverflow.DROP_OLDEST)
    val unauthorized: SharedFlow<String> = mutableUnauthorized.asSharedFlow()

    private val httpClient by lazy { toriClient(BuildConfig.ORIGIN, WebCookies()) { mutableUnauthorized.tryEmit(it) } }
    val api: ToriApi by lazy { toriApi(BuildConfig.ORIGIN, client = httpClient) }
    val assistant: AssistantClient by lazy { AssistantClient(BuildConfig.ORIGIN, httpClient) }

    private val kept by lazy { getSharedPreferences("visits", Context.MODE_PRIVATE) }

    /** Whose visits these are after a sign-in; see AccountViewModel. */
    var owner: String?
        get() = kept.getString("owner", null)
        set(value) = kept.edit().putString("owner", value).apply()

    /** True while an older assistant chat still needs to be deleted on the server. */
    var chatClearPending: Boolean
        get() = kept.getBoolean("chat_clear_pending", false)
        set(value) = kept.edit().putBoolean("chat_clear_pending", value).apply()

    val visits: Visits by lazy {
        Visits({ kept.getString("all", null) }, { kept.edit().putString("all", it).apply() }, { setAlarm(this, it) })
    }

    /** Somebody signed out: their visits go, and the reminders already shown with them. */
    fun forgetVisits() {
        visits.clear()
        NotificationManagerCompat.from(this).cancelAll()
    }

    override fun onCreate() {
        super.onCreate()
        // Android drops the alarms of an app that was stopped by force.
        visits.planNext()
    }
}
