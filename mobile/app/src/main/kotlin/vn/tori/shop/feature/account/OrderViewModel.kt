package vn.tori.shop.feature.account

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.data.api.OrderDetail
import vn.tori.shop.data.api.Store
import vn.tori.shop.data.api.ToriApi
import vn.tori.shop.data.api.data
import vn.tori.shop.data.api.load

data class OrderState(
    val order: Load<OrderDetail> = Load.Loading,
    val pickupStore: Store? = null,
    /** Asking again while the last answer is still on the page. */
    val refreshing: Boolean = false,
    /** Why the page still shows an older answer. */
    val problem: LoadError? = null,
)

class OrderViewModel(private val api: ToriApi, private val id: String) : ViewModel() {
    private val mutableState = MutableStateFlow(OrderState())
    val state: StateFlow<OrderState> = mutableState.asStateFlow()

    private var job: Job? = null

    fun refresh() {
        job?.cancel()
        mutableState.update { it.copy(order = if (it.order is Load.Failed) Load.Loading else it.order, refreshing = true, problem = null) }
        job = viewModelScope.launch {
            val order = load { api.order(id) }
            if (order is Load.Failed && order.error !in setOf(LoadError.MISSING, LoadError.SIGN_IN) && state.value.order.data != null) {
                mutableState.update { it.copy(refreshing = false, problem = order.error) }
                return@launch
            }
            mutableState.update { it.copy(order = order, refreshing = false) }
            val storeId = order.data?.pickupStoreId ?: return@launch
            // Without the stores only the name of this one is missing.
            val store = load { api.stores() }.data?.find { it.id == storeId }
            mutableState.update { it.copy(pickupStore = store) }
        }
    }
}
