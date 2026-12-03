package tw.focusflow.android

import android.os.Bundle
import java.io.IOException
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.BackHandler
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONObject

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val store=SessionStore(this)
        setContent {
            MaterialTheme(colorScheme=lightColorScheme(primary=Teal,secondary=Color(0xFF466E68),background=Color(0xFFF2F6F4),surface=Color(0xFFF2F6F4))) {
                FocusFlow(store)
            }
        }
    }
}

data class Destination(val name:String,val course:Long=0L,val id:Long=0L,val start:Long=0L)

@Composable
fun FocusFlow(store:SessionStore) {
    var endpoint by remember { mutableStateOf(store.endpoint()) }
    var credential by remember { mutableStateOf(store.restore()) }
    var user by remember { mutableStateOf<JSONObject?>(null) }
    var restoring by remember { mutableStateOf(credential!=null) }
    var restoreError by remember { mutableStateOf("") }
    var offlineNetworkFailure by remember { mutableStateOf(false) }
    var restoreAttempt by remember { mutableIntStateOf(0) }
    val stack=remember { mutableStateListOf(Destination("home")) }
    fun signOut() { store.clear(); credential=null; user=null; stack.clear();stack.add(Destination("home")) }
    fun signIn(response:JSONObject) {
        val token=response.getString("access_token")
        store.save(token)
        credential=token
        user=response.optJSONObject("user")
        user?.let { store.rememberIdentity(it.optLong("id"),response.optLong("expires_at")) }
        stack.clear();stack.add(Destination("home"))
    }
    LaunchedEffect(credential,endpoint,restoreAttempt) {
        if(credential!=null && user==null) {
            restoring=true;restoreError="";offlineNetworkFailure=false
            try { user=Api(endpoint,credential).json("/auth/me") }
            catch(cancel:CancellationException) { throw cancel }
            catch(e:ApiException) { if(e.status in listOf(401,403)) signOut() else restoreError=e.displayMessage() }
            catch(e:Exception) { offlineNetworkFailure=e is IOException;restoreError=e.displayMessage() }
            finally { restoring=false }
        }
    }
    val op=rememberOperation()
    val api=remember(endpoint,credential){Api(endpoint,credential)}
    val page=stack.last()
    val current=user
    var offlineNotes by remember { mutableStateOf(false) }
    var offlineMaterials by remember { mutableStateOf(false) }
    fun go(destination:Destination) { stack.add(destination) }
    fun back(){ if(stack.size>1) stack.removeAt(stack.lastIndex) }
    BackHandler(stack.size>1) { back() }
    Scaffold(topBar={
        Surface(color=Color.White,shadowElevation=1.dp) {
            Row(Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal=16.dp,vertical=12.dp),
                horizontalArrangement=Arrangement.SpaceBetween) {
                if(stack.size>1) LinkButton("‹ 返回"){back()} else Text("FocusFlow",style=MaterialTheme.typography.titleLarge,color=Teal)
                if(current!=null) LinkButton("登出"){ op.run { api.json("/auth/logout","POST");signOut() } }
            }
        }
    }) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            when {
                restoring -> Column(Modifier.padding(24.dp)){ LinearProgressIndicator(Modifier.fillMaxWidth());Text("正在驗證登入狀態…") }
                restoreError.isNotBlank() && credential!=null && current==null -> {
                    val owner=store.offlineOwner()
                    if(offlineMaterials && owner!=null && offlineNetworkFailure) {
                        BackHandler { offlineMaterials=false }
                        Column { LinkButton("返回連線畫面"){offlineMaterials=false};OfflineMaterials(store,owner,null) }
                    } else if(offlineNotes && owner!=null) {
                        BackHandler { offlineNotes=false }
                        Column { LinkButton("返回連線畫面"){offlineNotes=false};Notes(store,owner) }
                    } else Page {
                        Heading("連線中斷",restoreError)
                        Action("重試"){offlineNotes=false;offlineMaterials=false;restoreAttempt++}
                        if(owner!=null) {
                            Action("離線筆記"){offlineNotes=true}
                            if(offlineNetworkFailure) Action("離線教材"){offlineMaterials=true}
                        }
                        LinkButton("清除本機登入狀態"){signOut();restoreError="";offlineNotes=false;offlineMaterials=false}
                    }
                }
                current==null -> AuthScreen(endpoint,{ new ->
                    val validated=validateEndpoint(new);store.saveEndpoint(validated);endpoint=validated;signOut()
                },{signIn(it)})
                else -> key(page) {
                    val role=current.string("role")
                    val nav:(Destination)->Unit={go(it)}
                    when(page.name) {
                        "home" -> Home(api,current,nav)
                        "courses" -> Courses(api,role,nav)
                        "course" -> Course(api,role,page.course,nav)
                        "lesson" -> Lesson(api,page.course,page.id,page.start,store,current.getLong("id"))
                        "notes" -> Notes(store,current.getLong("id"))
                        "offline" -> OfflineMaterials(store,current.getLong("id"),api)
                        "roster" -> Roster(api,page.course)
                        "videos" -> ManageVideos(api,page.course)
                        "scripts" -> Scripts(api,page.course)
                        "script" -> ScriptDetail(api,page.course,page.id)
                        "assets" -> Assets(api,page.course)
                        "shorts" -> Shorts(api)
                        "notifications" -> Notifications(api,role,nav)
                        "profile" -> Profile(api,{ response ->
                            if(response.has("access_token")) {
                                val token=response.getString("access_token");store.save(token);credential=token
                                store.rememberIdentity(current.getLong("id"),response.optLong("expires_at"))
                            }
                            response.optJSONObject("user")?.let { user=it }
                        })
                        "reports" -> Reports(api,role)
                        "users" -> Users(api)
                        "line" -> LineScreen(api,page.course)
                        else -> Page{Heading("找不到頁面")}
                    }
                }
            }
            if(op.notice.isNotBlank()) Surface(Modifier.align(androidx.compose.ui.Alignment.BottomCenter).padding(16.dp),color=MaterialTheme.colorScheme.errorContainer) {
                Text(op.notice,Modifier.padding(12.dp))
            }
        }
    }
}

@Composable
fun AuthScreen(endpoint:String,onEndpoint:(String)->Unit,onLogin:(JSONObject)->Unit) {
    var mode by remember { mutableStateOf("login") }
    var role by remember { mutableStateOf("student") }
    var email by remember { mutableStateOf("") }
    var name by remember { mutableStateOf("") }
    var pass by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var server by remember(endpoint) { mutableStateOf(endpoint) }
    var configure by remember { mutableStateOf(endpoint.contains("example.invalid")) }
    val op=rememberOperation()
    Page {
        Heading("讓每段學習都有方向","課程影片・AI 助教・學習進度")
        Section("伺服器") {
            Text(endpoint,style=MaterialTheme.typography.bodySmall)
            if(configure) {
                Field("HTTPS 伺服器網址",server,{server=it})
                Action("儲存並測試",!op.busy){op.run("伺服器連線成功"){
                    val validated=validateEndpoint(server)
                    Api(validated).json("/health");onEndpoint(validated);configure=false
                }}
            } else LinkButton("變更伺服器"){configure=true}
        }
        Section(when(mode){"register"->"學生註冊";"reset"->"忘記密碼";"activate"->"啟用修課帳號";else->"登入"}) {
            if(mode=="login") Choice("角色",role,roleNames){role=it}
            if(mode=="register") Field("姓名",name,{name=it})
            if(mode!="activate") Field("Email",email,{email=it})
            if(mode=="reset") Action("寄送驗證碼",!op.busy && email.isNotBlank()){op.run("若帳號存在，驗證碼將寄至 Email"){
                Api(endpoint).json("/auth/reset/request","POST",obj("email" to email.trim()))
            }}
            if(mode=="reset" || mode=="activate") Field(if(mode=="reset") "六位驗證碼" else "教師提供的邀請碼",code,{code=it})
            Field(if(mode=="reset")"新密碼" else "密碼",pass,{pass=it},true)
            Action(if(mode=="reset")"重設密碼" else if(mode=="register")"註冊並登入" else if(mode=="activate")"啟用" else "登入",!op.busy && pass.isNotBlank()){
                op.run {
                    val api=Api(endpoint)
                    when(mode) {
                        "register"->onLogin(api.json("/auth/register","POST",obj("email" to email.trim(),"name" to name.trim(),"password" to pass)))
                        "activate"->onLogin(api.json("/auth/activate","POST",obj("code" to code.trim(),"password" to pass)))
                        "reset"->{api.json("/auth/reset/confirm","POST",obj("email" to email.trim(),"code" to code.trim(),"new_password" to pass));mode="login";pass="";op.notice="密碼已重設"}
                        else->onLogin(api.json(if(role=="admin")"/auth/admin/login" else "/auth/login","POST",obj("email" to email.trim(),"password" to pass,"role" to role)))
                    }
                }
            }
            OperationStatus(op)
            if(mode=="login") {
                LinkButton("學生自助註冊"){mode="register";pass=""}
                LinkButton("啟用教師匯入的帳號"){mode="activate";pass=""}
                LinkButton("忘記密碼"){mode="reset";pass=""}
            } else LinkButton("返回登入"){mode="login";pass=""}
        }
    }
}

@Composable
fun Home(api:Api,user:JSONObject,go:(Destination)->Unit) {
    val role=user.string("role")
    Page {
        Heading("你好，${user.string("name")}",roleNames[role].orEmpty()+"學習工作台")
        Remote("dashboard",{api.json("/dashboard")}){ data,refresh ->
            Section("總覽") {
                val keys=mapOf("courses" to "課程","course_count" to "課程","videos" to "影片","completed" to "完成","questions_today" to "今日提問","students" to "學生","unread" to "未讀通知","users" to "使用者","reports" to "問題回報")
                val numeric=data.keys().asSequence().filter { data.opt(it) is Number }.toList()
                if(numeric.isEmpty()) Text("服務已連線")
                numeric.forEach { Text("${keys[it] ?: it}：${data.opt(it)}") }
                data.optJSONObject("services")?.let { services -> services.keys().forEach { Text("$it：${services.opt(it)}") } }
                LinkButton("重新整理",refresh)
            }
        }
        Tile(if(role=="student")"我的課程" else "課程管理","課程與影片"){go(Destination("courses"))}
        if(role=="student") {
            Tile("短影音牆","依課程觀看教學短片"){go(Destination("shorts"))}
            Tile("LINE 助教","綁定並切換提問課程"){go(Destination("line"))}
            Tile("離線筆記","在手機保存個人學習筆記"){go(Destination("notes"))}
            Tile("離線教材","觀看已授權的加密下載影片"){go(Destination("offline"))}
        }
        if(role=="admin") Tile("使用者管理","建立、停用及維護角色"){go(Destination("users"))}
        Tile("通知中心","課程更新與系統公告"){go(Destination("notifications"))}
        Tile("問題回報",if(role=="admin")"審核與處理" else "提交使用問題"){go(Destination("reports"))}
        Tile("個人資料","姓名、Email、密碼與頭像"){go(Destination("profile"))}
    }
}
