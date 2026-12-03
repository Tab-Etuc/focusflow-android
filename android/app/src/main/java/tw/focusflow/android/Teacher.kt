package tw.focusflow.android

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

@Composable
fun Roster(api:Api,course:Long) {
    val context=LocalContext.current
    val root="/courses/$course/enrollments"
    val op=rememberOperation()
    var email by remember {mutableStateOf("")}
    var results by remember {mutableStateOf<List<JSONObject>>(emptyList())}
    var invitation by remember {mutableStateOf("")}
    var changed by remember {mutableIntStateOf(0)}
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){ uri ->
        uri?.let { op.run("名單匯入完成"){results=api.multipart(root+"/import","POST",emptyMap(),listOf(readPart(context,it,"file",128*1024))).items();changed++} }
    }
    Page {
        Heading("修課名單")
        Section("新增學生") {
            Field("完整 Email",email,{email=it})
            Action("指派修課",!op.busy && email.isNotBlank()){op.run("已加入"){api.json(root,"POST",obj("email" to email));email="";changed++}}
            Action("匯入 CSV",!op.busy){picker.launch(arrayOf("text/*","application/csv","application/octet-stream"))}
            Text("欄位：name,email,student_id；每次最多 200 人。邀請碼請個別安全轉交。",style=MaterialTheme.typography.bodySmall)
            OperationStatus(op)
            results.forEach{row->Text("第 ${row.optInt("line")} 列：${row.string("status")} ${row.string("reason")} ${row.string("activation_code")}") }
            if(invitation.isNotBlank()) Text("新邀請碼：$invitation")
        }
        Remote(changed,{api.rows(root+"?limit=200")}) { rows,refresh ->
            if(rows.isEmpty()) Empty()
            rows.forEach { row->
                Section(row.string("name")) {
                    Text(row.string("email"));Text(if(row.optInt("active")==1)"修課中" else "已撤銷")
                    if(row.optInt("active")==1) {
                        LinkButton("撤銷修課"){op.run {api.json(root+"/${row.getLong("id")}","DELETE");refresh()}}
                        if(row.optInt("account_active")==0) LinkButton("重發邀請碼"){op.run{invitation=api.json(root+"/${row.getLong("id")}/invite","POST").getString("activation_code")}}
                    } else LinkButton("重新指派"){op.run{api.json(root,"POST",obj("email" to row.string("email")));refresh()}}
                }
            }
        }
    }
}

@Composable
fun ManageVideos(api:Api,course:Long) {
    val context=LocalContext.current
    val root="/courses/$course"
    val op=rememberOperation()
    var title by remember {mutableStateOf("")}
    var urls by remember {mutableStateOf("")}
    var files by remember {mutableStateOf<List<Uri>>(emptyList())}
    var consent by remember {mutableStateOf(false)}
    var batchId by remember {mutableLongStateOf(0L)}
    var before by remember {mutableStateOf<Long?>(null)}
    var uploadIssues by remember {mutableStateOf<List<String>>(emptyList())}
    var attach by remember {mutableStateOf("")}
    var changed by remember {mutableIntStateOf(0)}
    var fraction by remember {mutableFloatStateOf(0f)}
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()){ files=it.take(10) }
    Page {
        Heading("影片管理")
        Section("上傳與批次處理") {
            Field("影片名稱（選填）",title,{title=it})
            Field("YouTube 網址，每行一支",urls,{urls=it},lines=3)
            Action("選擇本機影片（最多 10 支）",!op.busy){picker.launch(arrayOf("video/*"))}
            Text("已選擇 ${files.size} 支影片")
            Row { Checkbox(consent,{consent=it});Text("我有權使用及處理這些教材",Modifier.padding(top=12.dp)) }
            if(op.busy) LinearProgressIndicator(progress={fraction},modifier=Modifier.fillMaxWidth())
            Action("建立批次",!op.busy && consent && (files.isNotEmpty()||urls.isNotBlank())) {op.run("批次已建立"){
                val links=urls.lines().map{it.trim()}.filter{it.isNotBlank()}
                require(files.size+links.size in 1..10){"每批最多 10 支影片"}
                require(title.length<=200 && links.all{it.length<=2048}){"影片名稱或網址過長"}
                val items=JSONArray()
                uploadIssues=emptyList()
                for((index,uri) in files.withIndex()) {
                    val name=title.ifBlank{runCatching {metadata(context,uri).name}.getOrDefault("影片 ${index+1}")}.take(200)
                    val id=try {
                        api.upload(context,course,uri){ p->withContext(Dispatchers.Main){fraction=p} }
                    } catch(cancel:CancellationException) {throw cancel}
                    catch(error:Exception) {
                        if(error is ApiException && error.status in listOf(401,403,404)) throw error
                        uploadIssues=uploadIssues+"$name：${error.displayMessage()}，請重新選取上傳"
                        "failed-upload"
                    }
                    items.put(obj("title" to name,"upload_id" to id,"authorized" to true))
                }
                links.forEach { url->items.put(obj("title" to title.ifBlank{url.take(200)},"youtube_url" to url,"authorized" to true)) }
                val batch=api.json(root+"/video-batches","POST",obj("items" to items))
                batchId=batch.getLong("id");before=null;files=emptyList();urls="";changed++
            }}
            OperationStatus(op)
            uploadIssues.forEach {Text(it,color=MaterialTheme.colorScheme.error)}
            Remote("batches-$changed-$before",{api.json(root+"/video-batches?limit=20"+(before?.let{"&before=$it"} ?: ""))}){page,refresh->
                if(page.items().isEmpty()) Empty("尚無上傳批次")
                page.items().forEach {batch->
                    LinkButton("批次 #${batch.getLong("id")} · ${statusName(batch.string("status"))}（${batch.optInt("item_count")} 支）"){batchId=batch.getLong("id")}
                }
                if(!page.isNull("next_cursor")) LinkButton("較早批次"){before=page.getLong("next_cursor")}
                if(before!=null) LinkButton("最新批次"){before=null}
                LinkButton("重新整理批次",refresh)
            }
            if(batchId>0) Remote("batch-$batchId-$changed",{api.json(root+"/video-batches/$batchId")}){batch,refresh ->
                val status=batch.string("status")
                Text("批次 #$batchId：${statusName(status)}")
                batch.items().forEach{Text("${it.string("title")}：${statusName(it.string("status"))} ${it.string("error")}") }
                LaunchedEffect(batch) {
                    if(status in listOf("queued","processing")) {delay(3000);refresh()}
                }
                LinkButton("更新批次狀態"){refresh();changed++}
            }
        }
        Section("掛載既有影片") {
            Field("影片 ID",attach,{attach=it})
            Action("掛載",!op.busy && attach.toLongOrNull()!=null){op.run("已掛載"){api.json(root+"/videos/${attach.toLong()}/attach","POST");changed++}}
        }
        Remote("videos-$changed",{api.rows(root+"/videos?limit=100")}){videos,refresh ->
            LinkButton("更新影片",refresh)
            if(videos.isEmpty()) Empty()
            videos.forEach{v->VideoAdmin(api,course,v,refresh)}
        }
    }
}

@Composable
fun VideoAdmin(api:Api,course:Long,video:JSONObject,refresh:()->Unit) {
    val context=LocalContext.current
    val id=video.getLong("id")
    val root="/courses/$course/videos/$id"
    var caption by remember {mutableStateOf("")}
    var duration by remember {mutableStateOf((video.optLong("duration_ms")/1000).takeIf{it>0}?.toString() ?: "")}
    var confirm by remember {mutableStateOf("")}
    val op=rememberOperation()
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->uri?.let{op.run{
        caption=readPart(context,it,"file",2_000_000).bytes.toString(Charsets.UTF_8)
    }}}
    Section(video.string("title")) {
        Text("ID：$id · ${statusName(video.string("status"))}")
        if(video.string("error").isNotBlank()) Text(video.string("error"))
        if(video.string("status")=="failed") Action("重新處理",!op.busy){op.run{api.json(root+"/retry","POST");refresh()}}
        Field("影片總秒數",duration,{duration=it})
        Field("SRT / VTT 字幕",caption,{caption=it},lines=3)
        LinkButton("匯入字幕檔"){picker.launch(arrayOf("text/*","application/octet-stream"))}
        Action("儲存字幕並重建索引",!op.busy && caption.isNotBlank() && (duration.toLongOrNull()?:0)>0){op.run{
            api.json(root+"/captions","PUT",obj("content" to caption,"duration_ms" to duration.toLong()*1000));refresh()
        }}
        if(video.string("source_kind")=="local" && video.string("status")=="completed") {
            var youtubeConsent by remember {mutableStateOf(false)}
            var aiDisclosed by remember {mutableStateOf(false)}
            Remote("youtube-$id",{api.json(root+"/youtube")}){status,reload->
                Text("YouTube："+statusName(status.string("status")))
                if(status.string("status") in listOf("not_uploaded","upload_failed")) {
                    Row {Checkbox(youtubeConsent,{youtubeConsent=it});Text("我同意不公開上傳；持連結者可能觀看。",Modifier.padding(top=12.dp))}
                    Row {Checkbox(aiDisclosed,{aiDisclosed=it});Text("含需揭露的 AI 合成內容",Modifier.padding(top=12.dp))}
                    Action("上傳至 YouTube",!op.busy && youtubeConsent){op.run{
                        api.json(root+"/youtube","POST",obj("consent" to true,"ai_disclosed" to aiDisclosed));reload()
                    }}
                } else if(status.string("youtube_id").isNotBlank()) Text("影片 ID："+status.string("youtube_id"))
                if(status.string("status")=="upload_unknown") Text("請先到 YouTube Studio 確認上傳結果。")
                LinkButton("更新 YouTube 狀態",reload)
            }
        }
        LinkButton("解除掛載"){confirm="detach"}
        LinkButton("永久刪除影片"){confirm="delete"}
        if(confirm.isNotBlank()) {
            val action=confirm
            Confirm(if(action=="delete")"永久刪除影片" else "解除掛載","請確認此項操作。",{confirm=""}) {
                op.run {api.json(root+if(action=="detach")"/attach" else "","DELETE");refresh()}
            }
        }
        OperationStatus(op)
    }
}
