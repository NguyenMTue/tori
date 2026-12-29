package vn.tori.shop

import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import vn.tori.shop.feature.assistant.AssistantState
import vn.tori.shop.feature.assistant.AssistantViewModel
import vn.tori.shop.feature.assistant.ProposalOutcome
import vn.tori.shop.feature.assistant.RatingChoice
import vn.tori.shop.feature.assistant.TurnState

class AssistantTest {
    @get:Rule
    val shop = FakeShop()

    private fun sse(vararg frames: Pair<String, String>): String =
        frames.joinToString("") { (event, data) -> "event: $event\ndata: $data\n\n" }

    private fun AssistantViewModel.settled(): AssistantState = state.await { !it.busy && it.turns.isNotEmpty() }

    @Test
    fun `streams status, text, cards, proposal, and done and remembers recent products`() {
        shop.answers["POST /api/chat/stream"] = {
            shop.reply(
                sse(
                    "status" to """{"stage":"reading","tool":"search_products"}""",
                    "text" to "\"Trek FX 2 Gen 4 có giá 19.900.000 ₫.\"",
                    "text" to "\"Xe hiện còn hàng.\"",
                    "cards" to """{"items":[{"slug":"trek-fx-2-gen-4","kind":"bike","category":"city","name":"Trek FX 2 Gen 4","poster_path":"/p.webp","from_price_vnd":19900000,"available":4}],"comparison":false}""",
                    "proposal" to """{"id":"p1","sku":"FX2-M-BLK","slug":"trek-fx-2-gen-4","name":"Trek FX 2 Gen 4","options":{"size":"M"},"unit_vnd":19900000,"quantity":1,"previous_quantity":0,"expires_at":"2026-12-30T00:00:00Z"}""",
                    "done" to """{"mode":"model","product_ids":["trek-fx-2-gen-4"],"sources":["Cửa hàng"],"turn_id":"t1"}""",
                ),
                200,
                "text/event-stream",
            )
        }
        shop.answers["POST /api/chat/proposals/p1/confirm"] = { shop.reply("""{"revision":2}""") }
        shop.answers["POST /api/chat/turns/t1/rating"] = { shop.reply(code = 204) }
        shop.answers["DELETE /api/chat/history"] = { shop.reply(code = 204) }

        val model = AssistantViewModel(shop.api(), shop.assistant())
        model.send("Xe đi làm dưới 20 triệu", "vi", viewing = "giant-escape-disc-2")
        val state = model.settled()
        val turn = state.turns.single()
        assertEquals(TurnState.DONE, turn.state)
        assertEquals("Trek FX 2 Gen 4 có giá 19.900.000 ₫. Xe hiện còn hàng.", turn.text)
        assertEquals(listOf("trek-fx-2-gen-4"), turn.cards.map { it.slug })
        assertEquals("FX2-M-BLK", turn.proposal?.sku)
        assertEquals("t1", turn.turnId)
        assertEquals(listOf("trek-fx-2-gen-4"), state.recentProducts)

        var cartRefreshed = false
        model.confirmProposal(turn.key, "p1") { cartRefreshed = true }
        val confirmed = model.state.await { it.confirmingKey == null && it.turns.single().proposalOutcome == ProposalOutcome.ADDED }
        assertTrue(cartRefreshed)
        assertNull(confirmed.turns.single().proposal)

        model.rate(turn.key, true)
        val rated = model.state.await { it.turns.single().rating == RatingChoice.HELPFUL }
        assertEquals(RatingChoice.HELPFUL, rated.turns.single().rating)

        model.send("Cỡ nào hợp?", "vi")
        model.state.await { !it.busy && it.turns.size == 2 }
        assertTrue(shop.asked.last().contains("\"product_ids\":[\"trek-fx-2-gen-4\"]"))

        model.reset()
        assertTrue(model.state.value.turns.isEmpty())
        runBlocking {
            withTimeout(5_000) {
                while ("DELETE /api/chat/history" !in shop.asked) delay(10)
            }
        }
    }

    @Test
    fun `handles fallback notice, handover, rate limit, and bot paused`() {
        shop.answers["POST /api/chat/stream"] = {
            shop.reply(
                sse(
                    "notice" to """{"code":"no_model"}""",
                    "text" to "\"Trả lời trong 7 ngày.\"",
                    "done" to """{"mode":"fallback","product_ids":[],"sources":["Chính sách đổi trả"],"turn_id":"t2"}""",
                ),
                200,
                "text/event-stream",
            )
        }
        val model = AssistantViewModel(shop.api(), shop.assistant())
        model.send("Đổi trả thế nào?", "vi")
        val fallback = model.settled().turns.single()
        assertEquals(TurnState.DONE, fallback.state)
        assertEquals("no_model", fallback.noticeCode)
        assertNull(fallback.turnId)
        assertEquals("Trả lời trong 7 ngày.", fallback.text)

        shop.answers["POST /api/chat/stream"] = { shop.reply("""{"detail":"bot_paused"}""", 409) }
        model.send("Cần gặp nhân viên", "vi")
        val paused = model.state.await { !it.busy && it.turns.size == 2 }.turns.last()
        assertEquals(TurnState.FAILED, paused.state)
        assertEquals("bot_paused", paused.noticeCode)

        shop.answers["POST /api/chat/stream"] = { shop.reply("{}", 429) }
        model.send("Hỏi thêm", "vi")
        val limited = model.state.await { !it.busy && it.turns.size == 3 }.turns.last()
        assertEquals(TurnState.FAILED, limited.state)
        assertEquals("too_many", limited.noticeCode)
    }
}
