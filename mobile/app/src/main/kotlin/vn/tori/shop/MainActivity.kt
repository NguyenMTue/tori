package vn.tori.shop

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import vn.tori.shop.feature.ar.ArScreen
import vn.tori.shop.feature.bike.Bike3dScreen

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            MaterialTheme {
                var ar by rememberSaveable { mutableStateOf(false) }
                BackHandler(enabled = ar) { ar = false }
                if (ar) ArScreen(PILOT_MODEL) else Bike3dScreen(PILOT_MODEL, onOpenAr = { ar = true })
            }
        }
    }
}

private const val PILOT_MODEL = "models/city.glb"
