package com.kevin999.likes.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.ScrollableTabRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.kevin999.likes.data.EquippedItemDto
import com.kevin999.likes.data.ProfileScanDto
import com.kevin999.likes.ui.theme.GalaxyColors

/**
 * LIKES 999 GALAXY main screen.
 *
 * Layout: a brand header and search card, then — once a profile is loaded — a
 * tabbed profile view. The whole screen is a single scrollable column above the
 * tabs, and each tab scrolls its own content, so nothing overflows on a small
 * phone and the tab bar stays reachable.
 */
@Composable
fun GalaxyScreen(vm: GalaxyViewModel) {
    val state by vm.state.collectAsStateWithLifecycle()

    Surface(color = GalaxyColors.Background, modifier = Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            GalaxyHeader()
            Spacer(Modifier.height(16.dp))

            SearchCard(state = state, vm = vm)
            Spacer(Modifier.height(12.dp))

            state.error?.let { error ->
                Banner(error.message, GalaxyColors.Danger)
                Spacer(Modifier.height(10.dp))
                if (error.retryable) {
                    TextButton(onClick = { vm.dismissError(); vm.explore() }) {
                        Text("Reintentar", color = GalaxyColors.Purple)
                    }
                }
            }

            state.notice?.let { notice ->
                Banner(notice, GalaxyColors.Info)
                Spacer(Modifier.height(12.dp))
            }

            // M69: the flat scan result, shown independently of the full
            // profile. It is read-only and carries no delivery claim.
            state.scan?.let { scan ->
                ScanCard(scan)
                Spacer(Modifier.height(12.dp))
            }

            if (state.busy && state.profile == null) {
                LoadingBlock()
            }

            val profile = state.profile?.profile
            if (profile != null) {
                ProfileHeader(
                    profile = profile,
                    isRealData = state.profile?.isRealData == true,
                )
                Spacer(Modifier.height(12.dp))

                if (state.regionAmbiguous && state.candidateRegions.isNotEmpty()) {
                    RegionChooser(
                        candidates = state.candidateRegions,
                        onPick = { vm.onRegionChange(it); vm.explore() },
                    )
                    Spacer(Modifier.height(12.dp))
                }

                ProfileTabs(state = state, vm = vm)
            } else if (!state.busy) {
                EmptyState(state.profile?.status, state.profile?.detail)
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun GalaxyHeader() {
    Column {
        Text(
            "LIKES 999",
            color = GalaxyColors.Purple,
            fontSize = 26.sp,
            fontWeight = FontWeight.Bold,
        )
        Text(
            "GALAXY",
            color = GalaxyColors.Cyan,
            fontSize = 30.sp,
            fontWeight = FontWeight.Black,
            letterSpacing = 6.sp,
        )
        Text(
            "Explorador de perfiles de Free Fire por UID",
            color = GalaxyColors.TextMuted,
            fontSize = 12.sp,
        )
    }
}

@Composable
private fun SearchCard(state: GalaxyUiState, vm: GalaxyViewModel) {
    var keyDraft by rememberSaveable { mutableStateOf("") }
    var showKey by rememberSaveable { mutableStateOf(false) }

    GalaxyCard {
        SectionTitle("Acceso")
        Spacer(Modifier.height(6.dp))
        Text(
            if (state.hasApiKey) "Clave configurada: ${state.apiKeyMasked}"
            else "Sin clave: configura una para consultar.",
            color = if (state.hasApiKey) GalaxyColors.TextSecondary else GalaxyColors.Warning,
            fontSize = 12.sp,
        )
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            value = state.backendUrl,
            onValueChange = vm::onBackendUrlChange,
            label = { Text("URL del backend") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(
                value = keyDraft,
                onValueChange = { keyDraft = it },
                label = { Text("Clave de API") },
                singleLine = true,
                visualTransformation = if (showKey) androidx.compose.ui.text.input.VisualTransformation.None
                else PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            TextButton(onClick = { showKey = !showKey }) {
                Text(if (showKey) "Ocultar" else "Ver", color = GalaxyColors.TextSecondary, fontSize = 12.sp)
            }
        }
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                onClick = { if (vm.onApiKeySubmit(keyDraft)) keyDraft = "" },
                colors = ButtonDefaults.buttonColors(containerColor = GalaxyColors.PurpleDeep),
            ) { Text("Guardar clave") }
            Button(
                onClick = { keyDraft = ""; vm.onApiKeyClear() },
                colors = ButtonDefaults.buttonColors(containerColor = GalaxyColors.SurfaceHigh),
            ) { Text("Borrar", color = GalaxyColors.TextSecondary) }
        }

        Spacer(Modifier.height(16.dp))
        SectionTitle("Buscar jugador")
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            value = state.uid,
            onValueChange = vm::onUidChange,
            label = { Text("UID de Free Fire") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            value = state.region,
            onValueChange = vm::onRegionChange,
            label = { Text("Region (opcional)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(12.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                onClick = vm::explore,
                enabled = !state.busy,
                modifier = Modifier.weight(1f).height(52.dp),
                colors = ButtonDefaults.buttonColors(containerColor = GalaxyColors.PurpleDeep),
            ) {
                if (state.busy) {
                    CircularProgressIndicator(
                        color = GalaxyColors.TextPrimary,
                        strokeWidth = 2.dp,
                        modifier = Modifier.width(20.dp).height(20.dp),
                    )
                } else {
                    Text("EXPLORAR PERFIL", fontSize = 15.sp, fontWeight = FontWeight.Bold)
                }
            }
            Button(
                onClick = vm::scan,
                enabled = !state.scanBusy,
                modifier = Modifier.weight(1f).height(52.dp),
                colors = ButtonDefaults.buttonColors(containerColor = GalaxyColors.SurfaceHigh),
            ) {
                if (state.scanBusy) {
                    CircularProgressIndicator(
                        color = GalaxyColors.Cyan,
                        strokeWidth = 2.dp,
                        modifier = Modifier.width(20.dp).height(20.dp),
                    )
                } else {
                    Text("ESCANEAR UID", color = GalaxyColors.Cyan, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
        Text(
            "Escaneo: solo lectura. Nunca envia likes ni pide contrasena.",
            color = GalaxyColors.TextMuted,
            fontSize = 11.sp,
        )
    }
}

/**
 * The M69 flat scan result.
 *
 * Every "unknown" is rendered as unknown: an unconfirmed region is never shown
 * as a code, and a sample payload is labelled a demo. Nothing here is a delivery
 * claim, so there is no "likes added" anywhere on this card.
 */
@Composable
private fun ScanCard(scan: ProfileScanDto) {
    GalaxyCard {
        SectionTitle("Escaneo de UID")
        Spacer(Modifier.height(6.dp))
        Text(scan.uid, color = GalaxyColors.TextPrimary, fontSize = 18.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(4.dp))
        Text(
            "Region: ${scan.regionLabel()}",
            color = if (scan.hasConfirmedRegion) GalaxyColors.TextSecondary else GalaxyColors.Warning,
            fontSize = 13.sp,
        )
        if (scan.regionNote.isNotBlank()) {
            Text(scan.regionNote, color = GalaxyColors.TextMuted, fontSize = 11.sp)
        }
        if (scan.candidateRegions.isNotEmpty() && !scan.hasConfirmedRegion) {
            Text(
                "Candidatas: ${scan.candidateRegions.joinToString(", ")}",
                color = GalaxyColors.TextMuted,
                fontSize = 11.sp,
            )
        }
        Spacer(Modifier.height(8.dp))
        if (!scan.found) {
            Text(
                scan.detail.ifBlank { "UID no encontrado o sin datos." },
                color = GalaxyColors.Warning,
                fontSize = 13.sp,
            )
        } else {
            Text(
                "Apodo: ${scan.nickname ?: "desconocido"}",
                color = GalaxyColors.TextSecondary,
                fontSize = 13.sp,
            )
            Text(
                "Nivel: ${scan.level?.toString() ?: "desconocido"}",
                color = GalaxyColors.TextSecondary,
                fontSize = 13.sp,
            )
            Text(
                "Likes: ${scan.likes?.toString() ?: "desconocido"}",
                color = GalaxyColors.TextSecondary,
                fontSize = 13.sp,
            )
            // Ranks (M72): always shown, so an absent or hidden rank is explicit
            // rather than silently missing from the card.
            Text(
                "Rango BR: ${scan.rankLabel("br")}",
                color = GalaxyColors.TextSecondary,
                fontSize = 13.sp,
            )
            Text(
                "Rango CS: ${scan.rankLabel("cs")}",
                color = GalaxyColors.TextSecondary,
                fontSize = 13.sp,
            )
            if (scan.equipped.isNotEmpty()) {
                Spacer(Modifier.height(6.dp))
                Text(
                    "Equipamiento (${scan.equipped.size}):",
                    color = GalaxyColors.TextSecondary,
                    fontSize = 12.sp,
                )
                scan.equipped.take(8).forEach { item ->
                    Text(
                        "  ${item.slot}: ${item.name ?: item.itemId}",
                        color = GalaxyColors.TextMuted,
                        fontSize = 11.sp,
                    )
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        // Provenance is always stated, so sample data can never pass as real.
        Text(
            if (scan.isRealData) "Datos: reales (fuente ${scan.source})."
            else "Datos: DEMO (fuente ${scan.source}). No es el perfil real.",
            color = if (scan.isRealData) GalaxyColors.TextMuted else GalaxyColors.Warning,
            fontSize = 11.sp,
        )
        scan.consultedAt?.let {
            Text("Consultado: $it", color = GalaxyColors.TextMuted, fontSize = 11.sp)
        }
    }
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun RegionChooser(candidates: List<String>, onPick: (String) -> Unit) {
    GalaxyCard {
        SectionTitle("Region ambigua")
        Spacer(Modifier.height(6.dp))
        Text(
            "El servidor agrupa varias regiones. Elige una; la app no adivina.",
            color = GalaxyColors.Warning,
            fontSize = 12.sp,
        )
        Spacer(Modifier.height(10.dp))
        androidx.compose.foundation.layout.FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            candidates.forEach { code ->
                Button(
                    onClick = { onPick(code) },
                    colors = ButtonDefaults.buttonColors(containerColor = GalaxyColors.SurfaceHigh),
                ) { Text(code, color = GalaxyColors.Purple, fontSize = 12.sp) }
            }
        }
    }
}

@Composable
private fun ProfileTabs(state: GalaxyUiState, vm: GalaxyViewModel) {
    val tabs = ProfileTab.entries
    ScrollableTabRow(
        selectedTabIndex = tabs.indexOf(state.tab),
        containerColor = GalaxyColors.Background,
        contentColor = GalaxyColors.Purple,
        edgePadding = 0.dp,
    ) {
        tabs.forEach { tab ->
            Tab(
                selected = state.tab == tab,
                onClick = { vm.onTabChange(tab) },
                text = {
                    Text(
                        tab.label,
                        fontSize = 12.sp,
                        color = if (state.tab == tab) GalaxyColors.Purple else GalaxyColors.TextMuted,
                    )
                },
            )
        }
    }
    Spacer(Modifier.height(12.dp))

    val profile = state.profile?.profile ?: return
    when (state.tab) {
        ProfileTab.RESUMEN -> ResumenTab(profile)
        ProfileTab.ESTADISTICAS -> EstadisticasTab(profile)
        ProfileTab.EQUIPAMIENTO -> EquipamientoTab(state, profile)
        ProfileTab.CLAN_MASCOTA -> ClanPetTab(profile)
        ProfileTab.OBJETOS -> ObjetosTab(state, vm)
    }
}

@Composable
private fun ResumenTab(profile: com.kevin999.likes.data.ProfileFullDto) {
    Column {
        GalaxyCard {
            SectionTitle("Informacion basica")
            Spacer(Modifier.height(6.dp))
            FieldRow("Apodo", profile.basic["nickname"])
            FieldRow("Nivel", profile.basic["level"])
            FieldRow("Experiencia", profile.basic["exp"])
            FieldRow("Likes", profile.basic["likes"])
            FieldRow("Creada", profile.basic["account_created_at"])
            FieldRow("Ultimo acceso", profile.basic["last_login_at"])
            FieldRow("Version", profile.basic["release_version"])
        }
        Spacer(Modifier.height(12.dp))
        GalaxyCard {
            SectionTitle("Perfil social")
            Spacer(Modifier.height(6.dp))
            FieldRow("Firma", profile.social["signature"])
            FieldRow("Idioma", profile.social["language"])
            FieldRow("Genero", profile.social["gender"])
            FieldRow("Rango mostrado", profile.social["rank_show"])
        }
        Spacer(Modifier.height(12.dp))
        GalaxyCard {
            SectionTitle("Identidad visual")
            Spacer(Modifier.height(6.dp))
            FieldRow("Avatar", profile.cosmetics["avatar_id"])
            FieldRow("Banner", profile.cosmetics["banner_id"])
            FieldRow("Titulo", profile.cosmetics["title_id"])
            FieldRow("Insignias", profile.cosmetics["badge_count"])
        }
    }
}

@Composable
private fun EstadisticasTab(profile: com.kevin999.likes.data.ProfileFullDto) {
    Column {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatCard("Rango BR", profile.ranks["br_rank"], GalaxyColors.Purple, Modifier.weight(1f))
            StatCard("Puntos BR", profile.ranks["br_points"], GalaxyColors.Blue, Modifier.weight(1f))
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatCard("Rango CS", profile.ranks["cs_rank"], GalaxyColors.Magenta, Modifier.weight(1f))
            StatCard("Puntos CS", profile.ranks["cs_points"], GalaxyColors.Cyan, Modifier.weight(1f))
        }
        Spacer(Modifier.height(12.dp))
        GalaxyCard {
            SectionTitle("Temporada y maximos")
            Spacer(Modifier.height(6.dp))
            FieldRow("Temporada", profile.ranks["season_id"])
            FieldRow("Maximo BR", profile.ranks["br_max_rank"])
            FieldRow("Maximo CS", profile.ranks["cs_max_rank"])
        }
        Spacer(Modifier.height(12.dp))
        GalaxyCard {
            SectionTitle("Estadisticas de partida")
            Spacer(Modifier.height(6.dp))
            // These come from a stats endpoint, which the profile endpoint is
            // not. They stay "no consultado" until such a source exists.
            FieldRow("Partidas", profile.ranks["matches"])
            FieldRow("Victorias", profile.ranks["wins"])
            FieldRow("Eliminaciones", profile.ranks["kills"])
            Spacer(Modifier.height(8.dp))
            Text(
                "Estos campos requieren una fuente de estadisticas que aun no esta " +
                    "configurada. No se muestran valores estimados.",
                color = GalaxyColors.TextMuted,
                fontSize = 10.sp,
                lineHeight = 14.sp,
            )
        }
    }
}

@Composable
private fun EquipamientoTab(
    state: GalaxyUiState,
    profile: com.kevin999.likes.data.ProfileFullDto,
) {
    var expandedId by rememberSaveable { mutableStateOf<String?>(null) }
    Column {
        OutfitPreviewCard(preview = state.preview)
        Spacer(Modifier.height(12.dp))
        SectionTitle("Piezas equipadas (${profile.equipped.size})")
        Spacer(Modifier.height(8.dp))
        if (profile.equipped.isEmpty()) {
            Text(
                "El perfil no incluye equipamiento visible.",
                color = GalaxyColors.TextMuted,
                fontSize = 13.sp,
            )
        } else {
            // A plain Column inside the outer scroll keeps this list from
            // needing its own scroll container, which would fight the parent.
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                profile.equipped.forEach { item ->
                    EquippedPieceCard(
                        item = item,
                        expanded = expandedId == item.slot + item.itemId,
                        onClick = {
                            val key = item.slot + item.itemId
                            expandedId = if (expandedId == key) null else key
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun ClanPetTab(profile: com.kevin999.likes.data.ProfileFullDto) {
    Column {
        GalaxyCard {
            SectionTitle("Clan")
            Spacer(Modifier.height(6.dp))
            FieldRow("Nombre", profile.clan["clan_name"])
            FieldRow("ID", profile.clan["clan_id"])
            FieldRow("Nivel", profile.clan["clan_level"])
            FieldRow("Miembros", profile.clan["clan_members"])
            FieldRow("Capacidad", profile.clan["clan_capacity"])
        }
        Spacer(Modifier.height(12.dp))
        GalaxyCard {
            SectionTitle("Mascota")
            Spacer(Modifier.height(6.dp))
            FieldRow("ID", profile.pet["pet_id"])
            FieldRow("Nivel", profile.pet["pet_level"])
            FieldRow("Skin", profile.pet["pet_skin_id"])
            FieldRow("Habilidad", profile.pet["pet_skill_id"])
        }
    }
}

@Composable
private fun ObjetosTab(state: GalaxyUiState, vm: GalaxyViewModel) {
    Column {
        GalaxyCard {
            SectionTitle("Catalogo de objetos")
            Spacer(Modifier.height(6.dp))
            val stats = state.catalogStats
            Text(
                when {
                    stats == null -> "Sin cargar. Pulsa Buscar."
                    !stats.available -> "Catalogo no disponible en el backend."
                    else -> "${stats.itemCount} objetos · version ${stats.version}"
                },
                color = GalaxyColors.TextSecondary,
                fontSize = 12.sp,
            )
            if (stats?.available == true && stats.contentSha256.isNotEmpty()) {
                Text(
                    "hash ${stats.contentSha256.take(16)}...",
                    color = GalaxyColors.TextMuted,
                    fontSize = 10.sp,
                )
            }
            Spacer(Modifier.height(10.dp))
            OutlinedTextField(
                value = state.catalogQuery,
                onValueChange = vm::onCatalogQueryChange,
                label = { Text("Buscar por ID o nombre") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = { vm.loadCatalogStats(); vm.searchCatalog() },
                    enabled = !state.catalogBusy,
                    colors = ButtonDefaults.buttonColors(containerColor = GalaxyColors.PurpleDeep),
                ) { Text("Buscar") }
                if (state.catalogTotal > 0) {
                    Text(
                        "${state.catalogTotal} resultados",
                        color = GalaxyColors.TextMuted,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(top = 12.dp),
                    )
                }
            }
        }
        Spacer(Modifier.height(12.dp))
        if (state.catalogBusy) {
            LoadingBlock()
        } else if (state.catalogResults.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                state.catalogResults.forEach { CatalogItemRow(it) }
            }
        }
    }
}

@Composable
private fun Banner(text: String, color: androidx.compose.ui.graphics.Color) {
    Box(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(color.copy(alpha = 0.14f))
            .padding(12.dp),
    ) {
        Text(text, color = color, fontSize = 12.sp, lineHeight = 16.sp)
    }
}

@Composable
private fun LoadingBlock() {
    Box(Modifier.fillMaxWidth().height(120.dp), contentAlignment = Alignment.Center) {
        CircularProgressIndicator(color = GalaxyColors.Purple)
    }
}

@Composable
private fun EmptyState(status: String?, detail: String?) {
    GalaxyCard {
        SectionTitle("Sin perfil")
        Spacer(Modifier.height(8.dp))
        Text(
            when (status) {
                null -> "Introduce un UID y pulsa EXPLORAR PERFIL."
                "no_encontrado" -> "El UID no existe en ninguna region consultable."
                "no_consultado" -> "La consulta no se realizo."
                "error" -> "La consulta fallo."
                else -> "Estado: $status"
            },
            color = GalaxyColors.TextSecondary,
            fontSize = 13.sp,
        )
        if (!detail.isNullOrBlank()) {
            Spacer(Modifier.height(6.dp))
            Text(detail, color = GalaxyColors.TextMuted, fontSize = 11.sp, lineHeight = 15.sp)
        }
    }
}
