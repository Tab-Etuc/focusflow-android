package tw.focusflow.android

import android.app.Activity
import android.app.PictureInPictureParams
import android.content.ActivityNotFoundException
import android.content.Intent
import android.speech.RecognizerIntent
import android.util.Rational
import android.webkit.WebView
import android.webkit.WebViewClient
import android.webkit.WebResourceRequest
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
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
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.ProgressiveMediaSource
import androidx.media3.ui.PlayerView
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.CancellationException
import org.json.JSONObject
import java.util.UUID

data class Seek(val position:Long,val serial:Int)
data class Playback(val position:Long,val playing:Boolean)

@Composable
fun TrackPlayback(api:Api,course:Long,video:Long,sample:Playback,enabled:Boolean=true) {
    if(!enabled) return
    val current by rememberUpdatedState(sample)
    var warning by remember { mutableStateOf(false) }
    LaunchedEffect(course,video) {
        try { api.json("/courses/$course/videos/$video/opened","POST") }
        catch(cancel:CancellationException){throw cancel} catch(_:Exception){warning=true}
        var previous=current
        var start:Long?=null
        var end=0L
        val pending=ArrayDeque<Pair<Long,Long>>()
        while(true) {
            delay(1000)
            val next=current
            val delta=next.position-previous.position
            if(previous.playing && delta in 1L..2500L) {
                if(start==null) start=previous.position
                end=next.position
                if(end-start!!>=4000 || !next.playing) { pending.addLast(start!! to end);start=null }
            } else if(start!=null) { if(end>start!!) pending.addLast(start!! to end);start=null }
            previous=next
            if(pending.isNotEmpty()) {
                val range=pending.first()
                try {
                    api.json("/courses/$course/videos/$video/progress","POST",obj("start_ms" to range.first,"end_ms" to range.second))
                    pending.removeFirst();warning=false
                } catch(cancel:CancellationException){throw cancel} catch(_:Exception){warning=true}
            }
            if(pending.size>200) pending.removeFirst()
        }
    }
    if(warning) Text("進度暫時無法同步，將自動重試。",style=MaterialTheme.typography.bodySmall)
}

@androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
@Composable
fun NativeVideo(api:Api,course:Long,video:Long,seek:Seek,short:Boolean=false,onPlayback:(Playback)->Unit) {
    val context=LocalContext.current
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val player=remember(course,video,short,api.base,api.credential) {
        val factory=DefaultHttpDataSource.Factory().setAllowCrossProtocolRedirects(false)
            .setDefaultRequestProperties(api.credential?.let{mapOf("Authorization" to "Bearer $it")} ?: emptyMap())
        ExoPlayer.Builder(context).build().apply {
            setMediaSource(ProgressiveMediaSource.Factory(factory).createMediaSource(MediaItem.fromUri(api.base+"/courses/$course/"+(if(short) "short-assets" else "videos")+"/$video/media")))
            prepare()
            playWhenReady=short
        }
    }
    DisposableEffect(player,lifecycle) {
        val observer=LifecycleEventObserver{_,event->
            if(event==Lifecycle.Event.ON_STOP && (context as? ComponentActivity)?.isInPictureInPictureMode!=true) player.pause()
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer);player.release() }
    }
    LaunchedEffect(seek) {player.seekTo(seek.position.coerceAtLeast(0))}
    LaunchedEffect(player) {
        while(true) { onPlayback(Playback(player.currentPosition.coerceAtLeast(0),player.isPlaying));delay(400) }
    }
    AndroidView(factory={PlayerView(it).apply {this.player=player;keepScreenOn=true}},modifier=Modifier.fillMaxWidth().height(if(short) 430.dp else 220.dp))
    if(!short) LinkButton("子母畫面") {
        (context as? ComponentActivity)?.enterPictureInPictureMode(PictureInPictureParams.Builder().setAspectRatio(Rational(16,9)).build())
    }
}

@Composable
fun YoutubeVideo(api:Api,id:String,seek:Seek=Seek(0,0),vertical:Boolean=false,onPlayback:(Playback)->Unit={}) {
    if(!id.matches(Regex("[A-Za-z0-9_-]{11}"))) {Empty("無效影片");return}
    val context=LocalContext.current
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val web=remember(id) {
        WebView(context).apply {
            settings.javaScriptEnabled=true
            settings.allowFileAccess=false
            settings.allowContentAccess=false
            settings.domStorageEnabled=true
            settings.mediaPlaybackRequiresUserGesture=true
            webViewClient=object:WebViewClient() {
                override fun shouldOverrideUrlLoading(view:WebView,request:WebResourceRequest):Boolean =
                    request.isForMainFrame && request.url.host !in listOf("www.youtube.com","www.youtube-nocookie.com")
            }
            val origin=java.net.URI(api.base).let { "${it.scheme}://${it.authority}" }
            val safeOrigin=JSONObject.quote(origin)
            val html="""<!doctype html><html><meta name="viewport" content="width=device-width, initial-scale=1">
                <style>html,body,#player{margin:0;width:100%;height:100%;background:#000}</style>
                <div id="player"></div><script src="https://www.youtube.com/iframe_api"></script>
                <script>let p;let wanted=${seek.position/1000.0};
                function onYouTubeIframeAPIReady(){p=new YT.Player('player',{videoId:'$id',playerVars:{playsinline:1,origin:$safeOrigin},
                events:{onReady:()=>{if(wanted>0)p.seekTo(wanted,true)}}});}
                function seek(t){wanted=t;if(p&&p.seekTo)p.seekTo(t,true)}
                function snapshot(){return p&&p.getCurrentTime? [p.getCurrentTime(),p.getPlayerState()]:[0,-1]}
                function pause(){if(p&&p.pauseVideo)p.pauseVideo()}</script></html>"""
            loadDataWithBaseURL(origin+"/",html,"text/html","UTF-8",null)
        }
    }
    DisposableEffect(web,lifecycle) {
        val observer=LifecycleEventObserver{_,event->if(event==Lifecycle.Event.ON_STOP) web.evaluateJavascript("pause()",null)}
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer);web.stopLoading();web.destroy() }
    }
    LaunchedEffect(seek,web) {web.evaluateJavascript("seek(${seek.position/1000.0})",null)}
    LaunchedEffect(web) {
        while(true) {
            web.evaluateJavascript("snapshot()"){ value->
                runCatching {org.json.JSONArray(value)}.getOrNull()?.let { array->
                    onPlayback(Playback((array.optDouble(0,0.0)*1000).toLong(),array.optInt(1)==1))
                }
            }
            delay(500)
        }
    }
    AndroidView(factory={web},modifier=Modifier.fillMaxWidth().height(if(vertical) 430.dp else 220.dp))
}

@Composable
fun Lesson(api:Api,course:Long,initialVideo:Long,start:Long,session:SessionStore,owner:Long) {
    var videoId by remember { mutableLongStateOf(initialVideo) }
    var seek by remember { mutableStateOf(Seek(start,0)) }
    var playback by remember { mutableStateOf(Playback(start,false)) }
    var conversation by remember { mutableLongStateOf(0L) }
    var question by remember { mutableStateOf("") }
    var requestId by remember { mutableStateOf(UUID.randomUUID().toString()) }
    var lastAnswer by remember { mutableStateOf<JSONObject?>(null) }
    var draftAnswer by remember { mutableStateOf("") }
    val op=rememberOperation()
    var speechNotice by remember { mutableStateOf("") }
    val voice=rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if(result.resultCode==Activity.RESULT_OK) {
            val text=result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull().orEmpty()
            question=text.take(50);requestId=UUID.randomUUID().toString()
            speechNotice=if(text.length>50) "語音超過 50 字，已截取前 50 字，請確認內容。" else "請確認語音辨識內容後送出。"
        }
    }
    fun jump(id:Long,position:Long) {videoId=id;seek=Seek(position,seek.serial+1);playback=Playback(position,false)}
    Page {
        Heading("課程學習","影片、逐字稿與課程 AI 助教集中在此。")
        Remote("lesson-videos-$course",{api.rows("/courses/$course/videos?limit=100")}) { videos,refresh ->
            if(videos.isNotEmpty()) {
                val options=videos.associate { it.getLong("id").toString() to it.string("title") }
                Choice("影片",videoId.toString(),options){jump(it.toLong(),0)}
                if(videoId==0L) LinkButton("播放第一支影片"){jump(videos.first().getLong("id"),0)}
            } else Empty("尚無可播放影片")
            LinkButton("更新影片",refresh)
        }
        if(videoId>0) key(videoId) {
            Remote("video-$videoId",{api.json("/courses/$course/videos/$videoId")}) { video,_ ->
                Section("正在播放") {
                    Text(video.string("title"),style=MaterialTheme.typography.titleLarge)
                    if(video.string("source_kind")=="youtube") YoutubeVideo(api,video.string("youtube_id"),seek,onPlayback={playback=it})
                    else {
                        NativeVideo(api,course,videoId,seek){playback=it}
                        DownloadMaterial(api,session,owner,course,videoId)
                    }
                    TrackPlayback(api,course,videoId,playback)
                }
            }
            Remote("transcript-$videoId",{api.rows("/courses/$course/videos/$videoId/transcript?limit=250")}) { rows,_ ->
                Section("同步逐字稿") {
                    val active=rows.lastOrNull { it.optLong("start_ms")<=playback.position && it.optLong("end_ms")>playback.position }
                    if(active!=null) Surface(color=FlowMint,shape=MaterialTheme.shapes.medium) {
                        Column(Modifier.fillMaxWidth().padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                            Text(timestamp(active.optLong("start_ms")),style=MaterialTheme.typography.labelMedium,color=Teal)
                            Text(active.string("text"),color=FlowDeep,style=MaterialTheme.typography.bodyLarge)
                        }
                    } else Text("播放影片即可同步顯示這一段的逐字稿。",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                    var expanded by remember {mutableStateOf(false)}
                    LinkButton(if(expanded)"收合逐字稿" else "展開完整逐字稿"){expanded=!expanded}
                    if(expanded) rows.forEach { row->Tile(timestamp(row.optLong("start_ms")),row.string("text")){jump(videoId,row.optLong("start_ms"))} }
                }
            }
        }
        Remote("conversations-$course-${lastAnswer?.optLong("id")}",{api.rows("/courses/$course/conversations?limit=100")}) { conversations,refresh ->
            Section("AI 助教") {
                Row(horizontalArrangement=Arrangement.spacedBy(10.dp),verticalAlignment=androidx.compose.ui.Alignment.CenterVertically) {
                    BrandMark(36)
                    Text("依照課程教材回答，附上可跳轉的來源。",style=MaterialTheme.typography.bodyMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Choice("對話",conversation.toString(),mapOf("0" to "新對話")+conversations.associate { it.getLong("id").toString() to "對話 #${it.getLong("id")}" }){if(!op.busy){conversation=it.toLong();lastAnswer=null}}
                Field("問題（最多 50 字）",question,{if(!op.busy && it.length<=50){question=it;requestId=UUID.randomUUID().toString()}},lines=2)
                LinkButton("語音輸入") {
                    if(op.busy) return@LinkButton
                    try {
                        voice.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                            putExtra(RecognizerIntent.EXTRA_LANGUAGE,"zh-TW")
                            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true)
                        })
                    } catch(_:ActivityNotFoundException) { speechNotice="裝置沒有可用的語音辨識服務，請使用文字輸入。" }
                }
                if(speechNotice.isNotBlank()) Text(speechNotice,style=MaterialTheme.typography.bodySmall)
                Action("提問",!op.busy && question.isNotBlank()) {op.run {
                    if(conversation==0L) conversation=api.json("/courses/$course/conversations","POST").getLong("id")
                    try {
                        val answer=api.streamMessage(
                            "/courses/$course/conversations/$conversation/messages/stream",
                            obj("question" to question,"request_id" to requestId)
                        ) { preview -> withContext(Dispatchers.Main) { draftAnswer=preview } }
                        lastAnswer=answer;question="";requestId=UUID.randomUUID().toString();refresh()
                    } finally { draftAnswer="" }
                }}
                OperationStatus(op)
                if(draftAnswer.isNotBlank()) {
                    Surface(shape=MaterialTheme.shapes.medium,color=FlowMint) {
                        Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
                            Text("回答生成中 · 引用驗證後才會確認",style=MaterialTheme.typography.labelMedium,color=Teal)
                            Text(draftAnswer,style=MaterialTheme.typography.bodyLarge)
                        }
                    }
                }
                lastAnswer?.let { Message(it,{id,position->jump(id,position)}) { msg->
                    op.run {lastAnswer=api.json("/courses/$course/conversations/$conversation/messages/$msg/retry","POST")}
                }}
            }
        }
        if(videoId>0) key(videoId) { QuizPanel(api,course,videoId){id,position->jump(id,position)} }
        if(conversation>0) Remote("messages-$course-$conversation-${lastAnswer?.toString()}",{api.rows("/courses/$course/conversations/$conversation/messages?limit=50")}){messages,reload ->
            Section("對話歷史") {
                if(messages.isEmpty()) Empty()
                messages.filter {it.optLong("id")!=lastAnswer?.optLong("id")}.forEach { msg->
                    Message(msg,{id,position->jump(id,position)}){identifier->op.run{api.json("/courses/$course/conversations/$conversation/messages/$identifier/retry","POST");reload()}}
                }
                LinkButton("更新對話",reload)
            }
        }
    }
}
@Composable
fun Message(msg:JSONObject,onCitation:(Long,Long)->Unit,onRetry:(Long)->Unit) {
    Column(Modifier.fillMaxWidth(),verticalArrangement=Arrangement.spacedBy(12.dp)) {
        Surface(Modifier.align(androidx.compose.ui.Alignment.End).fillMaxWidth(.88f),color=FlowMint,shape=MaterialTheme.shapes.large) {
            Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                Text("你的問題",style=MaterialTheme.typography.labelMedium,color=Teal)
                Text(msg.string("question"),style=MaterialTheme.typography.bodyLarge,color=FlowDeep)
            }
        }
        Row(horizontalArrangement=Arrangement.spacedBy(8.dp),verticalAlignment=androidx.compose.ui.Alignment.CenterVertically) {
            BrandMark(30)
            Text("FocusFlow AI",style=MaterialTheme.typography.titleMedium,color=FlowDeep)
        }
        Text(msg.string("answer").ifBlank {when(msg.string("status")){"pending"->"處理中";"stale"->"教材已更新，請重新提問";"failed"->"回答失敗：${msg.string("error")}";else->"暫無回答"}},style=MaterialTheme.typography.bodyLarge)
        val citations=msg.items("citations")
        if(citations.isNotEmpty()) Text("相關教材片段 · ${citations.size}",style=MaterialTheme.typography.labelLarge,color=MaterialTheme.colorScheme.onSurfaceVariant)
        citations.forEach { cite ->
            Tile("${cite.string("title")} · ${timestamp(cite.optLong("start_ms"))}",cite.string("text"),FlowGlyph.PLAY){onCitation(cite.getLong("video_id"),cite.getLong("start_ms"))}
        }
        if(msg.string("status") in listOf("failed","pending")) LinkButton("重試此題"){onRetry(msg.getLong("id"))}
    }
    HorizontalDivider(color=FlowLine)
}
