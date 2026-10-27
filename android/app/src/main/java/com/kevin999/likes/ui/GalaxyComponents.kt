package com.kevin999.likes.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import androidx.compose.ui.platform.LocalContext
import com.kevin999.likes.data.CatalogItemDto
import com.kevin999.likes.data.EquippedItemDto
import com.kevin999.likes.data.FieldDto
import com.kevin999.likes.data.OutfitPreview
import com.kevin999.likes.data.OutfitPreviewKind
import com.kevin999.likes.data.ProfileFullDto
import com.kevin999.likes.ui.theme.GalaxyColors
import com.kevin999.likes.ui.theme.statusLabel

/**
 * Shared GALAXY components.
 *
 * Two rules run through all of them:
 *
 * 1. An unknown value is rendered as "sin dato" with its status, never as a
 *    zero or a blank that reads like a real value.
 * 2. Any image the app did not receive from a verified source is shown as a
 *    placeholder, not as a fabricated asset.
 */

@Composable
fun GalaxyCard(
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = GalaxyColors.Surface),
        shape = RoundedCornerShape(16.dp),
    ) {
        Column(Modifier.padding(16.dp)) { content() }
    }
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier) {
    Text(
        text = text.uppercase(),
        color = GalaxyColors.Purple,
        fontSize = 12.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = 1.2.sp,
        modifier = modifier,
    )
}

/**
 * A labelled value with its status.
 *
 * When the field is not known the value line shows "sin dato" in muted text and
 * the status chip explains why (ausente / privado / no consultado). This is the
 * component that keeps the app from implying data it does not have.
 */
@Composable
fun FieldRow(label: String, field: FieldDto?, modifier: Modifier = Modifier) {
    val known = field?.isKnown == true
    val text = field?.asText()
    Row(
        modifier = modifier.fillMaxWidth().padding(vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            label,
            color = GalaxyColors.TextMuted,
            fontSize = 13.sp,
            modifier = Modifier.weight(1f),
        )
        if (known && text != null) {
            Text(
                text,
                color = GalaxyColors.TextPrimary,
                fontSize = 14.sp,
                fontWeight = FontWeight.SemiBold,
                textAlign = TextAlign.End,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1.4f),
            )
        } else {
            Column(horizontalAlignment = Alignment.End, modifier = Modifier.weight(1.4f)) {
                Text(
                    "sin dato",
                    color = GalaxyColors.TextMuted,
                    fontSize = 14.sp,
                    textAlign = TextAlign.End,
                )
                Text(
                    statusLabel(field?.status ?: "no_consultado"),
                    color = GalaxyColors.statusColor(field?.status ?: "no_consultado"),
                    fontSize = 10.sp,
                    textAlign = TextAlign.End,
                )
            }
        }
    }
}

/** A compact statistic card used on the Resumen and Estadisticas tabs. */
@Composable
fun StatCard(
    label: String,
    field: FieldDto?,
    accent: Color = GalaxyColors.Blue,
    modifier: Modifier = Modifier,
) {
    val known = field?.isKnown == true
    Card(
        modifier = modifier,
        colors = CardDefaults.cardColors(containerColor = GalaxyColors.SurfaceAlt),
        shape = RoundedCornerShape(14.dp),
    ) {
        Column(Modifier.padding(12.dp)) {
            Text(label, color = GalaxyColors.TextMuted, fontSize = 11.sp, maxLines = 2)
            Spacer(Modifier.height(6.dp))
            if (known) {
                Text(
                    field?.asText() ?: "-",
                    color = accent,
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            } else {
                Text("sin dato", color = GalaxyColors.TextMuted, fontSize = 13.sp)
            }
        }
    }
}

/**
 * Item icon with a fallback.
 *
 * When [url] is null we render a labelled placeholder. We never substitute a
 * different item's icon or a generic game asset, because either would mislead
 * the user about what the player has equipped.
 */
@Composable
fun ItemIcon(
    url: String?,
    label: String,
    modifier: Modifier = Modifier,
    size: Int = 64,
) {
    Box(
        modifier = modifier
            .size(size.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(GalaxyColors.SurfaceHigh),
        contentAlignment = Alignment.Center,
    ) {
        if (url.isNullOrBlank()) {
            Text(
                "sin\nimagen",
                color = GalaxyColors.TextMuted,
                fontSize = 9.sp,
                textAlign = TextAlign.Center,
                lineHeight = 11.sp,
            )
        } else {
            AsyncImage(
                model = ImageRequest.Builder(LocalContext.current)
                    .data(url)
                    .crossfade(true)
                    .build(),
                contentDescription = label,
                contentScale = ContentScale.Fit,
                modifier = Modifier.fillMaxSize().padding(4.dp),
            )
        }
    }
}

/**
 * The outfit preview card — the centrepiece of the Equipamiento tab.
 *
 * It renders exactly one of three things and always states which:
 *
 * * a real render from a verified service ([OutfitPreviewKind.RENDER]);
 * * a labelled composition of catalog icons ([OutfitPreviewKind.ICON_COMPOSITION]);
 * * an explicit "no images" message ([OutfitPreviewKind.NONE]).
 *
 * The disclaimer is always visible. Presenting the composition as an official
 * render would be the easiest way to deceive someone with this screen, so the
 * text is not optional.
 */
@Composable
fun OutfitPreviewCard(preview: OutfitPreview?, modifier: Modifier = Modifier) {
    GalaxyCard(modifier = modifier) {
        SectionTitle("Conjunto equipado")
        Spacer(Modifier.height(10.dp))

        if (preview == null) {
            Text(
                "Consulta un perfil para ver el conjunto.",
                color = GalaxyColors.TextMuted,
                fontSize = 13.sp,
            )
            return@GalaxyCard
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(1f)
                .clip(RoundedCornerShape(14.dp))
                .background(
                    Brush.verticalGradient(
                        listOf(GalaxyColors.SurfaceHigh, GalaxyColors.Background)
                    )
                ),
            contentAlignment = Alignment.Center,
        ) {
            when (preview.kind) {
                OutfitPreviewKind.RENDER -> AsyncImage(
                    model = preview.renderUrl,
                    contentDescription = "Conjunto equipado",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize().padding(8.dp),
                )

                OutfitPreviewKind.ICON_COMPOSITION -> LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    contentPadding = PaddingValues(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    items(preview.pieces, key = { it.slot + it.itemId }) { piece ->
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            ItemIcon(
                                url = piece.imageUrl,
                                label = piece.name ?: piece.itemId,
                                size = 72,
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                piece.slot,
                                color = GalaxyColors.TextSecondary,
                                fontSize = 10.sp,
                            )
                        }
                    }
                }

                OutfitPreviewKind.NONE -> Text(
                    "Sin imagenes para este conjunto.",
                    color = GalaxyColors.TextMuted,
                    fontSize = 13.sp,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.padding(16.dp),
                )
            }
        }

        Spacer(Modifier.height(10.dp))
        Text(
            preview.disclaimer,
            color = GalaxyColors.TextMuted,
            fontSize = 11.sp,
            lineHeight = 15.sp,
        )
    }
}

/** One equipped piece, tappable to reveal its catalog details. */
@Composable
fun EquippedPieceCard(
    item: EquippedItemDto,
    expanded: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = GalaxyColors.SurfaceAlt),
        shape = RoundedCornerShape(14.dp),
        onClick = onClick,
    ) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            ItemIcon(url = item.imageUrl, label = item.name ?: item.itemId, size = 56)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    item.name ?: "Objeto desconocido",
                    color = if (item.name != null) GalaxyColors.TextPrimary else GalaxyColors.TextMuted,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    "ID ${item.itemId} · ${item.slot}",
                    color = GalaxyColors.TextMuted,
                    fontSize = 11.sp,
                )
                if (expanded) {
                    Spacer(Modifier.height(6.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (item.rarity != null) {
                            Text(
                                item.rarity,
                                color = GalaxyColors.rarityColor(item.rarity),
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold,
                            )
                            Spacer(Modifier.width(8.dp))
                        }
                        Text(
                            item.category ?: "categoria desconocida",
                            color = GalaxyColors.TextMuted,
                            fontSize = 11.sp,
                        )
                    }
                    if (!item.catalogKnown) {
                        Text(
                            "No figura en el catalogo local.",
                            color = GalaxyColors.Warning,
                            fontSize = 10.sp,
                        )
                    }
                }
            }
        }
    }
}

/** A catalog search result row. */
@Composable
fun CatalogItemRow(item: CatalogItemDto, modifier: Modifier = Modifier) {
    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = GalaxyColors.SurfaceAlt),
        shape = RoundedCornerShape(12.dp),
    ) {
        Row(Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
            ItemIcon(url = item.imageUrl, label = item.name ?: item.itemId, size = 48)
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    item.name ?: "Objeto ${item.itemId}",
                    color = GalaxyColors.TextPrimary,
                    fontSize = 13.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    "${item.itemId} · ${item.slot}",
                    color = GalaxyColors.TextMuted,
                    fontSize = 10.sp,
                )
            }
            item.rarity?.let {
                Text(
                    it,
                    color = GalaxyColors.rarityColor(it),
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Bold,
                )
            }
        }
    }
}

/**
 * Profile header: avatar, nickname, UID, region and the sample-data badge.
 */
@Composable
fun ProfileHeader(profile: ProfileFullDto, isRealData: Boolean, modifier: Modifier = Modifier) {
    GalaxyCard(modifier = modifier) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            val avatarUrl = profile.equipped.firstOrNull { it.slot == "avatar" }?.imageUrl
            ItemIcon(url = avatarUrl, label = "Avatar", size = 64)
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    profile.basic["nickname"]?.asText() ?: "Sin apodo",
                    color = GalaxyColors.TextPrimary,
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    "UID ${profile.uid}",
                    color = GalaxyColors.TextSecondary,
                    fontSize = 13.sp,
                )
                Text(
                    "Region ${profile.basic["region"]?.asText() ?: "desconocida"}",
                    color = GalaxyColors.TextMuted,
                    fontSize = 12.sp,
                )
            }
        }
        if (!isRealData) {
            Spacer(Modifier.height(10.dp))
            Box(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(GalaxyColors.Warning.copy(alpha = 0.15f))
                    .padding(10.dp),
            ) {
                Text(
                    "Datos de EJEMPLO. Esta fuente no devuelve perfiles reales; " +
                        "no lo presentes como un jugador real.",
                    color = GalaxyColors.Warning,
                    fontSize = 11.sp,
                    lineHeight = 15.sp,
                )
            }
        }
    }
}
