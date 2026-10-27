package com.kevin999.likes

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.compose.viewModel
import com.kevin999.likes.data.EncryptedApiKeyStore
import com.kevin999.likes.ui.GalaxyScreen
import com.kevin999.likes.ui.GalaxyViewModel
import com.kevin999.likes.ui.LikesScreen
import com.kevin999.likes.ui.LikesViewModel
import com.kevin999.likes.ui.theme.GalaxyColors

/**
 * Top-level navigation.
 *
 * Two destinations, kept deliberately separate:
 *
 * * **Perfil** (GALAXY): read-only exploration of a player's public profile.
 * * **Solicitudes**: the like-request manager, still gated by the backend's
 *   fail-closed dispatch rule.
 *
 * Splitting them in the UI mirrors the split in the backend, and keeps the
 * exploration surface from looking like it can send anything.
 */
private enum class Destination(val label: String) {
    PERFIL("Perfil"),
    SOLICITUDES("Solicitudes"),
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        // The API key is supplied by the operator at runtime and stored
        // encrypted. Nothing secret is compiled into the APK.
        val keyStore = EncryptedApiKeyStore(applicationContext)

        setContent { AppRoot(keyStore) }
    }
}

@Composable
private fun AppRoot(keyStore: EncryptedApiKeyStore) {
    var destination by rememberSaveable { mutableStateOf(Destination.PERFIL) }

    val galaxyFactory = remember { factory { GalaxyViewModel(keyStore) } }
    val likesFactory = remember { factory { LikesViewModel(keyStore) } }

    Scaffold(
        containerColor = GalaxyColors.Background,
        bottomBar = {
            NavigationBar(containerColor = GalaxyColors.Surface) {
                Destination.entries.forEach { item ->
                    NavigationBarItem(
                        selected = destination == item,
                        onClick = { destination = item },
                        icon = {},
                        label = {
                            Text(
                                item.label,
                                color = if (destination == item) GalaxyColors.Purple
                                else GalaxyColors.TextMuted,
                            )
                        },
                        colors = NavigationBarItemDefaults.colors(
                            indicatorColor = GalaxyColors.SurfaceHigh,
                        ),
                    )
                }
            }
        },
    ) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            when (destination) {
                Destination.PERFIL -> {
                    val vm: GalaxyViewModel = viewModel(factory = galaxyFactory)
                    GalaxyScreen(vm)
                }

                Destination.SOLICITUDES -> {
                    val vm: LikesViewModel = viewModel(factory = likesFactory)
                    LikesScreen(vm = vm)
                }
            }
        }
    }
}

/** Builds a one-off [ViewModelProvider.Factory] for an already-constructed VM. */
private fun <T : ViewModel> factory(create: () -> T) = object : ViewModelProvider.Factory {
    @Suppress("UNCHECKED_CAST")
    override fun <VM : ViewModel> create(modelClass: Class<VM>): VM = create() as VM
}
