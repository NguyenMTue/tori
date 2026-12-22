package vn.tori.shop.data.api

import kotlinx.serialization.SerializationException
import retrofit2.HttpException
import java.io.IOException

enum class LoadError { OFFLINE, BUSY, MISSING, SERVER }

sealed interface Load<out T> {
    data object Loading : Load<Nothing>
    data class Ready<T>(val data: T) : Load<T>
    data class Failed(val error: LoadError) : Load<Nothing>
}

val <T> Load<T>.data: T? get() = (this as? Load.Ready)?.data

suspend fun <T> load(work: suspend () -> T): Load<T> = try {
    Load.Ready(work())
} catch (_: IOException) {
    Load.Failed(LoadError.OFFLINE)
} catch (error: HttpException) {
    Load.Failed(
        when (error.code()) {
            404 -> LoadError.MISSING
            429 -> LoadError.BUSY
            else -> LoadError.SERVER
        },
    )
} catch (_: SerializationException) {
    Load.Failed(LoadError.SERVER)
}
