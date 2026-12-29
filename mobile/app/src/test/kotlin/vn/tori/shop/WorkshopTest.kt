package vn.tori.shop

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import vn.tori.shop.data.Visits
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.data.api.data
import vn.tori.shop.feature.cart.CartViewModel
import vn.tori.shop.feature.workshop.WorkshopState
import vn.tori.shop.feature.workshop.WorkshopViewModel
import vn.tori.shop.feature.workshop.unsafeToRide
import java.time.LocalDate

class WorkshopTest {
    @get:Rule
    val shop = FakeShop()

    private val visits = Visits({ null }, {}, {})
    private val time = "2099-01-02T03:00:00Z"

    private fun setupShop() {
        shop.answers["GET /api/services"] = {
            shop.reply(
                """{
                    "services":[
                        {"code":"quick-check","name_vi":"Kiểm tra nhanh","name_en":"Quick check","minutes":30,"price_vnd":150000,"assessment":false,"active":true,"revision":1},
                        {"code":"repair-assessment","name_vi":"Đánh giá sửa chữa","name_en":"Repair assessment","minutes":30,"price_vnd":0,"assessment":true,"active":true,"revision":2},
                        {"code":"fit-basics","name_vi":"Chỉnh tư thế","name_en":"Fit basics","minutes":45,"price_vnd":300000,"assessment":false,"active":true,"revision":1}
                    ],
                    "stores":[
                        {"id":1,"name_vi":"Thành phố Hồ Chí Minh","name_en":"Ho Chi Minh City"},
                        {"id":2,"name_vi":"Hà Nội","name_en":"Hanoi"}
                    ],
                    "usd_rate":null
                }""",
            )
        }
        shop.answers["GET /api/workshop/availability"] = {
            shop.reply("""{"service_revision":4,"starts_at":["$time"]}""")
        }
        shop.answers["POST /api/bookings/assessment-session"] = { shop.reply(code = 204) }
        shop.answers["POST /api/bookings/assessments"] = {
            shop.reply(
                """{"id":"a1","service_code":"repair-assessment","name_en":"Repair assessment","name_vi":"Đánh giá sửa chữa",
                    "store_name_en":"Ho Chi Minh City","store_name_vi":"Thành phố Hồ Chí Minh","starts_at":"$time","state":"booked"}""",
                201,
            )
        }
        shop.answers["POST /api/workshop/suggestion"] = {
            shop.reply("""{"service":"fit-basics","answered":true}""")
        }
    }

    private fun WorkshopViewModel.settled(): WorkshopState =
        state.await { !it.busy && !it.suggestionBusy && it.catalogue !is Load.Loading && (it.selectedService == null || it.times !is Load.Loading) }

    private fun keys() = shop.requests.filter { it.target == "/api/bookings/assessments" }.map { it.headers["Idempotency-Key"] }

    @Test
    fun `loads services and stores, selects assessment first, and advances to first free day`() {
        setupShop()
        shop.answers["GET /api/workshop/availability"] = {
            val day = shop.requests.last().target.substringAfter("day=").substringBefore('&')
            shop.reply("""{"service_revision":4,"starts_at":[${if (day == "2099-01-03") "\"$time\"" else ""}]}""")
        }
        val model = WorkshopViewModel(shop.api(), visits, LocalDate.of(2099, 1, 1))
        val state = model.settled()
        assertEquals("repair-assessment", state.selectedService?.code)
        assertEquals(1, state.selectedStoreId)
        assertEquals(LocalDate.of(2099, 1, 3), state.day)
        assertEquals(listOf(time), state.times.data?.startsAt)
    }

    @Test
    fun `books repair assessment idempotently and stores visit on phone`() {
        setupShop()
        val model = WorkshopViewModel(shop.api(), visits, LocalDate.of(2099, 1, 1))
        model.settled()
        model.chooseTime(time)
        shop.answers["POST /api/bookings/assessments"] = { shop.reply("oops", 502) }
        model.bookAssessment("0901234567")
        assertEquals(LoadError.SERVER, model.settled().problem?.error)

        setupShop()
        model.bookAssessment("0901234567")
        val done = model.settled()
        assertEquals("a1", done.booked?.id)
        assertEquals(1, visits.all.value.size)
        assertEquals(2, keys().size)
        assertEquals(keys()[0], keys()[1])

        model.bookAssessment("other@example.test")
        model.settled()
        assertEquals(3, keys().size)
        assertNotEquals(keys()[1], keys()[2])
    }

    @Test
    fun `adds paid workshop service to cart`() {
        setupShop()
        shop.answers["GET /api/cart"] = {
            shop.reply("""{"checkout_id":"c1","revision":1,"lines":[],"services":[]}""")
        }
        shop.answers["POST /api/cart/services"] = {
            shop.reply("""{"checkout_id":"c1","revision":2,"lines":[],"services":[{"id":"s1","service":"quick-check","starts_at":"$time"}]}""", 201)
        }
        val cart = CartViewModel(shop.api())
        val model = WorkshopViewModel(shop.api(), visits, LocalDate.of(2099, 1, 1))
        model.settled()
        model.chooseServiceByCode("quick-check")
        model.settled()
        model.chooseTime(time)
        model.addPaidService(cart)
        val cartState = cart.state.await { !it.busy && it.cart?.services?.isNotEmpty() == true }
        assertEquals("quick-check", cartState.cart?.services?.single()?.service)
        assertTrue(model.state.await { it.addedToCart }.addedToCart)
        assertTrue(shop.asked.any { it == """POST /api/cart/services {"checkout_id":"c1","revision":1,"service":"quick-check","store_id":1,"starts_at":"$time"}""" })
    }

    @Test
    fun `detects unsafe brake, fork, and frame faults and skips AI call`() {
        assertTrue(unsafeToRide("Phanh trước không ăn"))
        assertTrue(unsafeToRide("Phuộc bị kêu và nứt khung"))
        assertTrue(unsafeToRide("Front brake rotor rubs and fork is loose"))
        assertTrue(unsafeToRide("Tay lái bị lỏng"))
        assertFalse(unsafeToRide("Yên cao quá cần chỉnh lại"))
        assertFalse(unsafeToRide("Phanh vẫn tốt, chỉ muốn vệ sinh khung xe"))
        assertFalse(unsafeToRide("Lên lịch kiểm tra 3 tháng nay rồi"))

        setupShop()
        val model = WorkshopViewModel(shop.api(), visits, LocalDate.of(2099, 1, 1))
        model.settled()
        shop.asked.clear()
        model.updateFaultWords("Phanh không ăn")
        model.suggestService()
        assertFalse(model.state.value.suggestionBusy)
        assertTrue(shop.asked.isEmpty())

        model.updateFaultWords("Yên cao quá, đau lưng")
        model.suggestService()
        val suggested = model.settled()
        assertEquals("fit-basics", suggested.suggestedCode)
        assertEquals(true, suggested.suggestionReplied)
        assertNull(suggested.problem)
    }
}
