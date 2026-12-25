package vn.tori.shop.feature.account

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import vn.tori.shop.R
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.data.api.OrderDetail
import vn.tori.shop.data.api.Store
import vn.tori.shop.data.optionText
import vn.tori.shop.ui.common.BackButton
import vn.tori.shop.ui.common.Centred
import vn.tori.shop.ui.common.ErrorWithRetry
import vn.tori.shop.ui.common.Loading
import vn.tori.shop.ui.common.formatMoney
import vn.tori.shop.ui.common.isVietnamese
import vn.tori.shop.ui.common.PageTitle
import vn.tori.shop.ui.common.pageBar
import vn.tori.shop.ui.common.shopDay
import vn.tori.shop.ui.common.shopTime

/** What was ordered and where it is now. Changing it, and paying, is the shop's own page. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OrderScreen(state: OrderState, onBack: () -> Unit, onRefresh: () -> Unit, onOpenPage: () -> Unit, onPay: () -> Unit, onSignIn: () -> Unit) {
    Scaffold(
        topBar = {
            TopAppBar(title = { PageTitle(stringResource(R.string.order)) }, navigationIcon = { BackButton(onBack) }, colors = pageBar())
        },
    ) { padding ->
        when (val order = state.order) {
            Load.Loading -> Centred(Modifier.padding(padding)) { Loading() }
            is Load.Failed -> if (order.error == LoadError.SIGN_IN) {
                Centred(Modifier.padding(padding)) {
                    Problem(R.string.error_sign_in)
                    Button(onSignIn) { Text(stringResource(R.string.sign_in)) }
                }
            } else {
                ErrorWithRetry(order.error, onRefresh, Modifier.padding(padding), R.string.order_missing)
            }
            is Load.Ready -> Column(
                Modifier.padding(top = padding.calculateTopPadding()).verticalScroll(rememberScrollState()).padding(24.dp).navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                state.problem?.let { Problem(it) }
                Head(order.data, onPay)
                Goods(order.data)
                Progress(order.data, state.pickupStore)
                OutlinedButton(onRefresh, enabled = !state.refreshing) { Text(stringResource(R.string.order_refresh)) }
                OutlinedButton(onOpenPage) { Text(stringResource(R.string.order_web)) }
            }
        }
    }
}

@Composable
private fun Head(order: OrderDetail, onPay: () -> Unit) {
    val vi = isVietnamese()
    fun money(amount: Long) = formatMoney(amount, order.currency, vi)
    Text(
        orderState(order.state, order.cancelled),
        Modifier.semantics { heading(); liveRegion = LiveRegionMode.Polite },
        style = MaterialTheme.typography.headlineSmall,
    )
    if (order.state == "pending" && !order.cancelled) {
        Text(stringResource(R.string.order_pending_note))
        if (order.totalMinor > 0) Button(onPay) { Text(stringResource(R.string.order_pay)) }
    }
    order.cash?.takeIf { it.state == "cash_due" }?.let { Text(stringResource(R.string.order_cash, money(it.amountMinor))) }
    Column {
        Text(stringResource(R.string.order_id, order.id))
        order.placedAt?.let { Text(stringResource(R.string.order_placed, shopDay(it, vi))) }
        if (order.feeMinor > 0) Text(stringResource(R.string.order_fee, money(order.feeMinor)))
        Text(stringResource(R.string.order_total, money(order.totalMinor)), style = MaterialTheme.typography.titleMedium)
    }
}

@Composable
private fun Goods(order: OrderDetail) {
    val vi = isVietnamese()
    // A swapped item stays on its line in the records; the customer has the new one.
    val swapped = order.aftercare.claims.filter { it.status == "exchanged" }.map { it.unitId }.toSet()
    Section(
        R.string.order_goods,
        order.lines.mapNotNull { line ->
            val quantity = line.quantity - order.units.count { it.lineId == line.id && it.id in swapped }
            if (quantity < 1) null else "$quantity × " + listOf(line.name, optionText(line.options, vi)).filter(String::isNotEmpty).joinToString(" · ")
        },
    )
}

@Composable
private fun Progress(order: OrderDetail, pickupStore: Store?) {
    val vi = isVietnamese()
    Section(
        R.string.delivery,
        order.shipments.map { parcel ->
            listOfNotNull(
                stateText(parcel.status),
                stringResource(R.string.shipment_promised, shopDay(parcel.promisedOn, vi)).takeIf { parcel.status in setOf("preparing", "allocated", "shipped") },
                parcel.tracking?.let { stringResource(R.string.shipment_tracking, it) },
            ).joinToString(" · ")
        },
    )
    if (order.appointment != null || order.canBook || order.pickupStoreId != null) {
        val visit = order.appointment
        Section(
            R.string.pickup,
            listOfNotNull(
                pickupStore?.name(vi),
                visit?.let { stateText(if (it.ready) "ready" else it.state) },
                visit?.startsAt?.takeIf { visit.state !in setOf("collected", "released") }?.let { shopTime(it, vi) },
                if (order.canBook) stringResource(R.string.order_can_book) else null,
            ),
        )
    }
    Section(R.string.workshop, order.workshop.map { "${it.name} · ${shopTime(it.startsAt, vi)} · ${stateText(it.state)}" })
    Section(R.string.refunds, order.refunds.map { "${formatMoney(it.amountMinor, order.currency, vi)} · ${refundText(it.status)}" })
}

@Composable
private fun Section(title: Int, rows: List<String>) {
    if (rows.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(stringResource(title), Modifier.semantics { heading() }, style = MaterialTheme.typography.titleMedium)
        rows.forEach { Text(it) }
    }
}

/** The words of frontend/src/customer-order.tsx; a state this version does not know is shown as it came. */
@Composable
private fun stateText(state: String): String = when (state) {
    "held", "reserved" -> R.string.state_held
    "booked" -> R.string.state_booked
    "ready" -> R.string.state_ready
    "collected" -> R.string.state_collected
    "released" -> R.string.state_released
    "preparing", "allocated" -> R.string.state_preparing
    "shipped" -> R.string.state_shipped
    "delivered" -> R.string.state_delivered
    "returning" -> R.string.state_returning
    "returned" -> R.string.state_returned
    "cancelled", "cancelled_by_customer" -> R.string.state_cancelled
    "cancelled_by_shop" -> R.string.state_cancelled_by_shop
    "checked_in" -> R.string.state_checked_in
    "completed" -> R.string.state_completed
    "no_show" -> R.string.state_no_show
    "corrected" -> R.string.state_corrected
    else -> null
}?.let { stringResource(it) } ?: state

@Composable
private fun refundText(status: String): String = when (status) {
    "due" -> R.string.refund_due
    "cash_due" -> R.string.refund_cash_due
    "checking" -> R.string.refund_checking
    "blocked", "needs_review" -> R.string.refund_review
    "succeeded" -> R.string.refund_done
    else -> null
}?.let { stringResource(it) } ?: status
