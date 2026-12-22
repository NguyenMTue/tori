package vn.tori.shop.data.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.create
import retrofit2.http.GET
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

    @GET("api/stores")
    suspend fun stores(): List<Store>

    @GET("api/stock")
    suspend fun stock(@Query("store") store: String, @Query("sku") sku: String): StockSnapshot

    @GET("api/pickup-slots")
    suspend fun pickupSlots(@Query("store_id") storeId: Int): List<PickupSlot>

    @GET("api/zones")
    suspend fun zones(): List<DeliveryZone>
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

/** Pictures and 3D files: the server sends a path on its own origin or a full address on a maker's site. */
fun assetUrl(origin: String, path: String): String? = origin.toHttpUrl().resolve(path)?.toString()

private val json = Json { ignoreUnknownKeys = true }

fun toriApi(origin: String): ToriApi = Retrofit.Builder()
    .baseUrl("${origin.trimEnd('/')}/")
    .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
    .build()
    .create()
