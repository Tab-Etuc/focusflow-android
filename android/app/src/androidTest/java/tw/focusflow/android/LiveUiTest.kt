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
        compose.onNode(hasText(text) and hasClickAction()).performScrollTo().performClick()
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

    @Test fun adminViewsUsersAndReports() {
        login("admin").use {
            tap("使用者管理")
            await("student@example.test")
            compose.onNodeWithText("student@example.test").performScrollTo().assertIsDisplayed()
        }
    }
}
