package vn.tori.shop

import android.app.Application
import vn.tori.shop.data.api.ToriApi
import vn.tori.shop.data.api.toriApi

class App : Application() {
    val api: ToriApi by lazy { toriApi(BuildConfig.ORIGIN) }
}
