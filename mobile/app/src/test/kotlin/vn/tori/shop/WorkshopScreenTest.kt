package vn.tori.shop

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performScrollTo
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import vn.tori.shop.data.api.FreeTimes
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.Service
import vn.tori.shop.data.api.Services
import vn.tori.shop.data.api.UsdRate
import vn.tori.shop.data.api.WorkshopStore
import vn.tori.shop.feature.cart.CartState
import vn.tori.shop.feature.workshop.WorkshopScreen
import vn.tori.shop.feature.workshop.WorkshopState
import vn.tori.shop.ui.common.usdMinor
import vn.tori.shop.ui.theme.ToriTheme
import java.time.LocalDate

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = PHONE)
class WorkshopScreenTest {
    @get:Rule
    val rule = screenRule()

    private val services = listOf(
        Service("repair-assessment", "Đánh giá sửa chữa", "Repair assessment", minutes = 30, priceVnd = 0, assessment = true),
        Service("quick-check", "Kiểm tra nhanh", "Quick check", minutes = 30, priceVnd = 150_000, assessment = false),
    )

    private val workshopStores = listOf(WorkshopStore(1, "Hà Nội", "Hanoi"))

    private fun workshopState(rate: UsdRate?) = WorkshopState(
        days = listOf(LocalDate.of(2026, 12, 28)),
        catalogue = Load.Ready(Services(services, workshopStores, usdRate = rate)),
        selectedService = services.first(),
        selectedStoreId = 1,
        times = Load.Ready(FreeTimes(1, listOf("2026-12-28T03:00:00Z"))),
    )

    private fun show(rate: UsdRate?) = rule.setContent {
        ToriTheme {
            WorkshopScreen(
                state = workshopState(rate),
                cart = CartState(),
                onRetry = {},
                onFaultWords = {},
                onSuggest = {},
                onChooseService = {},
                onChooseSuggested = {},
                onChooseStore = {},
                onChooseDay = {},
                onChooseTime = {},
                onRetryTimes = {},
                onBookAssessment = {},
                onAddPaidService = {},
                onOpenCart = {},
            )
        }
    }

    @Test
    fun `english workshop shows USD with the server rate and rate credit`() {
        show(UsdRate("ExchangeRate-API", "2026-12-01", "25000"))
        rule.onNodeWithText("30 min · Free").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("30 min · $6.00").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("USD prices are estimates", substring = true).performScrollTo().assertIsDisplayed()
    }

    @Test
    fun `english workshop falls back to VND when there is no rate`() {
        show(null)
        rule.onNodeWithText("30 min · ₫150,000").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("USD prices are estimates", substring = true).assertDoesNotExist()
    }

    @Test
    @Config(qualifiers = "+vi")
    fun `vietnamese workshop shows VND even when a USD rate is present`() {
        show(UsdRate("ExchangeRate-API", "2026-12-01", "25000"))
        rule.onNodeWithText("30 phút · Miễn phí").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("30 phút · 150.000", substring = true).performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("$6.00", substring = true).assertDoesNotExist()
    }

    @Test
    fun `usdMinor matches server rounding and rejects missing or invalid rates`() {
        val rate = UsdRate("Test", "2026-12-01", "25000")
        assertEquals(600L, usdMinor(150_000, rate))
        assertEquals(1L, usdMinor(125, rate))
        assertEquals(2L, usdMinor(375, rate))
        assertEquals(1L, usdMinor(1, rate))
        assertEquals(0L, usdMinor(0, rate))
        assertEquals(591L, usdMinor(150_000, UsdRate("Test", "2026-12-01", "25400")))
        assertNull(usdMinor(150_000, null))
        assertNull(usdMinor(150_000, UsdRate("Test", "2026-12-01", null)))
        assertNull(usdMinor(150_000, UsdRate("Test", "2026-12-01", "0")))
        assertNull(usdMinor(150_000, UsdRate("Test", "2026-12-01", "bad")))
    }
}
