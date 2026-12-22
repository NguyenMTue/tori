package vn.tori.shop

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import kotlinx.coroutines.withTimeout
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import vn.tori.shop.data.api.pictureUrl
import vn.tori.shop.data.api.toriApi
import vn.tori.shop.feature.catalogue.CatalogueState
import vn.tori.shop.feature.catalogue.CatalogueViewModel
import vn.tori.shop.feature.catalogue.LoadError

@OptIn(ExperimentalCoroutinesApi::class)
class CatalogueViewModelTest {
    private val server = MockWebServer()

    @Before
    fun start() {
        Dispatchers.setMain(Dispatchers.Unconfined)
        server.start()
    }

    @After
    fun stop() {
        server.close()
        Dispatchers.resetMain()
    }

    private fun result(model: CatalogueViewModel = CatalogueViewModel(toriApi(server.url("/").toString()))) =
        runBlocking {
            model.show("vi")
            withTimeout(5_000) { model.state.first { it != CatalogueState.Loading } }
        }

    private fun answer(code: Int, body: String) =
        server.enqueue(MockResponse.Builder().code(code).body(body).build())

    @Test
    fun `reads the backend's list and asks in the shown language`() {
        answer(
            200,
            """[{"kind":"bike","slug":"city-1","category":"city","name":"Xe phố","demo":false,"revision":1,
                "poster_path":null,"from_price_vnd":12500000,"from_price_usd_minor":null,"usd_rate":null,"available":2}]""",
        )
        val bike = (result() as CatalogueState.Content).bikes.single()
        assertEquals("Xe phố", bike.name)
        assertEquals(12_500_000L, bike.fromPriceVnd)
        assertEquals("/api/bikes?locale=vi&limit=100", server.takeRequest().target)
    }

    @Test
    fun `too many requests, a broken answer and no connection are told apart`() {
        answer(429, "{}")
        assertEquals(CatalogueState.Error(LoadError.BUSY), result())
        answer(200, """{"not":"a list"}""")
        assertEquals(CatalogueState.Error(LoadError.SERVER), result())
        val unreachable = CatalogueViewModel(toriApi(server.url("/").toString()))
        server.close()
        assertEquals(CatalogueState.Error(LoadError.OFFLINE), result(unreachable))
    }

    @Test
    fun `the same language is loaded once, another one again`() {
        repeat(2) { answer(200, "[]") }
        val model = CatalogueViewModel(toriApi(server.url("/").toString()))
        result(model)
        result(model)
        assertEquals(1, server.requestCount)
        model.show("en")
        assertEquals("/api/bikes?locale=vi&limit=100", server.takeRequest().target)
        assertEquals("/api/bikes?locale=en&limit=100", server.takeRequest().target)
    }

    @Test
    fun `pictures come from the shop or from a maker's site`() {
        assertEquals("http://10.0.2.2:5173/pilot/city.webp", pictureUrl("http://10.0.2.2:5173", "/pilot/city.webp"))
        assertEquals("https://maker.example/a.jpg?c=1", pictureUrl("http://10.0.2.2:5173", "https://maker.example/a.jpg?c=1"))
    }
}
