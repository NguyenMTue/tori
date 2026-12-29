package vn.tori.shop.feature.workshop

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import vn.tori.shop.data.Visits
import vn.tori.shop.data.api.AssessmentAsk
import vn.tori.shop.data.api.Booking
import vn.tori.shop.data.api.FaultProblem
import vn.tori.shop.data.api.FreeTimes
import vn.tori.shop.data.api.Load
import vn.tori.shop.data.api.Service
import vn.tori.shop.data.api.Services
import vn.tori.shop.data.api.ToriApi
import vn.tori.shop.data.api.WorkshopStore
import vn.tori.shop.data.api.data
import vn.tori.shop.data.api.load
import vn.tori.shop.data.visitOf
import vn.tori.shop.feature.cart.CartViewModel
import java.text.Normalizer
import java.time.LocalDate
import java.util.UUID

data class WorkshopState(
    val days: List<LocalDate>,
    val catalogue: Load<Services> = Load.Loading,
    val selectedService: Service? = null,
    val selectedStoreId: Int? = null,
    val day: LocalDate = days.first(),
    val times: Load<FreeTimes> = Load.Loading,
    val time: String? = null,
    val faultWords: String = "",
    val suggestionBusy: Boolean = false,
    val suggestedCode: String? = null,
    val suggestionReplied: Boolean? = null,
    val busy: Boolean = false,
    val problem: Load.Failed? = null,
    val booked: Booking? = null,
    val addedToCart: Boolean = false,
) {
    val services: List<Service> get() = catalogue.data?.services.orEmpty().filter { it.active }
    val stores: List<WorkshopStore> get() = catalogue.data?.stores.orEmpty()
    val unsafe: Boolean get() = unsafeToRide(faultWords)
}

class WorkshopViewModel(
    private val api: ToriApi,
    private val visits: Visits,
    today: LocalDate,
) : ViewModel() {
    private val mutableState = MutableStateFlow(WorkshopState(days = List(DAYS) { today.plusDays(it.toLong()) }))
    val state: StateFlow<WorkshopState> = mutableState.asStateFlow()

    private var timesJob: Job? = null
    private var suggestJob: Job? = null
    private var picked = false
    private var sent: Pair<List<Any>, String>? = null

    init {
        refresh()
    }

    fun refresh() {
        mutableState.update { it.copy(catalogue = Load.Loading, problem = null) }
        viewModelScope.launch {
            val loaded = load { api.services() }
            mutableState.update { old ->
                val services = loaded.data?.services.orEmpty().filter { it.active }
                val stores = loaded.data?.stores.orEmpty()
                val service = services.find { it.code == old.selectedService?.code }
                    ?: services.find { it.assessment }
                    ?: services.firstOrNull()
                val storeId = stores.find { it.id == old.selectedStoreId }?.id ?: stores.firstOrNull()?.id
                old.copy(catalogue = loaded, selectedService = service, selectedStoreId = storeId)
            }
            loadTimes()
        }
    }

    fun chooseService(service: Service) {
        if (service.code == state.value.selectedService?.code) return
        mutableState.update { it.copy(selectedService = service, problem = null, addedToCart = false) }
        loadTimes()
    }

    fun chooseServiceByCode(code: String) {
        state.value.services.find { it.code == code }?.let(::chooseService)
    }

    fun chooseStore(storeId: Int) {
        if (storeId == state.value.selectedStoreId) return
        mutableState.update { it.copy(selectedStoreId = storeId, problem = null, addedToCart = false) }
        loadTimes()
    }

    fun chooseDay(day: LocalDate) {
        picked = true
        mutableState.update { it.copy(day = day, problem = null, addedToCart = false) }
        loadTimes()
    }

    fun chooseTime(time: String) {
        mutableState.update { it.copy(time = time, problem = null, addedToCart = false) }
    }

    fun updateFaultWords(words: String) {
        val trimmed = words.take(MAX_PROBLEM_LENGTH)
        mutableState.update {
            it.copy(
                faultWords = trimmed,
                suggestedCode = null,
                suggestionReplied = null,
            )
        }
    }

    fun suggestService() {
        val words = state.value.faultWords.trim()
        if (words.isEmpty() || unsafeToRide(words) || state.value.suggestionBusy) return
        suggestJob?.cancel()
        mutableState.update { it.copy(suggestionBusy = true, suggestedCode = null, suggestionReplied = null) }
        suggestJob = viewModelScope.launch {
            val answer = load { api.suggestService(FaultProblem(words)) }
            val matched = answer.data?.service?.takeIf { code -> state.value.services.any { it.code == code } }
            mutableState.update {
                it.copy(
                    suggestionBusy = false,
                    suggestedCode = matched,
                    suggestionReplied = answer.data?.answered ?: false,
                )
            }
        }
    }

    fun loadTimes() {
        val service = state.value.selectedService ?: return
        val storeId = state.value.selectedStoreId ?: return
        timesJob?.cancel()
        mutableState.update { it.copy(times = Load.Loading, time = null) }
        timesJob = viewModelScope.launch {
            suspend fun ask(day: LocalDate) = day to load { api.freeTimes(storeId, day.toString(), service.code) }
            val days = if (picked) listOf(state.value.day) else state.value.days
            val first = ask(days.first())
            var found = first
            for (day in days.drop(1)) {
                if (found.second.data?.startsAt?.isEmpty() != true) break
                found = ask(day)
            }
            if (found.second.data?.startsAt?.isEmpty() == true) found = first
            mutableState.update { it.copy(day = found.first, times = found.second) }
        }
    }

    fun bookAssessment(contact: String) {
        val now = state.value
        val service = now.selectedService?.takeIf { it.assessment } ?: return
        val storeId = now.selectedStoreId ?: return
        val time = now.time ?: return
        val revision = now.times.data?.serviceRevision ?: service.revision
        if (now.busy) return
        val trimmedContact = contact.trim()
        val wishes = listOf(trimmedContact, storeId, time, revision, service.code)
        val key = sent?.takeIf { it.first == wishes }?.second ?: UUID.randomUUID().toString()
        sent = wishes to key
        mutableState.update { it.copy(busy = true, problem = null) }
        viewModelScope.launch {
            val answer = load {
                api.startVisitor()
                api.bookAssessment(key, AssessmentAsk(trimmedContact, storeId, time, revision))
            }
            answer.data?.let { visits.keep(visitOf(it)) }
            mutableState.update { it.copy(busy = false, booked = answer.data, problem = answer as? Load.Failed) }
            when ((answer as? Load.Failed)?.code) {
                "workshop_unavailable", "service_changed" -> loadTimes()
                "service_unavailable" -> refresh()
            }
        }
    }

    fun addPaidService(cart: CartViewModel, onAdded: () -> Unit = {}) {
        val now = state.value
        val service = now.selectedService?.takeIf { !it.assessment } ?: return
        val storeId = now.selectedStoreId ?: return
        val time = now.time ?: return
        mutableState.update { it.copy(problem = null, addedToCart = false) }
        cart.addService(storeId, time, service.code) {
            mutableState.update { it.copy(addedToCart = true) }
            onAdded()
        }
    }

    fun clearAddedNotice() = mutableState.update { it.copy(addedToCart = false) }

    fun clearBooked() = mutableState.update { it.copy(booked = null) }

    private companion object {
        const val DAYS = 14
        const val MAX_PROBLEM_LENGTH = 500
    }
}

private val DIACRITICS = Regex("\\p{M}+")
private val NON_WORD = Regex("[^\\p{L}\\p{N}]+")
private val HARMLESS_THANG = Regex("\\b(?:thang may|chien thang|cau thang|hang thang|moi thang|\\d+ thang)\\b")
private val DANGER_TERMS = setOf(
    "phanh", "fanh", "thang", "bo mon", "mon bo", "heo dau",
    "brake", "brakes", "braking", "caliper", "calipers", "rotor", "rotors",
    "phuoc", "fuoc", "phuot", "giam xoc", "giam soc", "chang ba", "chac ba", "cang truoc",
    "fork", "forks", "suspension", "shock", "shocks", "steerer",
    "khung", "suon", "moi han", "cho han", "vet nut", "bi nut", "gay doi", "gay ngang",
    "frame", "frames", "weld", "welds", "crack", "cracks", "cracked",
    "tai nan", "bi dam", "bi dung", "bi tong", "bi te", "te xe", "nga xe", "bi nga", "crash", "crashed",
    "khong an", "ko an", "k an", "khong dung", "ko dung", "wont stop", "cant stop", "cannot stop",
)
private val LOOSE_PARTS = setOf(
    "tay lai", "ghi dong", "co xe", "co lai", "chen co", "po tang", "potang",
    "handlebar", "handlebars", "stem", "headset", "steering",
    "banh", "vanh", "nieng", "truc", "cam", "tam xe", "nan hoa", "moay o", "dum",
    "wheel", "wheels", "axle", "axles", "spoke", "spokes", "rim", "rims",
    "lop", "vo", "tyre", "tyres", "tire", "tires",
)
private val LOOSE_FAULTS = setOf(
    "long", "ro", "lung lay", "lac", "lech", "cong", "meo", "gay", "ket", "rot", "roi",
    "loose", "play", "wobble", "wobbly", "bent", "broken", "broke", "snapped", "buckled", "warped",
    "phong", "phu", "bulge", "bulges", "bulging", "bubble",
)
private val SAFE_CLAUSE = Regex(
    "^\\s*(?:khong phai (?:do |tai |loi )?(?:phanh|thang|phuoc|khung|suon)"
        + "|(?:phanh|thang|phuoc|khung|suon)(?: xe)?(?: van| con| deu)? (?:tot|ok|okay|binh thuong|an)"
        + "|(?:the |my )?(?:brakes?|forks?|frame)(?: is| are| work| works)? (?:fine|ok|okay|good)"
        + "|(?:lau|rua|ve sinh|clean|wash) (?:the |my )?(?:frame|khung|suon))\\s*$",
)

private fun foldText(text: String): String {
    val normalized = Normalizer.normalize(text.lowercase(), Normalizer.Form.NFD)
    val stripped = DIACRITICS.matcher(normalized).replaceAll("").replace('đ', 'd')
    return NON_WORD.matcher(stripped).replaceAll(" ").trim()
}

private fun wordsContain(words: List<String>, terms: Set<String>): Boolean = terms.any { term ->
    val parts = term.split(' ')
    if (parts.size == 1) {
        parts[0] in words
    } else {
        (0..words.size - parts.size).any { i -> parts.indices.all { j -> words[i + j] == parts[j] } }
    }
}

/** True when customer fault text names a brake, fork, frame, steering or wheel fault. */
fun unsafeToRide(text: String): Boolean {
    if (text.isBlank()) return false
    return text.split('.', ',', ';', ':', '!', '?', '\n').any { clause ->
        val clean = HARMLESS_THANG.matcher(foldText(clause)).replaceAll(" ").trim()
        if (clean.isEmpty() || SAFE_CLAUSE.matches(clean)) return@any false
        val words = clean.split(' ').filter { it.isNotEmpty() }
        wordsContain(words, DANGER_TERMS) || (wordsContain(words, LOOSE_PARTS) && wordsContain(words, LOOSE_FAULTS))
    }
}
