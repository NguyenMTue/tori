package vn.tori.shop.feature.catalogue

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.SerializationException
import retrofit2.HttpException
import vn.tori.shop.data.api.BikeCard
import vn.tori.shop.data.api.ToriApi
import java.io.IOException

enum class LoadError { OFFLINE, BUSY, SERVER }

sealed interface CatalogueState {
    data object Loading : CatalogueState
    data class Content(val bikes: List<BikeCard>) : CatalogueState
    data class Error(val kind: LoadError) : CatalogueState
}

class CatalogueViewModel(private val api: ToriApi) : ViewModel() {
    private val mutableState = MutableStateFlow<CatalogueState>(CatalogueState.Loading)
    val state: StateFlow<CatalogueState> = mutableState.asStateFlow()

    private var shownLocale: String? = null
    private var job: Job? = null

    /** Safe to call on every composition: rotating the phone does not load the same list again. */
    fun show(locale: String) {
        if (locale != shownLocale) load(locale)
    }

    fun load(locale: String) {
        shownLocale = locale
        job?.cancel()
        mutableState.value = CatalogueState.Loading
        job = viewModelScope.launch {
            mutableState.value = try {
                CatalogueState.Content(api.bikes(locale))
            } catch (_: IOException) {
                CatalogueState.Error(LoadError.OFFLINE)
            } catch (error: HttpException) {
                CatalogueState.Error(if (error.code() == 429) LoadError.BUSY else LoadError.SERVER)
            } catch (_: SerializationException) {
                CatalogueState.Error(LoadError.SERVER)
            }
        }
    }
}
