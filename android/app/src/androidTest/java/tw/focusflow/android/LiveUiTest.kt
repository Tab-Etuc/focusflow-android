package tw.focusflow.android

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LiveUiTest {
    @get:Rule val compose = createEmptyComposeRule()
    private val args = InstrumentationRegistry.getArguments()
    private fun await(text: String, substring: Boolean = false, timeoutMs:Long=30000) {
        compose.waitUntil(timeoutMs) {
            compose.onAllNodesWithText(text, substring=substring).fetchSemanticsNodes().isNotEmpty()
        }
    }
    private fun tap(text:String) {
        await(text)
        val node=compose.onNode(hasText(text) and hasClickAction())
        if(!node.isDisplayed()) node.performScrollTo()
        node.performClick()
    }
    private fun input(label:String,value:String) {
        await(label)
        compose.onNode(hasText(label) and hasSetTextAction()).performScrollTo().performTextInput(value)
    }
    private fun login(role:String): ActivityScenario<MainActivity> {
        val store=SessionStore(InstrumentationRegistry.getInstrumentation().targetContext)
        store.clear()
        store.saveEndpoint(args.getString("endpoint") ?: "http://127.0.0.1:8765")
        val activity=ActivityScenario.launch(MainActivity::class.java)
        if(role!="student") {
            tap("角色：學生  ▾")
            await(roleNames.getValue(role))
            compose.onNodeWithText(roleNames.getValue(role)).performClick()
        }
        input("Email","$role@example.test")
        input("密碼",requireNotNull(args.getString("smoke_password")))
        tap("登入")
        await("你好，UI $role")
        return activity
    }

    @Test fun studentAnswersAndCitation() {
        login("student").use {
            tap("我的課程")
            tap("Synthetic SQL")
            tap("JOIN lesson")
            input("問題（最多 50 字）","LEFT JOIN keeps which table?")
            tap("提問")
            await("左表",substring=true,timeoutMs=150000)
            await("JOIN lesson · 00:02")
            tap("JOIN lesson · 00:02")
            await("同步逐字稿")
        }
    }

    private fun captureDemoFrame(name:String, stage:String) {
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val folder=requireNotNull(instrumentation.targetContext.getExternalFilesDir(null))
        val path=java.io.File(folder,"focusflow-demo-$name-$stage.png")
        val bitmap=requireNotNull(instrumentation.uiAutomation.takeScreenshot())
        try {
            path.outputStream().use { stream ->
                check(bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG,100,stream))
            }
        } finally {bitmap.recycle()}
    }

    private fun recordDemo(name:String, action:()->Unit = {}) {
        captureDemoFrame(name,"before")
        if(args.getString("demo_stills")=="1") {
            action()
            captureDemoFrame(name,"after")
            return
        }
        val automation=InstrumentationRegistry.getInstrumentation().uiAutomation
        val path="/sdcard/focusflow-demo-$name.mp4"
        automation.executeShellCommand("rm -f $path").close()
        val recording=java.util.concurrent.FutureTask {
            automation.executeShellCommand("screenrecord --size 540x1200 --bit-rate 3500000 --time-limit 8 $path").use { descriptor ->
                android.os.ParcelFileDescriptor.AutoCloseInputStream(descriptor).readBytes()
            }
        }
        Thread(recording,"focusflow-demo-recording").start()
        try {
            Thread.sleep(900)
            action()
        } finally {
            recording.get(45,java.util.concurrent.TimeUnit.SECONDS)
        }
        captureDemoFrame(name,"after")
    }

    @Test fun recordFocusFlowDemo() {
        login("student").use {
            recordDemo("home")
            tap("我的課程")
            tap("Synthetic SQL")
            await("JOIN lesson")
            recordDemo("course") { tap("JOIN lesson"); await("同步逐字稿") }
            input("問題（最多 50 字）","LEFT JOIN keeps which table?")
            tap("提問")
            await("JOIN lesson · 00:02",timeoutMs=150000)
            recordDemo("qa") { tap("JOIN lesson · 00:02") }
            tap("產生三題練習")
            compose.waitUntil(150000) {
                compose.onAllNodesWithTag("quiz-option-2-0").fetchSemanticsNodes().isNotEmpty()
            }
            compose.onNodeWithTag("quiz-option-0-0").performScrollTo()
            recordDemo("quiz") {
                for(i in 0..2) compose.onNodeWithTag("quiz-option-$i-0").performScrollTo().performClick()
                tap("提交測驗")
                await("得分：",substring=true)
            }
            repeat(3) { tap("‹ 返回") }
            tap("短影音牆")
            await("SQL｜LEFT JOIN")
            Thread.sleep(3000)
            recordDemo("shorts") { Thread.sleep(2000) }
        }
    }

    @Test fun teacherCreatesCourseAndEnrolls() {
        login("teacher").use {
            tap("課程管理")
            input("名稱","UI Teacher Course")
            input("課程說明","Synthetic UI test")
            tap("儲存")
            await("UI Teacher Course")
            tap("UI Teacher Course")
            tap("修課名單")
            input("完整 Email","student@example.test")
            tap("指派修課")
            await("修課中")
            tap("撤銷修課")
            await("已撤銷")
            tap("重新指派")
            await("修課中")
        }
    }

    @Test fun teacherRestoresBatchHistory() {
        login("teacher").use {activity->
            tap("課程管理")
            tap("Synthetic SQL")
            tap("影片管理")
            await("批次 #",substring=true)
            activity.recreate()
            await("你好，UI teacher")
            tap("課程管理")
            tap("Synthetic SQL")
            tap("影片管理")
            val batch=compose.onNode(hasText("批次 #",substring=true) and hasClickAction())
            batch.performScrollTo().performClick()
            await("JOIN lesson：已完成",substring=true)
        }
    }

    @Test fun studentQuizAndOfflineNotes() {
        login("student").use {
            tap("離線筆記")
            input("筆記內容","SQL personal note")
            tap("儲存筆記")
            await("已儲存於此裝置")
            tap("‹ 返回")
            tap("離線筆記")
            await("SQL personal note")
            tap("‹ 返回")
            tap("我的課程")
            tap("Synthetic SQL")
            tap("JOIN lesson")
            tap("產生三題練習")
            compose.waitUntil(150000) {
                compose.onAllNodesWithTag("quiz-option-2-0").fetchSemanticsNodes().isNotEmpty()
            }
            for(i in 0..2) {
                compose.onNodeWithTag("quiz-option-$i-0").performScrollTo().performClick()
            }
            tap("提交測驗")
            await("得分：",substring=true)
        }
    }

    @Test fun studentProfileAndReport() {
        login("student").use {
            tap("個人資料")
            val field=compose.onNode(hasText("姓名") and hasSetTextAction())
            await("姓名")
            field.performScrollTo().performTextReplacement("UI student")
            tap("儲存")
            await("個人資料已更新")
            tap("‹ 返回")
            tap("問題回報")
            input("問題描述","Synthetic Android report")
            tap("送出")
            await("Synthetic Android report")
        }
    }

    @Test fun notesAreIsolatedByUserAndServer() {
        val store=SessionStore(InstrumentationRegistry.getInstrumentation().targetContext)
        store.clear()
        store.saveEndpoint("https://one.example.test")
        store.saveNote(123456,"Private note")
        org.junit.Assert.assertEquals("Private note",store.loadNote(123456))
        org.junit.Assert.assertEquals("",store.loadNote(123457))
        store.saveEndpoint("https://two.example.test")
        org.junit.Assert.assertEquals("",store.loadNote(123456))
        store.saveEndpoint("https://one.example.test")
        store.saveNote(123456,"")
        org.junit.Assert.assertEquals("",store.loadNote(123456))
    }

    @androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
    @Test fun studentDownloadsAndReadsOffline() {
        login("student").use {
            tap("我的課程")
            tap("Synthetic SQL")
            tap("JOIN lesson")
            tap("下載離線教材")
            await("已下載，可至離線教材觀看",timeoutMs=90000)
            val context=InstrumentationRegistry.getInstrumentation().targetContext
            val session=SessionStore(context)
            val api=Api(session.endpoint(),session.restore())
            val owner=requireNotNull(session.offlineOwner())
            val cache=OfflineStore(context,session,owner,api.base)
            kotlinx.coroutines.runBlocking {
                val lesson=cache.entries().single()
                val expected=api.bytes(lesson.endpoint+"/media")
                org.junit.Assert.assertTrue(expected.size>1024*1024)
                val encrypted=java.io.File(lesson.folder,"media")
                org.junit.Assert.assertNotEquals(expected.size.toLong(),encrypted.length())
                val header=encrypted.inputStream().use {stream->ByteArray(32).also {stream.read(it)}}
                org.junit.Assert.assertFalse(header.contentEquals(expected.copyOfRange(0,32)))
                val source=OfflineDataSource(cache,lesson)
                val offset=1024*1024-19
                val spec=androidx.media3.datasource.DataSpec.Builder()
                    .setUri("file:///offline.mp4").setPosition(offset.toLong()).setLength(73).build()
                org.junit.Assert.assertEquals(73L,source.open(spec))
                val actual=ByteArray(73)
                var read=0
                try {
                    while(read<actual.size) {
                        val count=source.read(actual,read,actual.size-read)
                        org.junit.Assert.assertTrue(count>0)
                        read+=count
                    }
                } finally {source.close()}
                org.junit.Assert.assertArrayEquals(expected.copyOfRange(offset,offset+73),actual)
                org.junit.Assert.assertTrue(OfflineStore(context,session,owner+1,api.base).entries().isEmpty())
                org.junit.Assert.assertTrue(lesson.transcript.any {row->row.string("text").contains("左表")})
                val expiry=lesson.expires
                lesson.lease.put("expires_at",System.currentTimeMillis()/1000-1)
                org.junit.Assert.assertFalse(cache.valid(lesson))
                lesson.lease.put("expires_at",expiry)
                java.io.RandomAccessFile(encrypted,"rw").use {file->
                    file.seek(12)
                    val original=file.read()
                    file.seek(12);file.write(original xor 1)
                    try {
                        val corrupt=OfflineDataSource(cache,lesson)
                        corrupt.open(androidx.media3.datasource.DataSpec.Builder().setUri("file:///offline.mp4").build())
                        try {
                            try {
                                corrupt.read(ByteArray(16),0,16)
                                org.junit.Assert.fail("Corrupt ciphertext was accepted")
                            } catch(expected:java.io.IOException) { /* authentication failed */ }
                        } finally {corrupt.close()}
                    } finally {file.seek(12);file.write(original)}
                }
            }
            tap("‹ 返回")
            tap("‹ 返回")
            tap("‹ 返回")
            tap("離線教材")
            tap("離線觀看")
            await("離線逐字稿")
            tap("返回離線教材")
            tap("刪除離線教材")
            await("目前沒有有效的離線教材")
        }
    }

    @Test fun studentRegistersRestoresAndLogsOut() {
        val store=SessionStore(InstrumentationRegistry.getInstrumentation().targetContext)
        store.clear()
        store.saveEndpoint(requireNotNull(args.getString("endpoint")))
        ActivityScenario.launch(MainActivity::class.java).use {activity->
            tap("學生自助註冊")
            input("姓名","New UI Student")
            input("Email","new-ui-"+java.util.UUID.randomUUID()+"@example.test")
            input("密碼",requireNotNull(args.getString("smoke_password")))
            tap("註冊並登入")
            await("你好，New UI Student")
            activity.recreate()
            await("你好，New UI Student")
            tap("我的課程")
            await("目前沒有資料")
            tap("登出")
            await("學生自助註冊")
            org.junit.Assert.assertNull(store.restore())
        }
    }

    @Test fun adminAnnouncementAndStudentRead() {
        login("admin").use {
            tap("通知中心")
            input("標題","Synthetic UI announcement")
            input("內容","Announcement body")
            tap("發送公告")
            await("公告已發送")
        }
        login("student").use {
            tap("通知中心")
            tap("未讀 · Synthetic UI announcement")
            await("Synthetic UI announcement")
            tap("全部標為已讀")
        }
    }

    @Test fun teacherAccessibleControls() {
        login("teacher").use {
            tap("課程管理")
            tap("Synthetic SQL")
            tap("影片管理")
            await("我有權使用及處理這些教材")
            val checkbox=compose.onNode(hasText("我有權使用及處理這些教材") and isToggleable())
            checkbox.performScrollTo().assertIsOff().performClick().assertIsOn()
            checkbox.performClick().assertIsOff()
        }
    }

    @Test fun adminResolvesReport() {
        login("student").use {
            tap("問題回報")
            input("問題描述","Resolve this test report")
            tap("送出")
            await("Resolve this test report")
        }
        login("admin").use {
            tap("問題回報")
            await("Resolve this test report")
            // Newest open report is visible; filter after selecting its current state.
            tap("篩選狀態：全部  ▾")
            tap("待處理")
            await("Resolve this test report")
            val section=compose.onNodeWithText("Resolve this test report")
            section.performScrollTo()
            // Filtered test may contain multiple reports; use the newest report's controls.
            val statuses=compose.onAllNodes(hasText("處理狀態：待處理  ▾") and hasClickAction())
            statuses[0].performScrollTo().performClick()
            tap("已解決")
            compose.onAllNodes(hasText("備註") and hasSetTextAction())[0].performScrollTo().performTextInput("Verified")
            compose.onAllNodes(hasText("更新") and hasClickAction())[0].performScrollTo().performClick()
            tap("篩選狀態：待處理  ▾")
            tap("已解決")
            await("Resolve this test report")
            await("處理備註：Verified")
        }
    }

    @androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
    @Test fun studentNativePlaybackProgress() {
        login("student").use {activity->
            tap("我的課程")
            tap("Synthetic SQL")
            tap("JOIN lesson")
            await("同步逐字稿")
            fun findPlayer(view:android.view.View):androidx.media3.ui.PlayerView? {
                if(view is androidx.media3.ui.PlayerView) return view
                if(view is android.view.ViewGroup) for(i in 0 until view.childCount) {
                    findPlayer(view.getChildAt(i))?.let{return it}
                }
                return null
            }
            var started=false
            val deadline=System.nanoTime()+30_000_000_000L
            while(!started && System.nanoTime()<deadline) {
                activity.onActivity {screen->
                    val view=findPlayer(screen.window.decorView)
                    val player=view?.player
                    if(player?.playbackState==androidx.media3.common.Player.STATE_READY) {
                        player.play()
                        started=true
                    }
                }
                if(!started) Thread.sleep(200)
            }
            org.junit.Assert.assertTrue("Real Media3 player failed to start",started)
            val store=SessionStore(InstrumentationRegistry.getInstrumentation().targetContext)
            val api=Api(store.endpoint(),store.restore())
            val course=kotlinx.coroutines.runBlocking{api.json("/courses").items().first{it.string("name")=="Synthetic SQL"}.getLong("id")}
            var progress=kotlinx.coroutines.runBlocking{api.json("/courses/$course/progress")}
            val end=System.nanoTime()+35_000_000_000L
            var playbackState=""
            while(progress.optInt("completed")==0 && System.nanoTime()<end) {
                Thread.sleep(700)
                compose.mainClock.advanceTimeBy(700)
                compose.waitForIdle()
                activity.onActivity {screen->
                    val player=findPlayer(screen.window.decorView)?.player
                    playbackState="position=${player?.currentPosition}, playing=${player?.isPlaying}, state=${player?.playbackState}, error=${player?.playerError?.errorCodeName}"
                }
                progress=kotlinx.coroutines.runBlocking{api.json("/courses/$course/progress")}
            }
            org.junit.Assert.assertEquals("Player $playbackState, progress $progress",1,progress.optInt("completed"))
            org.junit.Assert.assertTrue(progress.items().first().optLong("watched_ms")>=16000)
        }
    }

    @Test fun studentBottomNavigationAndDashboard() {
        login("student").use {
            await("學習總覽")
            await("修習課程")
            tap("學習")
            await("我的課程")
            tap("Synthetic SQL")
            await("學習進度")
            tap("‹ 返回")
            tap("首頁")
            await("你好，UI student")
            tap("短片")
            await("短影音牆")
            tap("消息")
            await("通知中心")
            tap("我的")
            await("個人資料")
        }
    }

    @Test fun adminViewsUsersAndReports() {
        login("admin").use {
            tap("使用者管理")
            await("student@example.test")
            compose.onNodeWithText("student@example.test").performScrollTo().assertIsDisplayed()
        }
    }
}
