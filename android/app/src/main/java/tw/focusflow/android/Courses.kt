package tw.focusflow.android

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import org.json.JSONObject

@Composable
fun CourseEditor(api:Api,course:JSONObject?,after:()->Unit) {
    var name by remember(course) { mutableStateOf(course?.string("name") ?: "") }
    var description by remember(course) { mutableStateOf(course?.string("description") ?: "") }
    var status by remember(course) { mutableStateOf(course?.string("status") ?: "draft") }
    val op=rememberOperation()
    Section(if(course==null)"建立課程" else "編輯課程") {
        Field("名稱",name,{name=it});Field("課程說明",description,{description=it},lines=3)
        Choice("狀態",status,mapOf("draft" to "草稿","published" to "發布","archived" to "封存")){status=it}
        Action("儲存",!op.busy && name.isNotBlank()) { op.run("已儲存") {
            api.json(if(course==null)"/courses" else "/courses/${course.getLong("id")}",if(course==null)"POST" else "PUT",
                obj("name" to name,"description" to description,"status" to status));if(course==null){name="";description=""};after()
        }}
        OperationStatus(op)
    }
}

@Composable
fun Courses(api:Api,role:String,go:(Destination)->Unit) {
    Page {
        Heading(if(role=="student")"我的課程" else "課程管理","選擇課程以進入工作區")
        Remote("courses",{api.rows("/courses?limit=100")}){ rows,refresh ->
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween,verticalAlignment=Alignment.CenterVertically) {
                Text("${rows.size} 門課程",style=MaterialTheme.typography.labelLarge,color=MaterialTheme.colorScheme.onSurfaceVariant)
                LinkButton("重新整理",refresh)
            }
            if(rows.isEmpty()) Empty()
            rows.forEach { row -> CourseTile(row) {go(Destination("course",row.getLong("id")))} }
            if(role!="student") CourseEditor(api,null,refresh)
        }
    }
}

@Composable
private fun CourseTile(course: JSONObject, open: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(role=Role.Button,onClick=open),shape=RoundedCornerShape(22.dp),
        colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surface),border=BorderStroke(1.dp,FlowLine)) {
        Row(Modifier.padding(16.dp),horizontalArrangement=Arrangement.spacedBy(14.dp),verticalAlignment=Alignment.CenterVertically) {
            Box(Modifier.size(64.dp).clip(RoundedCornerShape(16.dp)).background(FlowMint),contentAlignment=Alignment.Center) {
                FlowIcon(FlowGlyph.BOOK,Modifier.size(32.dp),FlowDeep)
            }
            Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                StatusPill(statusName(course.string("status")),course.string("status")=="published")
                Text(course.string("name"),style=MaterialTheme.typography.titleLarge)
                if(course.string("description").isNotBlank()) Text(course.string("description"),style=MaterialTheme.typography.bodySmall,
                    color=MaterialTheme.colorScheme.onSurfaceVariant,maxLines=2,overflow=androidx.compose.ui.text.style.TextOverflow.Ellipsis)
            }
            FlowIcon(FlowGlyph.ARROW,Modifier.size(18.dp),MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
fun Course(api:Api,role:String,id:Long,go:(Destination)->Unit) {
    var deleted by remember { mutableStateOf(false) }
    var confirm by remember { mutableStateOf(false) }
    val op=rememberOperation()
    Page {
        if(deleted) Heading("課程已刪除") else Remote(id,{api.json("/courses/$id")}) { course,refresh ->
            FlowHero("COURSE / ${statusName(course.string("status"))}",course.string("name"),
                course.string("description").ifBlank { "課程教材與 AI 學習空間" })
            if(role=="student") {
                Remote("progress-$id",{api.json("/courses/$id/progress")}){ progress,reload ->
                    Section("學習進度") {
                        val percent=progress.optDouble("percent",0.0).coerceIn(0.0,100.0)
                        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween,verticalAlignment=Alignment.CenterVertically) {
                            Text("${percent.toInt()}%",style=MaterialTheme.typography.headlineMedium,color=FlowDeep)
                            Text("${progress.optInt("completed")} / ${progress.optInt("total")} 支影片",style=MaterialTheme.typography.bodySmall)
                        }
                        LinearProgressIndicator(progress={percent.toFloat()/100f},modifier=Modifier.fillMaxWidth().height(8.dp),
                            trackColor=FlowMint,drawStopIndicator={})
                        LinkButton("更新進度",reload)
                    }
                }
                Remote("videos-$id",{api.rows("/courses/$id/videos?limit=100")}) { videos,reload ->
                    if(videos.isEmpty()) Empty("本課程尚無可觀看影片")
                    Text("課程影片",style=MaterialTheme.typography.titleLarge)
                    videos.forEachIndexed { index,v -> Tile(v.string("title"),"第 ${index+1} 部 · ${timestamp(v.optLong("duration_ms"))}",FlowGlyph.PLAY) {go(Destination("lesson",id,v.getLong("id")))} }
                    LinkButton("重新載入影片",reload)
                }
                FeatureGrid(listOf(
                    FlowFeature("課程 AI 助教","瀏覽對話與提問",FlowGlyph.SPARK,Destination("lesson",id)),
                    FlowFeature("LINE 課程綁定","掃描課程 QR Code",FlowGlyph.CHAT,Destination("line",id))
                ),go)
            } else {
                Text("課程工具",style=MaterialTheme.typography.titleLarge)
                FeatureGrid(listOf(
                    FlowFeature("修課名單","新增、匯入及撤銷學生",FlowGlyph.USERS,Destination("roster",id)),
                    FlowFeature("影片管理","上傳、字幕及批次",FlowGlyph.PLAY,Destination("videos",id)),
                    FlowFeature("AI 短影音腳本","主題、證據及審核",FlowGlyph.SPARK,Destination("scripts",id)),
                    FlowFeature("短影音成品","AI 生成、預覽及發布",FlowGlyph.CHECK,Destination("assets",id))
                ),go)
                CourseEditor(api,course,refresh)
                OfflinePolicyPanel(api,id)
                Action("清除 FAQ 快取",!op.busy){op.run("已清除"){api.json("/courses/$id/faq","DELETE")}}
                LinkButton("刪除課程"){confirm=true}
                if(confirm) Confirm("刪除課程","這會移除課程修課關係與短影音資料。",{confirm=false}) {
                    op.run {api.json("/courses/$id","DELETE");deleted=true}
                }
                OperationStatus(op)
            }
        }
    }
}
