package vn.tori.shop.data.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import okhttp3.CookieJar
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.create
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.HTTP
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

// ContractTest compares this file with the backend. Fields the app does not show are left out.

interface ToriApi {
    @GET("api/bikes")
    suspend fun bikes(
        @Query("locale") locale: String,
        @Query("category") category: String? = null,
        @Query("size") size: String? = null,
        @Query("min_price_vnd") minPriceVnd: Long? = null,
        @Query("max_price_vnd") maxPriceVnd: Long? = null,
        @Query("in_stock") inStock: Boolean? = null,
        @Query("store") store: String? = null,
        // shortcut: 100 is the server's maximum, load by page once the shop has more bikes than that
        @Query("limit") limit: Int = 100,
    ): List<BikeCard>

    @GET("api/bikes/{slug}")
    suspend fun bike(@Path("slug") slug: String, @Query("locale") locale: String): BikeDetail

    /** Every kind of product, bikes too. [limit] is the server's maximum. */
    @GET("api/products")
    suspend fun products(
        @Query("locale") locale: String,
        @Query("kind") kind: String? = null,
        @Query("size") size: String? = null,
        @Query("min_price_vnd") minPriceVnd: Long? = null,
        @Query("max_price_vnd") maxPriceVnd: Long? = null,
        @Query("in_stock") inStock: Boolean? = null,
        @Query("store") store: String? = null,
        @Query("offset") offset: Int? = null,
        @Query("limit") limit: Int = 100,
    ): List<BikeCard>

    @GET("api/products/{slug}")
    suspend fun product(@Path("slug") slug: String, @Query("locale") locale: String): BikeDetail

    @GET("api/stores")
    suspend fun stores(): List<Store>

    @GET("api/stock")
    suspend fun stock(@Query("store") store: String, @Query("sku") sku: String): StockSnapshot

    @GET("api/pickup-slots")
    suspend fun pickupSlots(@Query("store_id") storeId: Int): List<PickupSlot>

    @GET("api/zones")
    suspend fun zones(): List<DeliveryZone>

    @GET("api/cart")
    suspend fun cart(): Cart

    @PUT("api/cart/lines/{sku}")
    suspend fun setCartLine(@Path("sku") sku: String, @Body edit: CartEdit): Cart

    @DELETE("api/cart/lines/{sku}")
    suspend fun removeCartLine(
        @Path("sku") sku: String,
        @Query("checkout_id") checkoutId: String,
        @Query("revision") revision: Int,
    ): Cart

    @HTTP(method = "DELETE", path = "api/cart/services/{service_id}", hasBody = true)
    suspend fun removeCartService(@Path("service_id") id: String, @Body version: CartVersion): Cart

    @POST("api/auth/login")
    suspend fun signIn(@Body credentials: Credentials): Profile

    @POST("api/logout")
    suspend fun signOut()

    @GET("api/me")
    suspend fun me(): Profile

    @GET("api/me/orders")
    suspend fun orders(): List<AccountOrder>

    @GET("api/orders/{order_id}")
    suspend fun order(@Path("order_id") id: String): OrderDetail
}

@Serializable
data class UsdRate(val source: String, @SerialName("effective_on") val effectiveOn: String)

@Serializable
data class BikeCard(
    val slug: String,
    val name: String,
    val category: String,
    @SerialName("category_name") val categoryName: String,
    @SerialName("poster_path") val posterPath: String?,
    @SerialName("from_price_vnd") val fromPriceVnd: Long?,
    @SerialName("from_price_usd_minor") val fromPriceUsdMinor: Long?,
    @SerialName("usd_rate") val usdRate: UsdRate?,
    val available: Int,
    @SerialName("price_converted") val priceConverted: Boolean = false,
    /** Null from a server that does not list sizes yet; it does not know the store filter either. */
    val sizes: List<String>? = null,
    val kind: String = "bike",
    val brand: String? = null,
)

@Serializable
data class BikeDetail(
    val slug: String,
    val name: String,
    val category: String,
    @SerialName("category_name") val categoryName: String,
    val description: String,
    val demo: Boolean,
    val provenance: JsonObject,
    val photos: List<PublicPhoto>,
    val specs: JsonObject,
    @SerialName("usd_rate") val usdRate: UsdRate?,
    val variants: List<Variant>,
)

/** A photo the shop's staff added; [alt] says what it shows. */
@Serializable
data class PublicPhoto(val url: String, val alt: String)

@Serializable
data class Variant(
    val sku: String,
    val options: Map<String, String>,
    val media: Media?,
    @SerialName("price_vnd") val priceVnd: Long?,
    @SerialName("price_usd_minor") val priceUsdMinor: Long?,
    val purchasable: Boolean,
    val available: Int,
    /** No recorded weight, so no delivery fee: the shop cannot send it. */
    @SerialName("pickup_only") val pickupOnly: Boolean = false,
)

@Serializable
data class Media(
    @SerialName("poster_path") val posterPath: String,
    @SerialName("angle_paths") val anglePaths: List<String>,
    @SerialName("glb_path") val glbPath: String? = null,
    @SerialName("reference_size") val referenceSize: String? = null,
)

@Serializable
data class Store(
    val id: Int,
    val code: String,
    @SerialName("name_vi") val nameVi: String,
    @SerialName("name_en") val nameEn: String,
) {
    fun name(vi: Boolean) = if (vi) nameVi.replace(Regex("^Thành phố "), "TP. ") else nameEn
}

@Serializable
data class StockSnapshot(val entries: List<StockEntry>)

@Serializable
data class StockEntry(val sku: String, val available: Int)

@Serializable
data class PickupSlot(@SerialName("starts_at") val startsAt: String, val available: Int)

@Serializable
data class DeliveryZone(@SerialName("lead_days") val leadDays: Int)

@Serializable
data class Cart(
    @SerialName("checkout_id") val checkoutId: String,
    /** Goes up with every change; an edit with an old one is refused. */
    val revision: Int,
    val lines: List<CartLine>,
    val services: List<CartService> = emptyList(),
    @SerialName("usd_rate") val usdRate: UsdRate? = null,
) {
    val count get() = lines.sumOf { it.quantity } + services.size
}

@Serializable
data class CartLine(
    val sku: String,
    val options: Map<String, String>,
    val quantity: Int,
    @SerialName("unit_vnd") val unitVnd: Long?,
    val stock: List<LineStock>,
    @SerialName("unit_usd_minor") val unitUsdMinor: Long? = null,
    @SerialName("product_slug") val productSlug: String? = null,
    @SerialName("name_vi") val nameVi: String? = null,
    @SerialName("name_en") val nameEn: String? = null,
    @SerialName("weight_grams") val weightGrams: Long? = null,
    @SerialName("includes_bike") val includesBike: Boolean = true,
    /** Set for a part bought for one bike the customer owns; its quantity is fixed. */
    @SerialName("bike_unit_id") val bikeUnitId: String? = null,
) {
    val available get() = stock.sumOf { it.available }
    fun name(vi: Boolean) = (if (vi) nameVi else nameEn) ?: sku
}

@Serializable
data class LineStock(val available: Int)

@Serializable
data class CartService(val id: String, val service: String, @SerialName("starts_at") val startsAt: String)

@Serializable
data class CartVersion(@SerialName("checkout_id") val checkoutId: String, val revision: Int)

@Serializable
data class CartEdit(@SerialName("checkout_id") val checkoutId: String, val revision: Int, val quantity: Int)

/** Not a data class: its toString would show the password. */
@Serializable
class Credentials(val email: String, val password: String)

@Serializable
data class Profile(val email: String, val role: String)

@Serializable
data class AccountOrder(
    @SerialName("order_id") val id: String,
    val state: String,
    val cancelled: Boolean,
    val currency: String,
    @SerialName("total_minor") val totalMinor: Long,
)

@Serializable
data class OrderDetail(
    val id: String,
    val state: String,
    val cancelled: Boolean,
    @SerialName("placed_at") val placedAt: String?,
    val currency: String,
    @SerialName("total_minor") val totalMinor: Long,
    @SerialName("fee_minor") val feeMinor: Long,
    val cash: Cash?,
    @SerialName("pickup_store_id") val pickupStoreId: Int?,
    val appointment: Pickup?,
    @SerialName("can_book") val canBook: Boolean,
    val lines: List<OrderLine>,
    val units: List<OrderUnit>,
    val shipments: List<Shipment>,
    val workshop: List<WorkshopVisit>,
    val refunds: List<Refund>,
    val aftercare: Aftercare,
)

@Serializable
data class Cash(val method: String, val state: String, @SerialName("amount_minor") val amountMinor: Long)

@Serializable
data class Pickup(val state: String, @SerialName("starts_at") val startsAt: String?, val ready: Boolean)

@Serializable
data class OrderLine(val id: String, val name: String, val options: Map<String, String>, val quantity: Int)

@Serializable
data class OrderUnit(val id: String, @SerialName("line_id") val lineId: String)

@Serializable
data class Shipment(val status: String, @SerialName("promised_on") val promisedOn: String, val tracking: String?)

@Serializable
data class WorkshopVisit(val name: String, @SerialName("starts_at") val startsAt: String, val state: String)

@Serializable
data class Refund(@SerialName("amount_minor") val amountMinor: Long, val status: String)

@Serializable
data class Aftercare(@SerialName("return_claims") val claims: List<ReturnClaim> = emptyList())

@Serializable
data class ReturnClaim(@SerialName("unit_id") val unitId: String, val status: String)

/** Pictures and 3D files: the server sends a path on its own origin or a full address on a maker's site. */
fun assetUrl(origin: String, path: String): String? = origin.toHttpUrl().resolve(path)?.toString()

private val json = Json { ignoreUnknownKeys = true }

/** [cookies] keep the guest's cart and the sign-in; without them every call is a new visitor. */
fun toriApi(origin: String, cookies: CookieJar = CookieJar.NO_COOKIES): ToriApi = Retrofit.Builder()
    .baseUrl("${origin.trimEnd('/')}/")
    .client(
        OkHttpClient.Builder().cookieJar(cookies).addInterceptor { chain ->
            // The server refuses a change without its own origin, and names the device in the list of sign-ins.
            chain.proceed(
                chain.request().newBuilder().header("Origin", origin.trimEnd('/')).header("User-Agent", "Tori Android").build(),
            )
        }.build(),
    )
    .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
    .build()
    .create()
