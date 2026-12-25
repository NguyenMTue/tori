package vn.tori.shop

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isHeading
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import vn.tori.shop.data.api.AccountOrder
import vn.tori.shop.data.api.Cash
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.data.api.Pickup
import vn.tori.shop.data.api.Profile
import vn.tori.shop.feature.account.AccountScreen
import vn.tori.shop.feature.account.AccountState
import vn.tori.shop.feature.account.OrderScreen
import vn.tori.shop.feature.account.OrderState
import vn.tori.shop.ui.theme.ToriTheme

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = PHONE)
class AccountScreenTest {
    @get:Rule
    val rule = screenRule()

    private val done = mutableListOf<String>()
    private val customer = Load.Ready(Profile("an@example.test", "customer"))

    private fun show(state: AccountState) = rule.setContent {
        ToriTheme {
            AccountScreen(
                state,
                onRefresh = { done += "refresh" },
                onSignIn = { email, password -> done += "$email/$password" },
                onSignOut = { done += "out" },
                onOpenOrder = { done += "order $it" },
                onOpenWeb = { done += it },
            )
        }
    }

    private fun show(state: OrderState) = rule.setContent {
        ToriTheme { OrderScreen(state, { done += "back" }, { done += "refresh" }, { done += "page" }, { done += "pay" }, { done += "sign in" }) }
    }

    @Test
    fun `sign-in needs both fields and trims the address`() {
        show(AccountState(Load.Ready(null)))
        val button = rule.onNode(hasText("Sign in") and hasClickAction())
        button.assertIsNotEnabled()
        rule.onNodeWithText("Email address").performTextInput(" an@example.test ")
        rule.onNodeWithText("Password").performTextInput("a long password")
        button.performScrollTo().performClick()
        rule.onNodeWithText("Create an account on the website").performScrollTo().performClick()
        assertEquals(listOf("an@example.test/a long password", "account/signup"), done)
    }

    @Test
    fun `a wrong password says so`() {
        show(AccountState(Load.Ready(null), error = LoadError.SIGN_IN))
        rule.onNodeWithText("The email address or password is not right.").performScrollTo().assertIsDisplayed()
    }

    @Test
    fun `own orders are listed with their state`() {
        val orders = listOf(
            AccountOrder("o1", "kept", false, "VND", 500_000),
            AccountOrder("o2", "kept", true, "USD", 1250),
            AccountOrder("o3", "pending", false, "VND", 1),
        )
        show(AccountState(customer, Load.Ready(orders)))
        rule.onNodeWithText("Confirmed").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Payment pending").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("$12.50").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Cancelled").performScrollTo().performClick()
        rule.onNodeWithText("Sign out").performScrollTo().performClick()
        assertEquals(listOf("order o2", "out"), done)
    }

    @Test
    fun `orders that did not load are asked for again`() {
        show(AccountState(customer, Load.Failed(LoadError.OFFLINE)))
        rule.onNodeWithText("Try again").performClick()
        assertEquals(listOf("refresh"), done)
    }

    @Test
    fun `an order shows its goods without the swapped one, its parcel and its refund`() {
        show(orderState)
        rule.onNodeWithText("Confirmed").assertIsDisplayed()
        // 18:30 UTC is already the next day in the shop.
        rule.onNodeWithText("Ordered on 25/12/2026").assertIsDisplayed()
        rule.onNodeWithText("1 × Sample Bottle · Clear").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Shipped · expected 28/12/2026 · tracking T-1").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Refund due, not yet refunded", substring = true).performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Refresh status").performScrollTo().performClick()
        assertEquals(listOf("refresh"), done)
    }

    @Test
    fun `an unpaid order leads back to the payment page`() {
        show(OrderState(Load.Ready(order.copy(state = "pending"))))
        rule.onNodeWithText("Resume card payment").performClick()
        assertEquals(listOf("pay"), done)
    }

    @Test
    fun `a pickup shows the store, its time by the shop's clock and the cash to bring`() {
        val pickup = order.copy(
            cash = Cash("cash_pickup", "cash_due", 13_330_000), pickupStoreId = 2, shipments = emptyList(),
            appointment = Pickup("booked", "2026-12-28T03:00:00Z", ready = true),
        )
        show(OrderState(Load.Ready(pickup), stores[1]))
        rule.onNodeWithText("in cash when you receive the order.", substring = true).assertIsDisplayed()
        rule.onNodeWithText("Hanoi").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Ready to collect").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Mon 28/12, 10:00").performScrollTo().assertIsDisplayed()
    }

    @Test
    fun `an order that is not this customer's has no retry`() {
        show(OrderState(Load.Failed(LoadError.MISSING)))
        rule.onNodeWithText("Could not find this order in your account.").assertIsDisplayed()
        rule.onNodeWithText("Try again").assertDoesNotExist()
    }

    @Test
    fun `an order page whose session has ended leads to the sign-in`() {
        show(OrderState(Load.Failed(LoadError.SIGN_IN)))
        rule.onNode(hasText("Sign in") and hasClickAction()).performClick()
        assertEquals(listOf("sign in"), done)
    }

    @Test
    fun `an older answer says that the connection is lost`() {
        show(orderState.copy(problem = LoadError.OFFLINE))
        rule.onNodeWithText("No connection. Check your network and try again.").assertIsDisplayed()
        rule.onNodeWithText("Confirmed").assertIsDisplayed()
    }

    @Test
    fun `TalkBack can jump to the title of a page`() {
        show(AccountState(customer, Load.Ready(emptyList())))
        rule.onNode(hasText("Account") and isHeading()).assertIsDisplayed()
    }
}
