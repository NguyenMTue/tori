package vn.tori.shop

import androidx.compose.ui.MotionDurationScale
import androidx.compose.ui.test.ComposeUiTestConfig
import androidx.compose.ui.test.junit4.v2.createComposeRule
import com.github.takahirom.roborazzi.RobolectricDeviceQualifiers
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import vn.tori.shop.data.Nearby
import vn.tori.shop.data.StoreStock
import vn.tori.shop.data.api.Aftercare
import vn.tori.shop.data.api.BikeCard
import vn.tori.shop.data.api.BikeDetail
import vn.tori.shop.data.api.Cart
import vn.tori.shop.data.api.CartLine
import vn.tori.shop.data.api.LineStock
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.OrderDetail
import vn.tori.shop.data.api.OrderLine
import vn.tori.shop.data.api.OrderUnit
import vn.tori.shop.data.api.Refund
import vn.tori.shop.data.api.ReturnClaim
import vn.tori.shop.data.api.Shipment
import vn.tori.shop.data.api.Store
import vn.tori.shop.data.api.UsdRate
import vn.tori.shop.data.api.Variant
import vn.tori.shop.feature.account.OrderState
import vn.tori.shop.feature.bike.BikeState
import vn.tori.shop.feature.catalogue.CatalogueState
import java.time.Instant

// Fixed sample data for the screen tests. No photos, so nothing waits on the network.

/** One phone and one language for every screen test; a test adds "+vi" or "+night" on top. */
const val PHONE = "en-rUS-" + RobolectricDeviceQualifiers.Pixel5

/** Animations jump to their end, so every frame the tests see is a settled one. */
private object NoMotion : MotionDurationScale {
    override val scaleFactor = 0f
}

fun screenRule() = createComposeRule(ComposeUiTestConfig(effectContext = NoMotion))

private val rate = UsdRate("ExchangeRate-API", "2026-12-01")

val stores = listOf(Store(1, "hcm", "Thành phố Hồ Chí Minh", "Ho Chi Minh City"), Store(2, "hn", "Hà Nội", "Hanoi"))

fun cards(vi: Boolean = false) = listOf(
    BikeCard(
        "sample-city", "Sample City 3", "city", if (vi) "Xe đô thị" else "City", null,
        12_900_000, 49_000, rate, 4, sizes = listOf("S", "M", "L"),
    ),
    BikeCard(
        "sample-road", "Sample Road 2", "road", if (vi) "Xe đường trường" else "Road", null,
        24_500_000, 93_000, rate, 0, sizes = listOf("52", "54", "56"),
    ),
    BikeCard(
        "sample-gravel", "Sample Gravel 1", "gravel", "Gravel", null,
        31_000_000, null, rate, 2, priceConverted = true, sizes = listOf("M"),
    ),
)

fun catalogue(vi: Boolean = false) = cards(vi).let { CatalogueState(bikes = Load.Ready(it), all = it, stores = stores) }

private fun json(text: String): JsonObject = Json.parseToJsonElement(text).jsonObject

private fun variant(finish: String, size: String, available: Int) =
    Variant("SC3-$finish-$size", mapOf("finish" to finish, "size" to size), null, 12_900_000, 49_000, available > 0, available)

/** Green is made in S and M, Grey only in M and L. */
val bike = BikeDetail(
    slug = "sample-city",
    name = "Sample City 3",
    category = "city",
    categoryName = "City",
    description = "An upright city bike with a rack and mudguards.",
    demo = false,
    provenance = json("{}"),
    photos = emptyList(),
    specs = json("""{"Frame": "Aluminium", "Fork": "Steel", "Brakes": "Rim brakes", "Weight": 13.2}"""),
    usdRate = rate,
    variants = listOf(variant("Green", "S", 2), variant("Green", "M", 0), variant("Grey", "M", 1), variant("Grey", "L", 3)),
)

val nearby = Nearby(
    listOf(StoreStock(stores[0], 2, Instant.parse("2026-12-28T03:00:00Z")), StoreStock(stores[1], 0, null)),
    leadDays = 3,
)

fun bikeState() = BikeState(Load.Ready(bike), bike.variants[0], nearby = Load.Ready(nearby))

val cart = Cart(
    "c1", 3,
    listOf(
        CartLine(
            "SC3-Green-S", mapOf("finish" to "Green", "size" to "S"), 1, 12_900_000, listOf(LineStock(2), LineStock(0)), 49_000,
            "sample-city", "Xe Sample City 3", "Sample City 3", 13_200,
        ),
        CartLine("BOTTLE", emptyMap(), 2, 200_000, listOf(LineStock(5)), 800, "sample-bottle", "Bình nước", "Sample Bottle", null, false),
    ),
    usdRate = rate,
)

/** Two bottles were bought; one was swapped, and the parcel is on its way. */
val order = OrderDetail(
    "0b9c", "kept", false, "2026-12-24T18:30:00Z", "VND", 13_330_000, 30_000, null, null, null, false,
    listOf(OrderLine("l1", "Sample Bottle", mapOf("finish" to "Clear"), 2)),
    listOf(OrderUnit("u1", "l1"), OrderUnit("u2", "l1")),
    listOf(Shipment("shipped", "2026-12-28", "T-1")),
    emptyList(),
    listOf(Refund(200_000, "due")),
    Aftercare(listOf(ReturnClaim("u2", "exchanged"))),
)

val orderState = OrderState(Load.Ready(order))
