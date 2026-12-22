package vn.tori.shop.feature.ar

import android.util.Log
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import io.github.sceneview.ar.AutoPlacementModel
import io.github.sceneview.ar.AutoPlacementScene
import io.github.sceneview.ar.AutoPlacementState
import io.github.sceneview.ar.PlacementSize
import io.github.sceneview.rememberEngine
import io.github.sceneview.rememberModelInstance
import io.github.sceneview.rememberModelLoader

/** Puts the bike on the floor at its real size. Permission and "ARCore missing" cards come from SceneView. */
@Composable
fun ArScreen(model: String) {
    val engine = rememberEngine()
    val loader = rememberModelLoader(engine)
    val bike = rememberModelInstance(loader, model)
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
