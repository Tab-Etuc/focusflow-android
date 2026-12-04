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
import androidx.compose.ui.Alignment
import androidx.compose.ui.text.font.FontWeight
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
            FocusFlowTheme {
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
    val topLevel=listOf("home","courses","shorts","notifications","profile","users")
    fun switchRoot(name:String) {
        if(page.name==name) return
        stack.clear();stack.add(Destination("home"))
        if(name!="home") stack.add(Destination(name))
    }
    Scaffold(containerColor=FlowBackground,topBar={
        Surface(color=MaterialTheme.colorScheme.surface,shadowElevation=1.dp) {
            Row(Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal=20.dp,vertical=10.dp),
                verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)) {
                if(stack.size>1) LinkButton("‹ 返回"){back()} else BrandMark()
                Column(Modifier.weight(1f)) {
                    Text("FocusFlow",style=MaterialTheme.typography.titleLarge,color=FlowDeep,maxLines=1,overflow=androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                    if(current==null) Text("AI 學習空間",style=MaterialTheme.typography.labelSmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                }
                if(current!=null) {
                    if(stack.size==1) StatusPill(roleNames[current.string("role")].orEmpty(),true)
                    LinkButton("登出"){ op.run { api.json("/auth/logout","POST");signOut() } }
                }
            }
        }
    },bottomBar={
        if(current!=null && page.name in topLevel) {
            val role=current.string("role")
            val tabs=buildList {
                add(Triple("home","首頁",FlowGlyph.HOME))
                add(Triple("courses",if(role=="student")"學習" else "課程",FlowGlyph.BOOK))
                if(role=="student") add(Triple("shorts","短片",FlowGlyph.PLAY))
                if(role=="admin") add(Triple("users","帳號",FlowGlyph.USERS))
                add(Triple("notifications","消息",FlowGlyph.BELL))
                add(Triple("profile","我的",FlowGlyph.USER))
            }
            NavigationBar(containerColor=MaterialTheme.colorScheme.surface,tonalElevation=0.dp) {
                tabs.forEach { (name,label,glyph)->
                    val selected=page.name==name
                    NavigationBarItem(selected=selected,onClick={switchRoot(name)},icon={
                        FlowIcon(glyph,tint=if(selected)FlowDeep else MaterialTheme.colorScheme.onSurfaceVariant)
                    },label={Text(label)},colors=NavigationBarItemDefaults.colors(indicatorColor=FlowMint))
                }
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
        FlowHero("FOCUSFLOW / AI LEARNING","讓每段學習都有方向","觀看課程、即時提問，直接回到教師講解的關鍵片段。") {
            Row(horizontalArrangement=Arrangement.spacedBy(16.dp),verticalAlignment=Alignment.CenterVertically) {
                FlowIcon(FlowGlyph.PLAY,tint=Color.White)
                FlowIcon(FlowGlyph.CHAT,tint=Color.White)
                FlowIcon(FlowGlyph.SPARK,tint=Color.White)
            }
        }
        if(configure) Section("伺服器") {
            Text("請填入課程平台的 HTTPS 網址。",style=MaterialTheme.typography.bodyMedium)
            Field("HTTPS 伺服器網址",server,{server=it})
            Action("儲存並測試",!op.busy){op.run("伺服器連線成功"){
                val validated=validateEndpoint(server)
                Api(validated).json("/health");onEndpoint(validated);configure=false
            }}
            if(!endpoint.contains("example.invalid")) LinkButton("取消設定"){configure=false}
        }
        Section(when(mode){"register"->"學生註冊";"reset"->"忘記密碼";"activate"->"啟用修課帳號";else->"登入"}) {
            if(mode=="login") {
                Text("選擇你的身分，登入專屬工作區。",style=MaterialTheme.typography.bodyMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
                Choice("角色",role,roleNames){role=it}
            }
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
        if(!configure) Tile("變更伺服器",endpoint,FlowGlyph.SETTINGS){configure=true}
    }
}

@Composable
fun Home(api:Api,user:JSONObject,go:(Destination)->Unit) {
    val role=user.string("role")
    Page {
        FlowHero(roleNames[role].orEmpty()+"工作台","你好，${user.string("name")}",
            when(role) {"student"->"今天想複習什麼？從課程開始你的學習。";"teacher"->"管理課程、教材與學生的學習體驗。";else->"掌握平台運作、使用者與課程狀態。"}) {
            Button(onClick={go(Destination("courses"))},colors=ButtonDefaults.buttonColors(containerColor=Color.White,contentColor=FlowDeep)) {
                Text(if(role=="student")"我的課程" else "課程管理")
                Spacer(Modifier.width(8.dp));FlowIcon(FlowGlyph.ARROW,Modifier.size(16.dp),FlowDeep)
            }
        }
        Text("學習總覽".takeIf{role=="student"} ?: "營運總覽",style=MaterialTheme.typography.titleLarge)
        Remote("dashboard",{api.json("/dashboard")}){ data,refresh ->
            val metrics=if(role=="student") listOf(
                "修習課程" to data.optInt("courses").toString(),
                "已完成影片" to "${data.optInt("completed")}/${data.optInt("videos")}",
                "今日 AI 提問" to "${data.optInt("questions_today")}/${data.optInt("questions_limit")}",
                "未讀通知" to data.optInt("unread").toString()
            ) else listOf(
                "已發布課程" to "${data.optInt("published")}/${data.optInt("courses")}",
                "修課人次" to data.optInt("enrollments").toString(),
                "學生提問" to data.optInt("questions").toString(),
                "未讀通知" to data.optInt("unread").toString()
            )
            MetricRow(metrics)
            if(role!="student") data.optJSONObject("video_status")?.let { statuses ->
                Section("影片處理狀態") {
                    if(statuses.length()==0) Text("尚無影片")
                    statuses.keys().forEach { state ->
                        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween,verticalAlignment=Alignment.CenterVertically) {
                            StatusPill(statusName(state),state=="completed")
                            Text(statuses.optInt(state).toString(),style=MaterialTheme.typography.titleMedium)
                        }
                    }
                }
            }
            if(role=="admin") data.optJSONObject("services")?.let { services ->
                Section("服務狀態") {
                    services.keys().forEach { key ->
                        val state=services.optString(key)
                        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween,verticalAlignment=Alignment.CenterVertically) {
                            Text(mapOf("database" to "資料庫","llm" to "語言模型","embedding" to "向量服務")[key] ?: key)
                            StatusPill(when(state){"ready"->"就緒";"configured"->"已設定";else->"尚未設定"},state in listOf("ready","configured"))
                        }
                    }
                }
            }
            LinkButton("重新整理",refresh)
        }
        Text("探索功能",style=MaterialTheme.typography.titleLarge)
        val features=buildList {
            if(role=="student") {
                add(FlowFeature("短影音牆","精華教學短片",FlowGlyph.PLAY,Destination("shorts")))
                add(FlowFeature("LINE 助教","隨時提問",FlowGlyph.CHAT,Destination("line")))
                add(FlowFeature("離線筆記","整理學習心得",FlowGlyph.NOTE,Destination("notes")))
                add(FlowFeature("離線教材","下載與離線觀看",FlowGlyph.DOWNLOAD,Destination("offline")))
            }
            if(role=="admin") add(FlowFeature("使用者管理","帳號及角色",FlowGlyph.USERS,Destination("users")))
            add(FlowFeature("通知中心","最新課程與公告",FlowGlyph.BELL,Destination("notifications")))
            add(FlowFeature("問題回報",if(role=="admin")"審核與處理" else "提交使用問題",FlowGlyph.REPORT,Destination("reports")))
            add(FlowFeature("個人資料","帳號與安全設定",FlowGlyph.USER,Destination("profile")))
        }
        FeatureGrid(features,go)
    }
}
