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
    private fun await(text: String, substring: Boolean = false) {
        compose.waitUntil(30000) {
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
            await("左表",substring=true)
            await("JOIN lesson · 00:02")
            tap("JOIN lesson · 00:02")
            await("同步逐字稿")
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
            compose.waitUntil(30000) {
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

    @Test fun adminViewsUsersAndReports() {
        login("admin").use {
            tap("使用者管理")
            await("student@example.test")
            compose.onNodeWithText("student@example.test").performScrollTo().assertIsDisplayed()
        }
    }
}
