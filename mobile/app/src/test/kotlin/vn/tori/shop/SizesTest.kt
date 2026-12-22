package vn.tori.shop

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import vn.tori.shop.data.SizeFilter
import vn.tori.shop.data.filterSizes
import vn.tori.shop.data.isRealSize
import vn.tori.shop.data.sizeRange
import vn.tori.shop.data.sortSizes

class SizesTest {
    @Test
    fun `sizes are sorted from small to large`() {
        assertEquals(listOf("XS", "S", "M/L", "XL"), sortSizes(listOf("XL", "S", "XS", "M/L")))
        assertEquals(listOf("48", "52", "56cm"), sortSizes(listOf("56cm", "48", "52")))
        assertEquals(listOf("Low handlebar", "Mid", "High"), sortSizes(listOf("High", "Low handlebar", "Mid")))
        assertEquals(listOf("Red", "Blue"), sortSizes(listOf("Red", "Blue")))
    }

    @Test
    fun `filter buttons join spellings and leave out one-size marks`() {
        assertEquals(
            listOf(SizeFilter("S", listOf("Small", "S")), SizeFilter("52", listOf("52")), SizeFilter("Thấp", listOf("Low"))),
            filterSizes(listOf("Low", "52", "Small", "OSFM", "S", "52"), vi = true),
        )
    }

    @Test
    fun `the range reads like the web`() {
        assertEquals("Cỡ S đến XL", sizeRange(listOf("XL", "S", "M"), true))
        assertEquals("Size 52", sizeRange(listOf("52"), false))
        assertEquals("Một cỡ", sizeRange(listOf("OSFM"), true))
        assertEquals("Handlebar: Low, High", sizeRange(listOf("High", "Low"), false))
        assertEquals("2 cỡ", sizeRange(listOf("Red", "Blue"), true))
        assertTrue(isRealSize("Mid handlebar"))
        assertFalse(isRealSize("Unisize"))
    }
}
