package vn.tori.shop

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.descriptors.StructureKind
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.serializer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import retrofit2.http.GET
import retrofit2.http.Query
import vn.tori.shop.data.api.ToriApi
import java.lang.reflect.ParameterizedType
import java.lang.reflect.WildcardType

/**
 * Compares the app's API classes with openapi.json, the copy that backend/tests/test_mobile_contract.py
 * keeps equal to the real API. A renamed field fails there first, then here.
 */
@OptIn(ExperimentalSerializationApi::class)
class ContractTest {
    // Sent by the next web release (branch look-shop). Remove a name once openapi.json has it.
    private val coming = setOf("BikeCard.price_converted", "BikeCard.sizes", "/api/bikes?store")

    private val contract = Json.parseToJsonElement(
        checkNotNull(javaClass.getResource("/openapi.json")).readText(),
    ).jsonObject
    private val problems = mutableListOf<String>()

    @Test
    fun `every call and every field the app uses is in the API`() {
        val calls = ToriApi::class.java.declaredMethods.filter { it.isAnnotationPresent(GET::class.java) }
        assertTrue(calls.isNotEmpty())
        calls.forEach { call ->
            val path = "/" + call.getAnnotation(GET::class.java)!!.value
            val answer = contract["answers"]!!.jsonObject[path] ?: return@forEach problems.plusAssign("$path is not in openapi.json")

            val known = contract["parameters"]!!.jsonObject[path]!!.jsonObject
            val sent = call.parameterAnnotations.flatMap { it.toList() }.filterIsInstance<Query>().map { it.value }
            sent.filter { it !in known && "$path?$it" !in coming }.forEach { problems += "$path has no parameter $it" }
            known.filter { (name, required) -> required.jsonPrimitive.content == "true" && name !in sent && "{$name}" !in path }
                .forEach { problems += "$path needs ${it.key}" }

            // The last parameter of a suspend function is Continuation<in Answer>.
            val continuation = call.genericParameterTypes.last() as ParameterizedType
            val type = (continuation.actualTypeArguments[0] as WildcardType).lowerBounds[0]
            compare(path, serializer(type).descriptor, answer.jsonObject)
        }
        assertEquals("", problems.joinToString("\n"))
    }

    private fun compare(place: String, app: SerialDescriptor, api: JsonObject) {
        val choices = (api["anyOf"] as? JsonArray)?.map { it.jsonObject } ?: listOf(api)
        val (nulls, kinds) = choices.partition { it["type"]?.jsonPrimitive?.content == "null" }
        if (nulls.isNotEmpty() && !app.isNullable) problems += "$place can be null"
        val kind = kinds.single()

        val name = kind["\$ref"]?.jsonPrimitive?.content?.substringAfterLast('/')
        if (name != null) {
            if (app.kind != StructureKind.CLASS) problems += "$place is an object"
            else compareFields(name, app, contract["schemas"]!!.jsonObject[name]!!.jsonObject)
            return
        }
        val fits = when (val type = kind["type"]!!.jsonPrimitive.content) {
            "string" -> app.kind == PrimitiveKind.STRING
            "integer" -> app.kind == PrimitiveKind.INT || app.kind == PrimitiveKind.LONG
            "boolean" -> app.kind == PrimitiveKind.BOOLEAN
            "array" -> app.kind == StructureKind.LIST
            "object" -> app.kind == StructureKind.MAP
            else -> error("$place: teach this test the type $type")
        }
        if (!fits) problems += "$place is ${kind["type"]}, the app reads ${app.kind}"
        else if (app.kind == StructureKind.LIST) compare("$place[]", app.getElementDescriptor(0), kind["items"]!!.jsonObject)
    }

    private fun compareFields(name: String, app: SerialDescriptor, schema: JsonObject) {
        val required = schema["required"]?.jsonArray.orEmpty().map { it.jsonPrimitive.content }
        for (index in 0 until app.elementsCount) {
            val field = app.getElementName(index)
            val place = "$name.$field"
            val property = schema["properties"]!!.jsonObject[field]
            if (property == null) {
                if (place !in coming || !app.isElementOptional(index)) problems += "$place is not in the API"
                continue
            }
            if (field !in required && !app.isElementOptional(index)) problems += "$place may be left out"
            compare(place, app.getElementDescriptor(index), property.jsonObject)
        }
    }
}
