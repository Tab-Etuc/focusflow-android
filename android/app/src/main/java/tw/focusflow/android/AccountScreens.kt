package tw.focusflow.android

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import org.json.JSONObject

@Composable
fun Notifications(api:Api,role:String,go:(Destination)->Unit) {
    val op=rememberOperation()
    var changed by remember {mutableIntStateOf(0)}
    var title by remember {mutableStateOf("")}
    var body by remember {mutableStateOf("")}
    Page {
        Heading("通知中心")
        if(role=="admin") Section("系統公告") {
            Field("標題",title,{title=it});Field("內容",body,{body=it},lines=3)
            Action("發送公告",!op.busy && title.isNotBlank() && body.isNotBlank()){op.run("公告已發送"){
                api.json("/admin/announcements","POST",obj("title" to title,"body" to body));title="";body="";changed++
            }}
        }
        Remote(changed,{api.rows("/notifications","before")}){rows,refresh->
            Action("全部標為已讀",!op.busy){op.run{api.json("/notifications/read-all","POST");refresh()}}
            if(rows.isEmpty()) Empty()
            rows.forEach{row->
                Tile((if(row.isNull("read_at"))"未讀 · " else "")+row.string("title"),row.string("body")){
                    op.run {
                        api.json("/notifications/${row.optLong("id")}/read","POST")
                        refresh()
                        val course=row.optLong("course_id")
                        if(course>0) go(if(row.string("kind")=="video_ready" && role=="student") Destination("lesson",course,row.optLong("target_id")) else if(row.string("kind")=="short_rejected") Destination("assets",course) else Destination("course",course))
                    }
                }
            }
            OperationStatus(op)
        }
    }
}

@Composable
fun Profile(api:Api,onUpdated:(JSONObject)->Unit) {
    val op=rememberOperation()
    val context=LocalContext.current
    var changed by remember {mutableIntStateOf(0)}
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->uri?.let{
        op.run("頭像已更新"){api.multipart("/me/avatar","PUT",emptyMap(),listOf(readPart(context,it,"file",1024*1024)));changed++}
    }}
    Page {
        Heading("個人資料")
        Remote(changed,{api.json("/me/profile")}){profile,refresh->
            var name by remember(profile){mutableStateOf(profile.string("name"))}
            var email by remember(profile){mutableStateOf(profile.string("email"))}
            var current by remember {mutableStateOf("")}
            var password by remember {mutableStateOf("")}
            Section("帳號") {
                if(profile.optBoolean("has_avatar")) Remote("avatar-$changed",{api.bytes("/me/avatar")}){data,_->
                    val bitmap=remember(data){BitmapFactory.decodeByteArray(data,0,data.size)}
                    if(bitmap!=null) Image(bitmap.asImageBitmap(),"個人頭像",Modifier.size(96.dp))
                }
                LinkButton("變更頭像"){picker.launch(arrayOf("image/jpeg","image/png","image/webp"))}
                if(profile.optBoolean("has_avatar")) LinkButton("移除頭像"){op.run{api.json("/me/avatar","DELETE");changed++}}
                Text(roleNames[profile.string("role")].orEmpty())
                Field("姓名",name,{name=it})
                Field("Email",email,{email=it})
                Field("目前密碼（改 Email / 密碼時必填）",current,{current=it},true)
                Field("新密碼（選填）",password,{password=it},true)
                Action("儲存",!op.busy && name.isNotBlank() && email.isNotBlank()){op.run("個人資料已更新"){
                    val data=obj("name" to name,"email" to email)
                    if(current.isNotBlank()) data.put("current_password",current)
                    if(password.isNotBlank()) data.put("new_password",password)
                    val result=api.json("/me/profile","PATCH",data);current="";password="";onUpdated(result);changed++
                }}
                OperationStatus(op)
            }
        }
    }
}

fun qr(text:String):Bitmap {
    val matrix=QRCodeWriter().encode(text,BarcodeFormat.QR_CODE,512,512)
    val pixels=IntArray(512*512){i->if(matrix[i%512,i/512]) android.graphics.Color.BLACK else android.graphics.Color.WHITE}
    return Bitmap.createBitmap(pixels,512,512,Bitmap.Config.ARGB_8888)
}

@Composable
fun LineScreen(api:Api,course:Long) {
    val op=rememberOperation()
    val context=LocalContext.current
    var code by remember {mutableStateOf<JSONObject?>(null)}
    Page {
        Heading("LINE AI 助教","App 與 LINE 共用課程權限、對話及提問額度")
        Remote("line",{api.json("/line/binding")}){binding,refresh->
            Section("綁定狀態") {
                Text(if(binding.optBoolean("linked"))"已綁定" else "尚未綁定")
                if(!binding.isNull("course_id")) Text("目前課程：${binding.optLong("course_id")}")
                Action("產生 10 分鐘有效綁定碼",!op.busy){op.run{
                    code=api.json("/line/bind-code","POST",if(course>0)obj("course_id" to course) else obj())
                }}
                code?.let { value->
                    val message=value.string("message")
                    val link=value.string("url")
                    SelectionContainer{Text(message)}
                    if(link.isNotBlank()) {
                        val bitmap=remember(link){qr(link)}
                        Image(bitmap.asImageBitmap(),"LINE 綁定 QR Code",Modifier.size(220.dp))
                        Action("開啟 LINE"){context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(link)))}
                    } else Text("伺服器尚未設定 LINE 官方帳號網址，請將綁定訊息傳給已設定的官方帳號。")
                    LinkButton("複製綁定訊息"){(context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("LINE 綁定",message))}
                }
                LinkButton("重新確認綁定",refresh)
                if(binding.optBoolean("linked")) Action("解除綁定",!op.busy){op.run{api.json("/line/binding","DELETE");code=null;refresh()}}
                OperationStatus(op)
            }
        }
    }
}

@Composable
fun Reports(api:Api,role:String) {
    val context=LocalContext.current
    val op=rememberOperation()
    var changed by remember {mutableIntStateOf(0)}
    var category by remember {mutableStateOf("功能問題")}
    var severity by remember {mutableStateOf("medium")}
    var description by remember {mutableStateOf("")}
    var files by remember {mutableStateOf<List<Uri>>(emptyList())}
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()){files=it.take(3)}
    Page {
        Heading("問題回報")
        if(role!="admin") Section("新增回報") {
            Choice("類別",category,listOf("功能問題","影片播放","AI 回答","帳號權限","其他").associateWith{it}){category=it}
            Choice("影響程度",severity,mapOf("low" to "低","medium" to "中","high" to "高","critical" to "嚴重")){severity=it}
            Field("問題描述",description,{description=it},lines=4)
            LinkButton("選擇最多 3 張截圖（已選 ${files.size} 張）"){picker.launch(arrayOf("image/jpeg","image/png","image/webp"))}
            Action("送出",!op.busy && description.isNotBlank()){op.run("回報已送出"){
                val parts=files.map{readPart(context,it,"files",10*1024*1024)}
                api.multipart("/reports","POST",mapOf("category" to category,"severity" to severity,"description" to description),parts)
                files=emptyList();description="";changed++
            }}
            OperationStatus(op)
        }
        var filter by remember {mutableStateOf("")}
        if(role=="admin") Choice("篩選狀態",filter,mapOf("" to "全部","open" to "待處理","processing" to "處理中","resolved" to "已解決","closed" to "已關閉")){filter=it}
        Remote("$changed-$filter",{api.rows("/reports"+if(filter.isNotBlank())"?status=$filter" else "","before")}){rows,refresh->
            if(rows.isEmpty()) Empty()
            rows.forEach{ReportCard(api,role,it,refresh)}
        }
    }
}

@Composable
fun ReportCard(api:Api,role:String,row:JSONObject,refresh:()->Unit) {
    val op=rememberOperation()
    val id=row.optLong("id")
    var status by remember(row){mutableStateOf(row.string("status"))}
    var note by remember(row){mutableStateOf(row.string("note"))}
    var expanded by remember {mutableStateOf(false)}
    Section(row.string("category")+" · "+statusName(row.string("status"))) {
        Text(row.string("description"));Text(row.string("reporter")+" · "+row.string("severity"))
        if(row.string("note").isNotBlank()) Text("處理備註：${row.string("note")}")
        if(row.optInt("images")>0) LinkButton("查看截圖"){expanded=!expanded}
        if(expanded) Remote("report-$id",{api.json("/reports/$id")}){detail,_->
            val images=detail.optJSONArray("images")
            if(images!=null) for(i in 0 until images.length()) {
                val imageId=images.getLong(i)
                Remote(imageId,{api.bytes("/reports/$id/images/$imageId")}){data,_->
                    val bitmap=remember(data){BitmapFactory.decodeByteArray(data,0,data.size)}
                    if(bitmap!=null) Image(bitmap.asImageBitmap(),"問題截圖",Modifier.fillMaxWidth().heightIn(max=240.dp))
                }
            }
        }
        if(role=="admin") {
            Choice("處理狀態",status,mapOf("open" to "待處理","processing" to "處理中","resolved" to "已解決","closed" to "已關閉")){status=it}
            Field("備註",note,{note=it},lines=2)
            Action("更新",!op.busy){op.run{api.json("/reports/$id","PATCH",obj("status" to status,"note" to note));refresh()}}
            OperationStatus(op)
        }
    }
}

@Composable
fun Users(api:Api) {
    val op=rememberOperation()
    var name by remember {mutableStateOf("")}
    var email by remember {mutableStateOf("")}
    var pass by remember {mutableStateOf("")}
    var role by remember {mutableStateOf("teacher")}
    var search by remember {mutableStateOf("")}
    var query by remember {mutableStateOf("")}
    var changed by remember {mutableIntStateOf(0)}
    Page {
        Heading("使用者管理")
        Section("建立帳號") {
            Field("姓名",name,{name=it});Field("Email",email,{email=it});Field("初始密碼",pass,{pass=it},true)
            Choice("角色",role,roleNames){role=it}
            Action("建立",!op.busy && name.isNotBlank() && email.isNotBlank() && pass.length>=8){op.run("帳號已建立"){
                api.json("/admin/users","POST",obj("name" to name,"email" to email,"password" to pass,"role" to role));name="";email="";pass="";changed++
            }}
            OperationStatus(op)
        }
        Field("搜尋姓名或 Email",search,{search=it})
        Action("搜尋"){query=search}
        Remote("$changed-$query",{api.rows("/admin/users?limit=100&search="+encode(query))}){rows,refresh->
            if(rows.isEmpty()) Empty()
            rows.forEach{row->UserCard(api,row,refresh)}
        }
    }
}

@Composable
fun UserCard(api:Api,row:JSONObject,refresh:()->Unit) {
    val op=rememberOperation()
    var name by remember(row){mutableStateOf(row.string("name"))}
    var role by remember(row){mutableStateOf(row.string("role"))}
    var active by remember(row){mutableStateOf(row.optInt("active")==1)}
    Section(row.string("email")) {
        Field("姓名",name,{name=it})
        Choice("角色",role,roleNames){role=it}
        Row{Checkbox(active,{active=it});Text("啟用帳號",Modifier.padding(top=12.dp))}
        Action("儲存",!op.busy){op.run{api.json("/admin/users/${row.optLong("id")}","PATCH",obj("name" to name,"role" to role,"active" to active));refresh()}}
        OperationStatus(op)
    }
}
