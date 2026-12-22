package vn.tori.shop.data

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import vn.tori.shop.data.api.BikeDetail
import vn.tori.shop.data.api.Variant

// The rules of frontend/src/variant-choices.ts and media.tsx; change both together.

/** One thing the buyer chooses: the colour, the size, or an option only this maker has. */
data class Question(val key: String, val values: List<String>)

private val width = Regex("""^\d+\s*mm$""")

/** The options a buyer chooses one after the other: the colour first, the size last. */
fun questions(variants: List<Variant>): List<Question> = variants
    .flatMap { it.options.keys }.distinct()
    .sortedBy { if (it == "finish") 0 else if (it == "size") 2 else 1 }
    .map { key ->
        val values = variants.mapNotNull { it.options[key] }.filter { it.isNotEmpty() && it != "standard" }.distinct()
        Question(key, if (key == "size") sortSizes(values) else values)
    }
    .filter { it.values.isNotEmpty() }

/** The variant with this value and everything else as chosen now; null when the shop has no such pair. */
fun pairedVariant(variants: List<Variant>, current: Variant, key: String, value: String): Variant? =
    (current.options + (key to value)).let { wanted -> variants.find { it.options == wanted } }

/** The variant to show after choosing this value: the same pair when it exists, or else one that can be bought. */
fun chooseVariant(variants: List<Variant>, current: Variant, key: String, value: String): Variant {
    val having = variants.filter { it.options[key] == value }
    return pairedVariant(variants, current, key, value) ?: having.find { it.purchasable } ?: having.firstOrNull() ?: current
}

/** What a visitor sees first: something in stock, in a colour that has a photo. */
fun firstVariant(bike: BikeDetail): Variant? {
    val inStock = bike.variants.filter { it.available > 0 }
    val pictured = makerPhotos(bike).mapNotNull { it.colour }
    return inStock.find { it.options["finish"] in pictured } ?: inStock.firstOrNull() ?: bike.variants.firstOrNull()
}

fun questionName(question: Question, vi: Boolean) = when {
    question.key == "size" && question.values.any(::isHandlebar) -> if (vi) "Tay lái" else "Handlebar"
    question.key == "size" -> if (vi) "Cỡ" else "Size"
    question.key == "finish" && question.values.all(width::matches) -> if (vi) "Bề rộng" else "Width"
    question.key == "finish" -> if (vi) "Màu" else "Colour"
    else -> question.key
}

data class Photo(val url: String, val colour: String?)

/** Our own photos of this colour, or else the maker's with the chosen colour first. */
fun photos(bike: BikeDetail, variant: Variant?): List<Photo> {
    variant?.media?.let { media -> return (listOf(media.posterPath) + media.anglePaths).map { Photo(it, null) } }
    val finish = variant?.options?.get("finish")
    return makerPhotos(bike).sortedBy { it.colour == null || it.colour != finish }.distinctBy { photoName(it.url) }
}

private fun makerPhotos(bike: BikeDetail) = (bike.provenance["photos"] as? JsonArray).orEmpty().mapNotNull { item ->
    val photo = item as? JsonObject
    val url = photo.text("url")?.takeIf { it.startsWith("https://") } ?: return@mapNotNull null
    Photo(url.replace(".386.513.", ".1280.1280."), photo.text("color"))
}

fun isConverted(bike: BikeDetail) =
    ((bike.provenance["price"] as? JsonObject)?.get("converted") as? JsonPrimitive)?.booleanOrNull == true

private fun JsonObject?.text(key: String) = (this?.get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content

/** The name of a photo without its size and upload marks: the catalogue lists one photo in several sizes. */
private fun photoName(url: String) = url.substringBefore('?').substringAfterLast('/')
    .replaceFirst(Regex("""_(master|grande)(?=\.)"""), "")
    .replace(Regex("""_[0-9a-f]{32}"""), "")
    .replaceFirst(Regex("""__\d+\.\d+[\d.]*(?=\.jpg)"""), "")
