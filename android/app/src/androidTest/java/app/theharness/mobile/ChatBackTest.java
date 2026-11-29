package app.theharness.mobile;

import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import androidx.lifecycle.Lifecycle;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class ChatBackTest {
    @Test public void systemBackClosesSettingsThenLeavesTheChat() throws Exception {
        try (var scenario = ActivityScenario.launch(MainActivity.class)) {
            var loaded = new CountDownLatch(1);
            var webField = MainActivity.class.getDeclaredField("web");
            var endpointField = MainActivity.class.getDeclaredField("endpoint");
            var pageField = MainActivity.class.getDeclaredField("settingsPage");
            var install = MainActivity.class.getDeclaredMethod("installSettingsBackBridge");
            webField.setAccessible(true);
            endpointField.setAccessible(true);
            pageField.setAccessible(true);
            install.setAccessible(true);
            var browser = new AtomicReference<WebView>();
            String origin = "https://fixture.invalid";
            scenario.onActivity(activity -> {
                var web = new WebView(activity);
                browser.set(web);
                try {
                    webField.set(activity, web);
                    endpointField.set(activity, origin);
                    install.invoke(activity);
                } catch (ReflectiveOperationException e) { throw new AssertionError(e); }
                activity.setContentView(web);
                web.getSettings().setJavaScriptEnabled(true);
                web.setWebViewClient(new WebViewClient() {
                    @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                        return new WebResourceResponse("text/html", "UTF-8", new ByteArrayInputStream("""
                            <input value="draft"><script>
                            history.pushState(null, '', '#chat');
                            window.openSettings = () => {
                                document.body.dataset.settings = 'open';
                                harnessNavigation.postMessage('settings-open');
                            };
                            harnessNavigation.onmessage = ({data}) => {
                                if (data !== 'back') return;
                                document.body.dataset.settings = 'closed';
                                harnessNavigation.postMessage('settings-closed');
                            };
                            </script>
                            """.getBytes(StandardCharsets.UTF_8)));
                    }
                    @Override public void onPageFinished(WebView view, String url) { loaded.countDown(); }
                });
                web.loadUrl(origin + "/ui/");
            });
            assertTrue("Fixture failed to load", loaded.await(10, TimeUnit.SECONDS));
            for (int i = 0; i < 2; i++) {
                scenario.onActivity(activity -> browser.get().evaluateJavascript("openSettings()", null));
                for (int j = 0; j < 50 && !hasSettingsPage(scenario, pageField); j++) Thread.sleep(100);
                assertTrue("WebView must register Settings with Android", hasSettingsPage(scenario, pageField));
                pressSystemBack();
                for (int j = 0; j < 50 && hasSettingsPage(scenario, pageField); j++) Thread.sleep(100);
                assertEquals(Lifecycle.State.RESUMED, scenario.getState());
                assertFalse("WebView must acknowledge closing Settings", hasSettingsPage(scenario, pageField));
                var state = new AtomicReference<String>();
                var inspected = new CountDownLatch(1);
                scenario.onActivity(activity -> browser.get().evaluateJavascript(
                    "[document.body.dataset.settings, document.querySelector('input').value, location.hash]",
                    result -> { state.set(result); inspected.countDown(); }));
                assertTrue(inspected.await(5, TimeUnit.SECONDS));
                assertEquals("[\"closed\",\"draft\",\"#chat\"]", state.get());
            }
            pressSystemBack();
            for (int i = 0; i < 50 && scenario.getState() == Lifecycle.State.RESUMED; i++) Thread.sleep(100);
            assertNotEquals(Lifecycle.State.RESUMED, scenario.getState());
        }
    }

    private static boolean hasSettingsPage(ActivityScenario<MainActivity> scenario, java.lang.reflect.Field field) {
        var result = new java.util.concurrent.atomic.AtomicBoolean();
        scenario.onActivity(activity -> {
            try { result.set(field.get(activity) != null); }
            catch (IllegalAccessException e) { throw new AssertionError(e); }
        });
        return result.get();
    }

    private static void pressSystemBack() throws Exception {
        var output = InstrumentationRegistry.getInstrumentation().getUiAutomation()
            .executeShellCommand("input keyevent KEYCODE_BACK");
        try (var stream = new android.os.ParcelFileDescriptor.AutoCloseInputStream(output)) {
            while (stream.read() != -1) { /* Wait for input command. */ }
        }
    }

    @SuppressWarnings("deprecation")
    @Test public void backLeavesChatEvenWhenWebViewHasHistory() throws Exception {
        try (var scenario = ActivityScenario.launch(MainActivity.class)) {
            var loaded = new CountDownLatch(1);
            var field = MainActivity.class.getDeclaredField("web");
            field.setAccessible(true);
            var browser = new java.util.concurrent.atomic.AtomicReference<WebView>();
            scenario.onActivity(activity -> {
                var web = new WebView(activity);
                try { field.set(activity, web); }
                catch (IllegalAccessException e) { throw new AssertionError(e); }
                browser.set(web);
                activity.setContentView(web);
                web.setWebViewClient(new WebViewClient() {
                    @Override public void onPageFinished(WebView view, String url) {
                        if (url.equals("about:blank#current")) loaded.countDown();
                        else if (url.equals("about:blank")) web.loadUrl("about:blank#current");
                    }
                });
                web.loadUrl("about:blank");
            });
            assertTrue("Fixture did not navigate", loaded.await(10, TimeUnit.SECONDS));
            scenario.onActivity(activity -> {
                assertTrue("Fixture needs a previous WebView page", browser.get().canGoBack());
                activity.onBackPressed();
            });
            for (int i = 0; i < 50 && scenario.getState() == Lifecycle.State.RESUMED; i++) {
                Thread.sleep(100);
            }
            assertNotEquals("Back must leave the chat, not navigate the WebView history",
                Lifecycle.State.RESUMED, scenario.getState());
        }
    }
}
