package tw.focusflow.android

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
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
            LinkButton("重新整理",refresh)
            if(rows.isEmpty()) Empty()
            rows.forEach { row -> Tile(row.string("name"),row.string("description").ifBlank {statusName(row.string("status"))}) {go(Destination("course",row.getLong("id")))} }
            if(role!="student") CourseEditor(api,null,refresh)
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
            Heading(course.string("name"),course.string("description"))
            if(role=="student") {
                Remote("progress-$id",{api.json("/courses/$id/progress")}){ progress,reload ->
                    Section("學習進度") {
                        Text("${progress.optInt("completed")} / ${progress.optInt("total")} 支影片")
                        LinearProgressIndicator(progress={progress.optDouble("percent",0.0).toFloat().coerceIn(0f,100f)/100f},modifier=Modifier.fillMaxWidth())
                        LinkButton("更新進度",reload)
                    }
                }
                Remote("videos-$id",{api.rows("/courses/$id/videos?limit=100")}) { videos,reload ->
                    if(videos.isEmpty()) Empty("本課程尚無可觀看影片")
                    videos.forEach { v -> Tile(v.string("title"),timestamp(v.optLong("duration_ms"))) {go(Destination("lesson",id,v.getLong("id")))} }
                    LinkButton("重新載入影片",reload)
                }
                Tile("課程 AI 助教","瀏覽對話或提出問題"){go(Destination("lesson",id))}
                Tile("LINE 課程綁定","掃描課程 QR Code"){go(Destination("line",id))}
            } else {
                Tile("修課名單","新增、匯入、撤銷學生"){go(Destination("roster",id))}
                Tile("影片管理","上傳、批次狀態、字幕與掛載"){go(Destination("videos",id))}
                Tile("AI 短影音腳本","主題、證據與版本審核"){go(Destination("scripts",id))}
                Tile("短影音成品","上傳、預覽及發布審核"){go(Destination("assets",id))}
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
