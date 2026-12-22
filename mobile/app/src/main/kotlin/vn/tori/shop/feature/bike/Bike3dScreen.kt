package vn.tori.shop.feature.bike

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import io.github.sceneview.SceneView
import io.github.sceneview.SurfaceType
import io.github.sceneview.rememberEngine
import io.github.sceneview.rememberModelInstance
import io.github.sceneview.rememberModelLoader
import vn.tori.shop.R

/** [model] is an asset path or an https address of a GLB file. Orbit and zoom come from SceneView. */
@Composable
fun Bike3dScreen(model: String, onOpenAr: () -> Unit) {
    val engine = rememberEngine()
    val loader = rememberModelLoader(engine)
    val bike = rememberModelInstance(loader, model)

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        // See-through over the page, so the bike stands on the shop's own background instead of black.
        SceneView(
            Modifier.fillMaxSize(),
            surfaceType = SurfaceType.TextureSurface,
            engine = engine,
            modelLoader = loader,
            isOpaque = false,
        ) {
            bike?.let { ModelNode(it, scaleToUnits = 1f) }
        }
        if (bike == null) CircularProgressIndicator(Modifier.align(Alignment.Center))
        Button(onOpenAr, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(24.dp)) {
            Text(stringResource(R.string.bike_view_ar))
        }
    }
}
