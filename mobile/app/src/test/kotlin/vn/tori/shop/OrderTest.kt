package vn.tori.shop

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Rule
import org.junit.Test
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.data.api.data
import vn.tori.shop.feature.account.OrderState
import vn.tori.shop.feature.account.OrderViewModel

class OrderTest {
    @get:Rule
    val shop = FakeShop()

    private fun orderJson() = """{"id":"o1","state":"kept","cancelled":false,"placed_at":null,"currency":"VND","total_minor":5,"fee_minor":0,
        "cash":null,"pickup_store_id":null,"appointment":null,"can_book":false,"lines":[],"units":[],"shipments":[],"workshop":[],
        "refunds":[],"aftercare":{},"revision":4}"""

    private fun loaded(): OrderViewModel {
        shop.answers["GET /api/orders/o1"] = { shop.reply(orderJson()) }
        return OrderViewModel(shop.api(), "o1").apply { refresh(); settled() }
    }

    private fun OrderViewModel.settled(): OrderState = state.await { !it.refreshing && it.order !is Load.Loading }

    @Test
    fun `an order stays on the page when the connection is lost`() {
        val model = loaded()
        assertNotNull(model.state.value.order.data)
        shop.close()
        model.refresh()
        val state = model.settled()
        assertNotNull(state.order.data)
        assertEquals(LoadError.OFFLINE, state.problem)
    }

    @Test
    fun `an order that is no longer this customer's leaves the page`() {
        val model = loaded()
        shop.answers["GET /api/orders/o1"] = { shop.reply("""{"detail":{"code":"order_not_found"}}""", 404) }
        model.refresh()
        assertEquals(LoadError.MISSING, (model.settled().order as Load.Failed).error)
    }
}
