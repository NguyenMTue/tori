package vn.tori.shop.data.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.create
import retrofit2.http.GET
import retrofit2.http.Query

interface ToriApi {
    @GET("api/bikes")
    suspend fun bikes(
        @Query("locale") locale: String,
        // shortcut: 100 is the server's maximum, load by page once the shop has more bikes than that
        @Query("limit") limit: Int = 100,
    ): List<BikeCard>
}

/** Same names as `BikeCard` in backend/tori/catalogue.py; fields the app does not show are left out. */
@Serializable
data class BikeCard(
    val slug: String,
    val name: String,
    val category: String,
    @SerialName("poster_path") val posterPath: String?,
    @SerialName("from_price_vnd") val fromPriceVnd: Long?,
    val available: Int,
)

/** The server sends either a path on its own origin or a full address on a maker's site. */
fun pictureUrl(origin: String, path: String): String? = origin.toHttpUrl().resolve(path)?.toString()

private val json = Json { ignoreUnknownKeys = true }

fun toriApi(origin: String): ToriApi = Retrofit.Builder()
    .baseUrl("${origin.trimEnd('/')}/")
    .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
    .build()
    .create()
