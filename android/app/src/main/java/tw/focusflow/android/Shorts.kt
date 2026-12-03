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
import org.json.JSONObject

@Composable
fun Scripts(api:Api,course:Long) {
    val root="/courses/$course"
    val op=rememberOperation()
    var selected by remember {mutableLongStateOf(0L)}
    var updated by remember {mutableIntStateOf(0)}
    if(selected>0) {
        Column(Modifier.fillMaxSize()) {
            LinkButton("返回腳本清單"){selected=0}
            ScriptDetail(api,course,selected)
        }
    } else Page {
        Heading("AI 短影音腳本","以實際課程問題找出值得製作的主題")
        Remote("topics",{api.json(root+"/short-topics").items()}){rows,refresh->
            Section("候選主題") {
                if(rows.isEmpty()) Empty("尚無已回答的課程問題")
                rows.forEach{row->Tile(row.string("topic"),"${row.optInt("count")} 次提問"){
                    op.run("已產生腳本"){selected=api.json(root+"/short-scripts","POST",obj("topic" to row.string("topic"))).getLong("id");updated++}
                }}
                LinkButton("重新整理",refresh);OperationStatus(op)
            }
        }
        Remote(updated,{api.json(root+"/short-scripts").items()}){rows,refresh->
            Section("腳本紀錄") {
                if(rows.isEmpty()) Empty()
                rows.forEach{row->Tile(row.string("topic"),statusName(row.string("status"))+" · v"+row.optInt("current_version")){selected=row.getLong("id")}}
                LinkButton("更新",refresh)
            }
        }
    }
}

@Composable
fun ScriptDetail(api:Api,course:Long,id:Long) {
    val url="/courses/$course/short-scripts/$id"
    val op=rememberOperation()
    var feedback by remember {mutableStateOf("")}
    var mode by remember {mutableStateOf("narrative")}
    Page {
        Remote(id,{api.json(url)}){script,refresh->
            Heading(script.string("topic"),statusName(script.string("status")))
            val version=script.optInt("current_version")
            script.items("versions").forEach{row->
                Section("版本 ${row.optInt("version")}") {
                    val content=row.getJSONObject("content")
                    Text(content.string("title"),style=MaterialTheme.typography.titleLarge)
                    Text(content.string("hook"))
                    content.items("scenes").forEachIndexed{index,scene->
                        Text("第 ${index+1} 幕",color=Teal);Text(scene.string("narration"));Text("畫面：${scene.string("visual")}",style=MaterialTheme.typography.bodySmall)
                        Text("引用：${scene.optJSONArray("cited_ids")}")
                    }
                    var evidence by remember {mutableStateOf(false)}
                    LinkButton(if(evidence)"收合證據" else "查看凍結證據"){evidence=!evidence}
                    if(evidence) row.items("evidence").forEach{Text("#${it.optLong("id")} ${it.string("title")} ${timestamp(it.optLong("start_ms"))}\n${it.string("text")}")}
                    if(row.string("feedback").isNotBlank()) Text("修改意見：${row.string("feedback")}")
                }
            }
            if(script.string("status")=="draft") Section("審核") {
                Field("修改意見",feedback,{feedback=it},lines=3)
                Choice("修改方式",mode,mapOf("narrative" to "敘事重寫","retrieval" to "重新檢索")){mode=it}
                fun review(action:String){op.run("已更新"){
                    api.json(url+"/review","POST",obj("version" to version,"action" to action,"feedback" to feedback,"mode" to mode));feedback="";refresh()
                }}
                Action("要求修改",!op.busy && feedback.isNotBlank()){review("revise")}
                Action("核准目前版本",!op.busy){review("approve")}
                LinkButton("放棄腳本"){review("abandon")}
                OperationStatus(op)
            }
        }
    }
}

@Composable
fun Assets(api:Api,course:Long) {
    val root="/courses/$course"
    val context=LocalContext.current
    val op=rememberOperation()
    var scriptId by remember {mutableStateOf("")}
    var title by remember {mutableStateOf("")}
    var file by remember {mutableStateOf<Uri?>(null)}
    var disclose by remember {mutableStateOf(false)}
    var consent by remember {mutableStateOf(false)}
    var changed by remember {mutableIntStateOf(0)}
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){file=it}
    Page {
        Heading("短影音成品","上傳完成後，審核通過才會出現在學生短影音牆")
        Remote("approved",{api.json(root+"/short-scripts").items().filter{it.string("status")=="approved"}}){scripts,refresh->
            Section("上傳成品") {
                Choice("已核准腳本",scriptId,scripts.associate{it.optLong("id").toString() to it.string("topic")}){scriptId=it}
                Field("成品標題",title,{title=it})
                Action(if(file==null)"選擇 MP4" else "已選擇 MP4",!op.busy){picker.launch(arrayOf("video/mp4"))}
                Row{Checkbox(disclose,{disclose=it});Text("已揭露 AI 輔助製作",Modifier.padding(top=12.dp))}
                Row{Checkbox(consent,{consent=it});Text("同意上傳及發布至 YouTube",Modifier.padding(top=12.dp))}
                Action("建立成品",!op.busy && file!=null && scriptId.isNotBlank() && title.isNotBlank() && disclose && consent){op.run("成品已建立"){
                    val selected=scripts.first{it.optLong("id").toString()==scriptId}
                    val upload=api.upload(context,course,file!!)
                    api.json(root+"/short-scripts/$scriptId/assets","POST",obj("version" to selected.optInt("current_version"),"title" to title,"upload_id" to upload,"ai_disclosed" to true,"consent" to true))
                    file=null;title="";changed++
                }}
                OperationStatus(op);LinkButton("更新核准腳本",refresh)
            }
        }
        Remote(changed,{api.json(root+"/short-assets").items()}){assets,refresh->
            if(assets.isEmpty()) Empty()
            assets.forEach{asset->AssetCard(api,course,asset,refresh)}
            LinkButton("更新成品",refresh)
        }
    }
}

@Composable
fun AssetCard(api:Api,course:Long,asset:JSONObject,refresh:()->Unit) {
    val op=rememberOperation()
    val root="/courses/$course/short-assets/${asset.optLong("id")}"
    var reason by remember {mutableStateOf("")}
    var preview by remember {mutableStateOf(false)}
    Section(asset.string("title")) {
        val status=asset.string("status")
        Text(statusName(status));if(asset.string("error").isNotBlank()) Text(asset.string("error"))
        if(status=="upload_unknown") Text("上傳結果不確定，請先至 YouTube Studio 查核，避免重複上傳。")
        if(status in listOf("queued","upload_failed")) Action("上傳至 YouTube（不公開）",!op.busy){op.run{api.json(root+"/upload","POST");refresh()}}
        if(asset.string("youtube_id").isNotBlank()) {
            LinkButton(if(preview)"關閉預覽" else "預覽影片"){preview=!preview}
            if(preview) YoutubeVideo(api,asset.string("youtube_id"),vertical=true)
        }
        if(status=="uploaded") {
            val version=asset.optInt("review_version")
            Action("核准發布",!op.busy){op.run("已發布"){api.json(root+"/review","POST",obj("version" to version,"decision" to "approve"));refresh()}}
            Field("退回原因",reason,{reason=it})
            Action("退回",!op.busy && reason.isNotBlank()){op.run{api.json(root+"/review","POST",obj("version" to version,"decision" to "reject","reason" to reason));refresh()}}
        }
        if(asset.string("reason").isNotBlank()) Text("退回原因：${asset.string("reason")}")
        OperationStatus(op)
    }
}

@Composable
fun Shorts(api:Api) {
    var index by remember {mutableIntStateOf(0)}
    Page {
        Heading("短影音牆","探索你的課程精華")
        Remote("shorts",{api.rows("/shorts","cursor")}){rows,refresh->
            if(rows.isEmpty()) Empty("目前沒有已發布的短影音")
            else {
                val item=rows[index.coerceIn(0,rows.lastIndex)]
                key(item.optLong("id")) {
                    Section(item.string("title")) {
                        Text(item.string("course_name"))
                        YoutubeVideo(api,item.string("youtube_id"),vertical=true)
                        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){
                            TextButton(onClick={index--},enabled=index>0){Text("上一支")}
                            Text("${index+1} / ${rows.size}",Modifier.padding(top=12.dp))
                            TextButton(onClick={index++},enabled=index<rows.lastIndex){Text("下一支")}
                        }
                    }
                }
            }
            LinkButton("更新短影音"){index=0;refresh()}
        }
    }
}
