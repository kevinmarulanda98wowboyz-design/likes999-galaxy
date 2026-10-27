package com.kevin999.likes

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import com.kevin999.likes.data.EncryptedApiKeyStore
import com.kevin999.likes.ui.LikesScreen
import com.kevin999.likes.ui.LikesViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        // The API key is supplied by the operator at runtime and stored encrypted.
        // Nothing secret is compiled into the APK.
        val keyStore = EncryptedApiKeyStore(applicationContext)
        val factory = object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T =
                LikesViewModel(keyStore) as T
        }

        setContent { LikesScreen(viewModelFactory = factory) }
    }
}
