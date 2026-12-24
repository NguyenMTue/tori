package vn.tori.shop

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.feature.bike.BikeScreen
import vn.tori.shop.feature.bike.BikeState
import vn.tori.shop.feature.bike.Moved
import vn.tori.shop.ui.theme.ToriTheme

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = PHONE)
class BikeScreenTest {
    @get:Rule
    val rule = screenRule()

    private val chosen = mutableListOf<Pair<String, String>>()
    private val done = mutableListOf<String>()

    private fun show(state: BikeState = bikeState()) = rule.setContent {
        ToriTheme {
            BikeScreen(
                state,
                onBack = { done += "back" },
                onRetry = { done += "retry" },
                onChoose = { key, value -> chosen += key to value },
                onRetryNearby = { done += "nearby" },
                onOpen3d = { done += "3d" },
                onBuy = { done += "buy" },
            )
        }
    }

    @Test
    fun `shows the chosen variant's price, stock, stores, pickup and delivery`() {
        show()
        rule.onNodeWithText("Sample City 3").assertIsDisplayed()
        rule.onNodeWithText("Colour: Green").assertIsDisplayed()
        rule.onNodeWithText("$490.00").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("2 in stock").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Ho Chi Minh City: 2 in stock").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Hanoi: none").performScrollTo().assertIsDisplayed()
        // The shop's clock: 03:00 UTC is 10:00 in Ho Chi Minh City.
        rule.onNodeWithText("from Mon 28/12, 10:00, Ho Chi Minh City").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("ready from 3 days, the fee depends on your area at checkout").performScrollTo().assertIsDisplayed()
    }

    @Test
    fun `colours and sizes are chosen, and a size that is not made cannot be`() {
        show()
        rule.onNodeWithText("Grey").performClick()
        rule.onNodeWithText("M (out of stock)").performScrollTo().performClick()
        rule.onNodeWithText("L (not made)").assertIsNotEnabled()
        assertEquals(listOf("finish" to "Grey", "size" to "M"), chosen)
    }

    @Test
    fun `a size lost with another colour is told`() {
        show(bikeState().copy(moved = Moved(picked = "Grey", lost = "S", now = "M")))
        rule.onNodeWithText("Grey is not made in S. M is chosen.").performScrollTo().assertIsDisplayed()
    }

    @Test
    fun `back and buy reach their actions`() {
        show()
        rule.onNodeWithContentDescription("Back").performClick()
        rule.onNodeWithText("Buy on the website").performScrollTo().performClick()
        assertEquals(listOf("back", "buy"), done)
    }

    @Test
    fun `stores that did not answer are asked again`() {
        show(bikeState().copy(nearby = Load.Failed(LoadError.SERVER)))
        rule.onNodeWithText("Stock by store could not be loaded.").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Try again").performClick()
        assertEquals(listOf("nearby"), done)
    }

    @Test
    fun `every specification is one tap away`() {
        show()
        rule.onNodeWithText("Frame").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Weight").assertDoesNotExist()
        rule.onNodeWithText("Every specification from the maker (4)").performScrollTo().performClick()
        rule.onNodeWithText("13.2").performScrollTo().assertIsDisplayed()
    }

    @Test
    fun `a bike that is gone says so without a retry`() {
        show(BikeState(bike = Load.Failed(LoadError.MISSING)))
        rule.onNodeWithText("This bike is no longer in the shop.").assertIsDisplayed()
        rule.onNodeWithText("Try again").assertDoesNotExist()
        assertTrue(done.isEmpty())
    }
}
