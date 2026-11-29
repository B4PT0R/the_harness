package app.theharness.mobile;

import android.webkit.WebView;
import android.webkit.WebViewClient;
import androidx.lifecycle.Lifecycle;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class ChatBackTest {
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
