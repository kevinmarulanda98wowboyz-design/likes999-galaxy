package com.kevin999.likes.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.kevin999.likes.data.LikeRequestDto
import com.kevin999.likes.ui.theme.KevinAmber
import com.kevin999.likes.ui.theme.KevinBlack
import com.kevin999.likes.ui.theme.KevinMuted
import com.kevin999.likes.ui.theme.KevinSurface
import com.kevin999.likes.ui.theme.KevinSurfaceAlt
import com.kevin999.likes.ui.theme.KevinText
import com.kevin999.likes.ui.theme.StatusConfirmed
import com.kevin999.likes.ui.theme.StatusFailed
import com.kevin999.likes.ui.theme.StatusInFlight
import com.kevin999.likes.ui.theme.StatusSimulated
import com.kevin999.likes.ui.theme.StatusUnconfirmed

@Composable
fun LikesScreen(
    viewModelFactory: ViewModelProvider.Factory? = null,
    vm: LikesViewModel = if (viewModelFactory != null) {
        viewModel(factory = viewModelFactory)
    } else {
        viewModel()
    },
) {
    val state by vm.state.collectAsStateWithLifecycle()

    Surface(color = KevinBlack, modifier = Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Header(dryRun = state.health?.dryRun)
            Spacer(Modifier.height(16.dp))

            ApiKeyCard(state = state, vm = vm)
            Spacer(Modifier.height(12.dp))

            RequestForm(state = state, vm = vm)
            Spacer(Modifier.height(12.dp))

            state.lastMessage?.let { message ->
                MessageBanner(message = message, isError = state.lastMessageIsError)
                Spacer(Modifier.height(12.dp))
            }

            InfoCard(state = state)
            Spacer(Modifier.height(16.dp))

            Text(
                "Historial de solicitudes",
                color = KevinText,
                fontWeight = FontWeight.Bold,
                fontSize = 16.sp,
            )
            Spacer(Modifier.height(8.dp))
            HistoryList(state.history)
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun Header(dryRun: Boolean?) {
    Column {
        Text("KEVIN999", color = KevinAmber, fontSize = 28.sp, fontWeight = FontWeight.Bold)
        Text(
            "Likes Engine - gestion y auditoria",
            color = KevinText,
            fontSize = 14.sp,
        )
        val mode = when (dryRun) {
            true -> "Modo simulacion (no se envia nada)"
            false -> "Envio real habilitado en el backend"
            null -> "Estado del backend desconocido"
        }
        Text(mode, color = KevinMuted, fontSize = 12.sp)
    }
}

@Composable
private fun ApiKeyCard(state: UiState, vm: LikesViewModel) {
    var draft by rememberSaveable { mutableStateOf("") }

    Card(colors = CardDefaults.cardColors(containerColor = KevinSurface)) {
        Column(Modifier.padding(16.dp)) {
            Text("Acceso al backend", color = KevinAmber, fontWeight = FontWeight.Bold, fontSize = 14.sp)
            Spacer(Modifier.height(4.dp))
            Text(
                "La clave se guarda cifrada en este dispositivo y nunca se incluye en el APK ni en los registros.",
                color = KevinMuted,
                fontSize = 11.sp,
            )
            Spacer(Modifier.height(8.dp))

            val status = if (state.hasApiKey) {
                "Clave configurada: ${state.apiKeyMasked}"
            } else {
                "Sin clave configurada: no se puede consultar ni enviar."
            }
            Text(status, color = KevinText, fontSize = 12.sp)

            state.authError?.let {
                Spacer(Modifier.height(6.dp))
                Text(it, color = StatusFailed, fontSize = 12.sp)
            }

            Spacer(Modifier.height(10.dp))
            OutlinedTextField(
                value = draft,
                onValueChange = { draft = it },
                label = { Text("Clave de API (k999_...)") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            )
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = { if (vm.onApiKeySubmit(draft)) draft = "" },
                    colors = ButtonDefaults.buttonColors(containerColor = KevinAmber),
                ) {
                    Text("Guardar clave", color = KevinBlack)
                }
                Button(
                    onClick = { draft = ""; vm.onApiKeyClear() },
                    colors = ButtonDefaults.buttonColors(containerColor = KevinSurfaceAlt),
                ) {
                    Text("Eliminar clave", color = KevinText)
                }
            }
        }
    }
}

@Composable
private fun RequestForm(state: UiState, vm: LikesViewModel) {
    Card(colors = CardDefaults.cardColors(containerColor = KevinSurface)) {
        Column(Modifier.padding(16.dp)) {
            Text("Backend", color = KevinMuted, fontSize = 12.sp)
            OutlinedTextField(
                value = state.backendUrl,
                onValueChange = vm::onBackendUrlChange,
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
            )
            Spacer(Modifier.height(10.dp))

            OutlinedTextField(
                value = state.uid,
                onValueChange = vm::onUidChange,
                label = { Text("UID de Free Fire") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            )
            Spacer(Modifier.height(10.dp))

            Button(
                onClick = vm::resolveProfile,
                enabled = !state.busy && !state.resolving,
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(containerColor = KevinSurfaceAlt),
            ) {
                Text("Detectar perfil y region", color = KevinText)
            }

            state.profile?.let { p ->
                Spacer(Modifier.height(10.dp))
                ProfilePanel(
                    profile = p,
                    ambiguous = state.regionAmbiguous,
                    onPickRegion = vm::onRegionChange,
                )
            }
            Spacer(Modifier.height(10.dp))

            Row {
                OutlinedTextField(
                    value = state.region,
                    onValueChange = vm::onRegionChange,
                    label = { Text("Region") },
                    modifier = Modifier.weight(1f),
                    singleLine = true,
                )
                Spacer(Modifier.width(10.dp))
                OutlinedTextField(
                    value = state.amount,
                    onValueChange = vm::onAmountChange,
                    label = { Text("Cantidad") },
                    modifier = Modifier.weight(1f),
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                )
            }
            Spacer(Modifier.height(14.dp))

            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = vm::submit,
                    enabled = !state.busy,
                    colors = ButtonDefaults.buttonColors(containerColor = KevinAmber),
                ) {
                    Text("Enviar solicitud", color = KevinBlack)
                }
                Button(
                    onClick = vm::refresh,
                    enabled = !state.busy,
                    colors = ButtonDefaults.buttonColors(containerColor = KevinSurfaceAlt),
                ) {
                    Text("Actualizar", color = KevinText)
                }
                if (state.busy) {
                    Box(Modifier.padding(top = 12.dp)) {
                        CircularProgressIndicator(color = KevinAmber, strokeWidth = 2.dp)
                    }
                }
            }
        }
    }
}

@Composable
private fun MessageBanner(message: String, isError: Boolean) {
    val bg = if (isError) Color(0xFF3A1A1A) else Color(0xFF14332B)
    Card(colors = CardDefaults.cardColors(containerColor = bg)) {
        Text(message, color = KevinText, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
    }
}

@Composable
private fun InfoCard(state: UiState) {
    Card(colors = CardDefaults.cardColors(containerColor = KevinSurface)) {
        Column(Modifier.padding(16.dp)) {
            val provider = state.providers.firstOrNull()
            Text("Proveedor activo", color = KevinMuted, fontSize = 12.sp)
            Text(
                provider?.displayName ?: "desconocido",
                color = KevinText,
                fontSize = 14.sp,
            )
            Text(
                "Regiones declaradas: " + (provider?.regions?.joinToString(", ") ?: "-"),
                color = KevinMuted,
                fontSize = 12.sp,
            )
            // Be explicit about the safety gate: never let the UI imply that
            // real likes are being sent when they are not.
            Text(
                when {
                    provider == null -> "Estado de envio: desconocido"
                    provider.performsRealSideEffects && provider.authorized ->
                        "Envio real: ACTIVADO (proveedor autorizado)"
                    provider.performsRealSideEffects ->
                        "Envio real: BLOQUEADO (proveedor no autorizado)"
                    else -> "Envio real: desactivado (solo simulacion)"
                },
                color = if (provider?.authorized == true && provider.performsRealSideEffects)
                    KevinText else KevinMuted,
                fontSize = 12.sp,
            )
        }
    }
}

@Composable
private fun HistoryList(history: List<LikeRequestDto>) {
    if (history.isEmpty()) {
        Text("Sin datos todavia.", color = KevinMuted, fontSize = 13.sp)
        return
    }
    LazyColumn(
        modifier = Modifier.fillMaxWidth().height(360.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        items(history, key = { it.id }) { item -> HistoryRow(item) }
    }
}

@Composable
private fun HistoryRow(item: LikeRequestDto) {
    Card(colors = CardDefaults.cardColors(containerColor = KevinSurfaceAlt)) {
        Column(Modifier.padding(12.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("UID ${item.uid} - ${item.region}", color = KevinText, fontSize = 13.sp)
                StatusBadge(item.status)
            }
            Spacer(Modifier.height(4.dp))
            Text(
                "Proveedor: ${item.provider} | Solicitado: ${item.requestedAmount}",
                color = KevinMuted,
                fontSize = 12.sp,
            )
            val evidence = if (item.isConfirmed) {
                "Confirmado: ${item.likesBefore} -> ${item.likesAfter} (+${item.likesAdded ?: 0})"
            } else {
                "No confirmado (sin evidencia verificada)"
            }
            Text(evidence, color = KevinMuted, fontSize = 12.sp)
            Text(
                VerificationLabels.summary(item.provenance, item.evidenceKind),
                color = KevinMuted,
                fontSize = 11.sp,
            )
            if (item.reportedLikes != null && item.likesAdded != null) {
                val agrees = item.reportedMatchesMeasurement == true
                val claim = "Proveedor reporta ${item.reportedLikes}; medido ${item.likesAdded}" +
                    if (agrees) " (coincide)" else " (no coincide)"
                Text(claim, color = KevinMuted, fontSize = 11.sp)
            }
            if (item.errorCode.isNotEmpty()) {
                Text(
                    "Error: ${item.errorCode} - ${item.errorMessage}",
                    color = StatusFailed,
                    fontSize = 12.sp,
                )
            }
            item.createdAt?.let {
                Text(it.take(19), color = KevinMuted, fontSize = 11.sp)
            }
        }
    }
}

@Composable
private fun StatusBadge(status: String) {
    val color = when (status) {
        "confirmado" -> StatusConfirmed
        "no_confirmado" -> StatusUnconfirmed
        "incierto" -> StatusUnconfirmed
        "simulado" -> StatusSimulated
        "enviado", "solicitado" -> StatusInFlight
        else -> StatusFailed
    }
    Box(
        modifier = Modifier
            .background(color.copy(alpha = 0.18f), RoundedCornerShape(10.dp))
            .padding(horizontal = 8.dp, vertical = 2.dp),
    ) {
        Text(status, color = color, fontSize = 11.sp)
    }
}

/**
 * Read-only profile panel.
 *
 * It deliberately shows the like counter only when the backend actually
 * measured it (``likesVerified``). An unknown region is rendered as
 * "desconocida", never as a default code.
 */
@Composable
private fun ProfilePanel(
    profile: com.kevin999.likes.data.ProfileDto,
    ambiguous: Boolean,
    onPickRegion: (String) -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(KevinSurfaceAlt, RoundedCornerShape(10.dp))
            .padding(12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Perfil", color = KevinAmber, fontSize = 13.sp)
            Spacer(Modifier.width(8.dp))
            StatusBadge(status = profile.status)
        }
        Spacer(Modifier.height(6.dp))

        if (!profile.nickname.isNullOrBlank()) {
            Text("Nick: ${profile.nickname}", color = KevinText, fontSize = 13.sp)
        }

        val regionLabel = profile.region ?: "desconocida"
        Text("Region: $regionLabel", color = KevinText, fontSize = 13.sp)

        if (profile.likesVerified && profile.likes != null) {
            Text("Likes actuales: ${profile.likes}", color = KevinText, fontSize = 13.sp)
        } else {
            Text("Likes actuales: no medidos", color = KevinMuted, fontSize = 13.sp)
        }

        if (ambiguous && profile.candidateRegions.isNotEmpty()) {
            Text(
                "Region ambigua. Toca la que corresponda antes de enviar:",
                color = StatusUnconfirmed,
                fontSize = 12.sp,
            )
            Spacer(Modifier.height(4.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                profile.candidateRegions.forEach { candidate ->
                    Button(
                        onClick = { onPickRegion(candidate) },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = KevinSurface,
                        ),
                    ) {
                        Text(candidate, color = KevinAmber, fontSize = 12.sp)
                    }
                }
            }
        }
        if (profile.detail.isNotBlank()) {
            Text(profile.detail, color = KevinMuted, fontSize = 11.sp)
        }
        Text("Fuente: ${profile.source}", color = KevinMuted, fontSize = 11.sp)
    }
}
