package vn.tori.shop.feature.catalogue

import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import vn.tori.shop.R

private val names = mapOf(
    "road" to R.string.category_road,
    "city" to R.string.category_city,
    "mtb" to R.string.category_mtb,
    "gravel" to R.string.category_gravel,
    "e-bike" to R.string.category_ebike,
    "kids" to R.string.category_kids,
    "folding" to R.string.category_folding,
)

@Composable
fun categoryName(category: String) = names[category]?.let { stringResource(it) } ?: category
