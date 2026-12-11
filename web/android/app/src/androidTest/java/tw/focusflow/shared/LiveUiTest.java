package tw.focusflow.shared;

import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

@RunWith(AndroidJUnit4.class)
public class LiveUiTest {
    private String js(ActivityScenario<MainActivity> scenario, String script) throws Exception {
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<String> result = new AtomicReference<>("");
        scenario.onActivity(activity -> activity.getBridge().getWebView().evaluateJavascript(script, value -> {
            result.set(value);
            done.countDown();
        }));
        assertTrue("WebView JS timed out", done.await(10, TimeUnit.SECONDS));
        return result.get();
    }

    private void waitFor(ActivityScenario<MainActivity> scenario, String predicate) throws Exception {
        long deadline = android.os.SystemClock.elapsedRealtime() + 45000;
        do {
            if ("true".equals(js(scenario, "Boolean(" + predicate + ")"))) return;
            Thread.sleep(250);
        } while (android.os.SystemClock.elapsedRealtime() < deadline);
        throw new AssertionError("WebView condition timed out: " + predicate);
    }

    private void has(ActivityScenario<MainActivity> scenario, String text) throws Exception {
        waitFor(scenario, "document.body && document.body.innerText.includes(" + JSONObject.quote(text) + ")");
    }

    private void click(ActivityScenario<MainActivity> scenario, String name) throws Exception {
        String button = "Array.from(document.querySelectorAll('button')).find(b=>b.innerText.trim()==="
                + JSONObject.quote(name) + "&&b.getBoundingClientRect().width>0&&!b.disabled)";
        waitFor(scenario, button);
        js(scenario, button + ".click()");
    }

    private void nav(ActivityScenario<MainActivity> scenario, String name) throws Exception {
        js(scenario, "(()=>{let m=document.querySelector('button[aria-label=選單]');if(m&&m.getBoundingClientRect().width)m.click()})()");
        click(scenario, name);
    }

    private void fill(ActivityScenario<MainActivity> scenario, String selector, String value) throws Exception {
        waitFor(scenario, "document.querySelector(" + JSONObject.quote(selector) + ")");
        js(scenario, "(()=>{let e=document.querySelector(" + JSONObject.quote(selector)
                + ");Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value').set.call(e,"
                + JSONObject.quote(value) + ");e.dispatchEvent(new Event('input',{bubbles:true}));})()");
    }

    @Test public void loginDownloadAndSaveNote() throws Exception {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            waitFor(scenario, "window.Capacitor&&Capacitor.isNativePlatform()&&crypto.subtle&&document.querySelector('input[type=email]')");
            js(scenario, "window.vaultResult='pending';(async()=>{try{let p=Capacitor.Plugins.FocusFlowVault,s=await p.seal({purpose:'test',value:'hello'});"
                    + "let r=await p.unseal({purpose:'test',value:s.value}),c=await p.clock(),blocked=false;"
                    + "try{await p.unseal({purpose:'wrong',value:s.value})}catch(e){blocked=true}"
                    + "window.vaultResult=(r.value==='hello'&&s.value!=='hello'&&blocked&&c.boot>=0&&c.elapsed>0)?'ok':'failed'}catch(e){window.vaultResult='failed'}})()");
            waitFor(scenario, "window.vaultResult!=='pending'");
            assertEquals("\"ok\"", js(scenario, "window.vaultResult"));
            fill(scenario, "input[type=url]", InstrumentationRegistry.getArguments().getString("base"));
            fill(scenario, "input[type=email]", "student@example.test");
            fill(scenario, "input[type=password]", InstrumentationRegistry.getArguments().getString("password"));
            click(scenario, "登入");
            has(scenario, "你好，UI student");
            nav(scenario, "離線筆記");
            waitFor(scenario, "document.querySelector('textarea')&&!document.querySelector('textarea').disabled");
            fill(scenario, "textarea", "Native encrypted note");
            click(scenario, "儲存筆記");
            has(scenario, "筆記已儲存");
            nav(scenario, "我的課程");
            has(scenario, "Synthetic SQL");
            js(scenario, "Array.from(document.querySelectorAll('button')).find(b=>b.innerText.includes('Synthetic SQL')).click()");
            has(scenario, "JOIN lesson");
            js(scenario, "Array.from(document.querySelectorAll('button')).find(b=>b.innerText.includes('JOIN lesson')).click()");
            waitFor(scenario, "document.querySelector('video')&&document.querySelector('video').readyState>0");
            click(scenario, "下載離線教材");
            has(scenario, "已加密下載至離線教材");
        }
    }

    @Test public void restoreWithoutNetwork() throws Exception {
        // The smoke harness has stopped its isolated API before this second process starts.
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            has(scenario, "你好，UI student");
            nav(scenario, "離線筆記");
            waitFor(scenario, "document.querySelector('textarea')&&document.querySelector('textarea').value==='Native encrypted note'");
            nav(scenario, "離線教材");
            click(scenario, "離線播放");
            waitFor(scenario, "document.querySelector('video')&&document.querySelector('video').readyState>0");
            js(scenario, "document.querySelector('video').play().catch(()=>{})");
            waitFor(scenario, "document.querySelector('video').currentTime>0");
            js(scenario, "document.querySelector('video').currentTime=12");
            waitFor(scenario, "document.querySelector('video').currentTime>=11");
        }
    }
}
