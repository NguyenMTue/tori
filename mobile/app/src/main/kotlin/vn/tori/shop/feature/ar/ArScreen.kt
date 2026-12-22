package vn.tori.shop.feature.ar

import android.util.Log
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.sceneview.ModelLoadState
import io.github.sceneview.ar.AutoPlacementModel
import io.github.sceneview.ar.AutoPlacementScene
import io.github.sceneview.ar.AutoPlacementState
import io.github.sceneview.ar.PlacementSize
import io.github.sceneview.rememberEngine
import io.github.sceneview.rememberModelLoadState
import io.github.sceneview.rememberModelLoader
import vn.tori.shop.data.api.LoadError
import vn.tori.shop.ui.common.BackButton
import vn.tori.shop.ui.common.ErrorWithRetry

/** Puts the bike on the floor at its real size. Permission and "ARCore missing" cards come from SceneView. */
@Composable
fun ArScreen(model: String, onBack: () -> Unit) {
    var attempt by remember { mutableIntStateOf(0) }
    Box(Modifier.fillMaxSize()) {
        key(attempt) { Placement(model, onRetry = { attempt++ }) }
        // On a panel of its own: the camera picture behind it can have any colour.
        Surface(Modifier.statusBarsPadding().padding(8.dp), CircleShape, MaterialTheme.colorScheme.surface) { BackButton(onBack) }
    }
}

@Composable
private fun Placement(model: String, onRetry: () -> Unit) {
    val engine = rememberEngine()
    val loader = rememberModelLoader(engine)
    val load = rememberModelLoadState(loader, model)
    if (load is ModelLoadState.Failed) {
        Surface(Modifier.fillMaxSize()) { ErrorWithRetry(LoadError.OFFLINE, onRetry) }
        return
    }
    val bike = (load as? ModelLoadState.Ready)?.instance
    // The file is modelled in metres, so pinching it to another size would only mislead.
    // No guessed distance either: a bike at a guessed distance looks the wrong size.
    val state = remember {
        AutoPlacementState().apply {
            allowsScaling = false
            estimatedFallbackMillis = null
        }
    }

    AutoPlacementScene(
        assetReady = bike != null,
        modifier = Modifier.fillMaxSize(),
        state = state,
        engine = engine,
        modelLoader = loader,
        onPlaced = { Log.i(TAG, "placed on plane=${it.planeOrNull?.type} at y=${it.pose.ty()}") },
        onSessionFailed = { Log.w(TAG, "AR session failed", it) },
    ) { placed ->
        bike?.let { AutoPlacementModel(placed, state, it, size = PlacementSize.RealWorld) }
    }
}

private const val TAG = "ToriAr"
