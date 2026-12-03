package tw.focusflow.android

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.media3.common.MediaItem
import androidx.media3.datasource.DataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.ProgressiveMediaSource
import androidx.media3.ui.PlayerView
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

@Composable
fun OfflinePolicyPanel(api:Api,course:Long) {
    val op=rememberOperation()
    var confirm by remember {mutableStateOf(false)}
    Remote("offline-policy-$course",{api.json("/courses/$course/offline-policy")}) {policy,refresh ->
        Section("離線教材授權") {
            val enabled=policy.optBoolean("enabled")
            Text(if(enabled) "已允許學生下載自有影片與逐字稿（最長 1 小時）" else "未開放離線下載")
            Text("請確認擁有教材的離線散布授權；斷網期間已發出的授權最長保留一小時。",
                style=MaterialTheme.typography.bodySmall)
            Action(if(enabled) "停止離線授權" else "允許離線下載",!op.busy) {
                if(enabled) op.run("已停止發出授權") {
                    api.json("/courses/$course/offline-policy","PUT",obj("enabled" to false));refresh()
                } else confirm=true
            }
            if(confirm) Confirm("確認教材授權","我有權開放學生在裝置上離線使用這門課的自有教材。",
                {confirm=false}) {
                op.run("已開放") {api.json("/courses/$course/offline-policy","PUT",obj("enabled" to true));refresh()}
            }
            OperationStatus(op)
        }
    }
}

@Composable
fun DownloadMaterial(api:Api,session:SessionStore,owner:Long,course:Long,video:Long) {
    val context=LocalContext.current
    val cache=remember(session,owner,api.base){OfflineStore(context,session,owner,api.base)}
    val op=rememberOperation()
    var progress by remember(video) {mutableFloatStateOf(0f)}
    Remote("offline-allowed-$course",{api.json("/courses/$course/offline-policy")}) {policy,_ ->
        if(policy.optBoolean("enabled")) {
            Action("下載離線教材",!op.busy) {
                op.run("已下載，可至離線教材觀看") {
                    progress=0f
                    cache.download(api,course,video){value->withContext(Dispatchers.Main){progress=value}}
                }
            }
            if(op.busy) LinearProgressIndicator(progress={progress},modifier=Modifier.fillMaxWidth())
            OperationStatus(op)
        }
    }
}

@Composable
fun OfflineMaterials(session:SessionStore,owner:Long,api:Api?) {
    val context=LocalContext.current
    val cache=remember(session,owner,session.endpoint()){OfflineStore(context,session,owner,session.endpoint())}
    var selected by remember {mutableStateOf<OfflineLesson?>(null)}
    var version by remember {mutableIntStateOf(0)}
    val op=rememberOperation()
    val lesson=selected
    BackHandler(lesson!=null){selected=null;version++}
    if(lesson!=null) {
        OfflinePlayer(cache,lesson,api) {selected=null;version++}
    } else Page {
        Heading("離線教材","教材加密儲存在裝置，需有效登入及教師授權。")
        Remote(version,{cache.entries()}) {entries,refresh ->
            if(entries.isEmpty()) Empty("目前沒有有效的離線教材")
            entries.forEach {entry ->
                Section(entry.title) {
                    Text(entry.lease.string("course_name"))
                    Text("有效至："+java.text.DateFormat.getDateTimeInstance().format(java.util.Date(entry.expires*1000)),
                        style=MaterialTheme.typography.bodySmall)
                    Action("離線觀看",!op.busy) {op.run {
                        try {
                            if(api!=null) cache.checkOnline(api,entry)
                            if(!cache.valid(entry)) throw IllegalStateException("離線授權已到期")
                            selected=entry
                        } finally {refresh()}
                    }}
                    LinkButton("刪除離線教材") {op.run {cache.remove(entry);refresh()}}
                }
            }
        }
        OperationStatus(op)
    }
}

@androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
@Composable
private fun OfflinePlayer(cache:OfflineStore,lesson:OfflineLesson,api:Api?,onClose:()->Unit) {
    val context=LocalContext.current
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val player=remember(lesson.id) {
        ExoPlayer.Builder(context).build().apply {
            val factory=DataSource.Factory {OfflineDataSource(cache,lesson)}
            val source=ProgressiveMediaSource.Factory(factory)
                .createMediaSource(MediaItem.fromUri("file:///offline-media.mp4"))
            setMediaSource(source)
            prepare()
        }
    }
    var position by remember {mutableLongStateOf(0)}
    var notice by remember {mutableStateOf("")}
    val rows=remember(lesson.id){lesson.transcript}
    DisposableEffect(player,lifecycle) {
        val observer=LifecycleEventObserver {_,event->if(event==Lifecycle.Event.ON_STOP) player.pause()}
        lifecycle.addObserver(observer)
        onDispose {lifecycle.removeObserver(observer);player.release()}
    }
    LaunchedEffect(lesson.id) {
        var lastCheck=android.os.SystemClock.elapsedRealtime()
        while(true) {
            if(!cache.valid(lesson)) {
                player.pause();cache.remove(lesson);onClose();break
            }
            if(api!=null && android.os.SystemClock.elapsedRealtime()-lastCheck>=30000) {
                try {cache.checkOnline(api,lesson)}
                catch(cancel:CancellationException){throw cancel}
                catch(error:Exception){player.pause();notice=error.displayMessage();break}
                lastCheck=android.os.SystemClock.elapsedRealtime()
            }
            position=player.currentPosition.coerceAtLeast(0)
            delay(400)
        }
    }
    Column(Modifier.fillMaxSize().padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
        LinkButton("返回離線教材",onClose)
        Text(lesson.title,style=MaterialTheme.typography.titleLarge)
        if(notice.isNotBlank()) Text(notice,color=MaterialTheme.colorScheme.error)
        else {
            AndroidView(factory={PlayerView(it).apply {this.player=player}},
                modifier=Modifier.fillMaxWidth().height(220.dp))
            Text("離線逐字稿",style=MaterialTheme.typography.titleMedium)
            LazyColumn(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                items(rows,key={it.getLong("id")}) {row ->
                    val active=position>=row.optLong("start_ms") && position<row.optLong("end_ms")
                    Text(timestamp(row.optLong("start_ms"))+"  "+row.string("text"),
                        color=if(active) Teal else MaterialTheme.colorScheme.onSurface,
                        modifier=Modifier.fillMaxWidth().clickable {player.seekTo(row.optLong("start_ms"))}.padding(12.dp))
                }
            }
        }
    }
}
