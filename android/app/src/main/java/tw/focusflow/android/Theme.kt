package tw.focusflow.android

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val CanvasWhite = Color(0xFFFCFCFA)
val FlowBackground = Color(0xFFF3F5F1)
val FlowLine = Color(0xFFDBE4DE)
val FlowMint = Color(0xFFE1F0E8)
val FlowDeep = Color(0xFF16463E)
private val FlowLime = Color(0xFFD9F2AE)

@Composable
fun FocusFlowTheme(content: @Composable () -> Unit) {
    val typography = Typography()
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = Teal, onPrimary = Color.White,
            primaryContainer = FlowMint, onPrimaryContainer = FlowDeep,
            secondary = Color(0xFF526B60), secondaryContainer = FlowMint,
            tertiary = Color(0xFF755A26), tertiaryContainer = Color(0xFFFFEDC4),
            background = FlowBackground, onBackground = Ink,
            surface = CanvasWhite, onSurface = Ink,
            surfaceVariant = Color(0xFFE7ECE6), onSurfaceVariant = Color(0xFF52645A),
            outline = Color(0xFF788D80), outlineVariant = FlowLine
        ),
        typography = typography.copy(
            headlineLarge = typography.headlineLarge.copy(fontWeight = FontWeight.Bold, lineHeight = 40.sp),
            headlineMedium = typography.headlineMedium.copy(fontWeight = FontWeight.Bold, lineHeight = 35.sp),
            titleLarge = typography.titleLarge.copy(fontWeight = FontWeight.SemiBold),
            titleMedium = typography.titleMedium.copy(fontWeight = FontWeight.SemiBold),
            bodyLarge = typography.bodyLarge.copy(lineHeight = 26.sp),
            bodyMedium = typography.bodyMedium.copy(lineHeight = 23.sp),
            labelLarge = typography.labelLarge.copy(fontWeight = FontWeight.SemiBold)
        ),
        shapes = Shapes(
            extraSmall = RoundedCornerShape(8.dp), small = RoundedCornerShape(12.dp),
            medium = RoundedCornerShape(16.dp), large = RoundedCornerShape(22.dp),
            extraLarge = RoundedCornerShape(28.dp)
        ),
        content = content
    )
}

enum class FlowGlyph { HOME, BOOK, PLAY, CHAT, BELL, USER, NOTE, DOWNLOAD, REPORT, USERS, SPARK, ARROW, CHECK, SETTINGS }

@Composable
fun FlowIcon(glyph: FlowGlyph, modifier: Modifier = Modifier.size(24.dp), tint: Color = Teal) {
    Canvas(modifier) {
        val u = size.minDimension / 24f
        val stroke = 1.8f * u
        fun point(x: Float, y: Float) = Offset(x * u, y * u)
        fun line(x1: Float, y1: Float, x2: Float, y2: Float) =
            drawLine(tint, point(x1,y1), point(x2,y2), stroke, StrokeCap.Round)
        fun rect(x: Float, y: Float, w: Float, h: Float, r: Float = 2f) =
            drawRoundRect(tint, point(x,y), Size(w*u,h*u), CornerRadius(r*u), style = Stroke(stroke))
        fun circle(x: Float,y: Float,r: Float) = drawCircle(tint,r*u,point(x,y),style=Stroke(stroke))
        fun path(vararg coords: Float, closed: Boolean = false) {
            val p = Path().apply {
                moveTo(coords[0]*u, coords[1]*u)
                for(i in 2 until coords.size step 2) lineTo(coords[i]*u,coords[i+1]*u)
                if(closed) close()
            }
            drawPath(p,tint,style=Stroke(stroke,cap=StrokeCap.Round))
        }
        when(glyph) {
            FlowGlyph.HOME -> { path(3f,11f,12f,3f,21f,11f); path(6f,10f,6f,21f,10f,21f,10f,15f,14f,15f,14f,21f,18f,21f,18f,10f) }
            FlowGlyph.BOOK -> { rect(3f,4f,18f,16f,2f); line(12f,4f,12f,20f); line(6f,8f,9f,8f); line(15f,8f,18f,8f) }
            FlowGlyph.PLAY -> { rect(3f,5f,18f,14f,3f); path(10f,9f,15f,12f,10f,15f,closed=true) }
            FlowGlyph.CHAT -> { path(4f,4f,20f,4f,20f,16f,10f,16f,5f,20f,5f,16f,4f,16f,closed=true); line(8f,9f,16f,9f); line(8f,12f,13f,12f) }
            FlowGlyph.BELL -> { path(5f,17f,7f,13f,7f,8f,9f,5f,15f,5f,17f,8f,17f,13f,19f,17f,closed=true); line(10f,21f,14f,21f) }
            FlowGlyph.USER -> { circle(12f,7f,4f); path(4f,21f,4f,18f,7f,15f,17f,15f,20f,18f,20f,21f) }
            FlowGlyph.NOTE -> { rect(5f,3f,14f,18f); line(9f,8f,15f,8f); line(9f,12f,15f,12f); line(9f,16f,13f,16f) }
            FlowGlyph.DOWNLOAD -> { line(12f,3f,12f,15f); path(7f,10f,12f,15f,17f,10f); path(4f,16f,4f,21f,20f,21f,20f,16f) }
            FlowGlyph.REPORT -> { rect(4f,3f,16f,18f); line(12f,7f,12f,12f); drawCircle(tint,u,point(12f,16f)) }
            FlowGlyph.USERS -> { circle(9f,7f,3f); path(2f,20f,2f,16f,5f,13f,13f,13f,16f,16f,16f,20f); circle(17f,8f,2.5f); path(18f,14f,22f,17f,22f,20f) }
            FlowGlyph.SPARK -> { path(12f,2f,14.5f,9.5f,22f,12f,14.5f,14.5f,12f,22f,9.5f,14.5f,2f,12f,9.5f,9.5f,closed=true) }
            FlowGlyph.ARROW -> path(9f,6f,15f,12f,9f,18f)
            FlowGlyph.CHECK -> path(4f,12f,9f,17f,20f,6f)
            FlowGlyph.SETTINGS -> { circle(12f,12f,4f); line(12f,2f,12f,6f); line(12f,18f,12f,22f); line(2f,12f,6f,12f); line(18f,12f,22f,12f) }
        }
    }
}

@Composable
fun BrandMark(size: Int = 38) {
    Box(Modifier.size(size.dp).clip(RoundedCornerShape((size * .27f).dp)).background(FlowDeep), contentAlignment = Alignment.Center) {
        FlowIcon(FlowGlyph.SPARK, Modifier.size((size * .62f).dp), FlowLime)
    }
}

@Composable
fun FlowHero(kicker: String, title: String, subtitle: String, content: @Composable ColumnScope.() -> Unit = {}) {
    Card(shape = RoundedCornerShape(26.dp), colors = CardDefaults.cardColors(containerColor = FlowDeep)) {
        Box(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(FlowDeep, Color(0xFF246D5A))))) {
            Canvas(Modifier.matchParentSize()) {
                val radius = size.width * .35f
                for (i in 0..3) drawCircle(FlowLime.copy(alpha=.11f), radius+i*18.dp.toPx(),
                    Offset(size.width*.96f, size.height*.04f), style=Stroke(1.dp.toPx()))
            }
            Column(Modifier.padding(22.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(kicker, color=FlowLime, style=MaterialTheme.typography.labelMedium, fontWeight=FontWeight.Bold, letterSpacing=1.sp)
                Text(title, modifier=Modifier.semantics { heading() }, color=Color.White, style=MaterialTheme.typography.headlineMedium)
                Text(subtitle, color=Color(0xFFE0F0E7), style=MaterialTheme.typography.bodyMedium)
                content()
            }
        }
    }
}

data class FlowFeature(val title: String, val description: String, val glyph: FlowGlyph, val destination: Destination)

@Composable
fun FeatureGrid(features: List<FlowFeature>, go: (Destination) -> Unit) {
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val columns = if (maxWidth < 310.dp || LocalDensity.current.fontScale > 1.3f) 1 else 2
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            features.chunked(columns).forEach { pair ->
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    pair.forEach { feature ->
                        Card(
                            modifier = Modifier.weight(1f).fillMaxHeight().heightIn(min = 140.dp)
                                .clickable(role = Role.Button) { go(feature.destination) },
                            shape = RoundedCornerShape(20.dp),
                            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                            border = androidx.compose.foundation.BorderStroke(1.dp, FlowLine)
                        ) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                                    Box(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(FlowMint), contentAlignment = Alignment.Center) {
                                        FlowIcon(feature.glyph, Modifier.size(22.dp))
                                    }
                                    FlowIcon(FlowGlyph.ARROW, Modifier.size(17.dp), MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                                Text(feature.title, style = MaterialTheme.typography.titleMedium)
                                Text(feature.description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                    if (pair.size < columns) Spacer(Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
fun MetricRow(metrics: List<Pair<String, String>>) {
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val columns = if (maxWidth < 280.dp || LocalDensity.current.fontScale > 1.5f) 1 else 2
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            metrics.chunked(columns).forEach { pair ->
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    pair.forEach { (label, value) ->
                        Surface(
                            Modifier.weight(1f).fillMaxHeight(), shape = RoundedCornerShape(18.dp),
                            color = MaterialTheme.colorScheme.surface, border = androidx.compose.foundation.BorderStroke(1.dp, FlowLine)
                        ) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                                Text(value, style = MaterialTheme.typography.headlineMedium, color = FlowDeep)
                                Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                    if (pair.size < columns) Spacer(Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
fun StatusPill(label: String, positive: Boolean = false) {
    Surface(shape=RoundedCornerShape(20.dp),color=if(positive)FlowMint else MaterialTheme.colorScheme.surfaceVariant) {
        Text(label,Modifier.padding(horizontal=10.dp,vertical=5.dp),
            style=MaterialTheme.typography.labelSmall,color=if(positive)FlowDeep else MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
