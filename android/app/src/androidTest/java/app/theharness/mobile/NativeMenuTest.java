package app.theharness.mobile;

import android.graphics.Bitmap;
import android.graphics.Rect;
import android.view.ViewGroup;
import android.webkit.WebView;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class NativeMenuTest {
    @Test public void compactTabOverlaysChatAndOpensMenuOnBlankPage() throws Exception {
        var instrumentation = InstrumentationRegistry.getInstrumentation();
        try (var scenario = ActivityScenario.launch(MainActivity.class)) {
            var endpoint = MainActivity.class.getDeclaredField("endpoint");
            endpoint.setAccessible(true);
            var open = MainActivity.class.getDeclaredMethod("openConversation");
            open.setAccessible(true);
            var host = new AtomicReference<ViewGroup>();
            scenario.onActivity(activity -> {
                try {
                    endpoint.set(activity, "https://127.0.0.1:1");
                    open.invoke(activity);
                } catch (ReflectiveOperationException e) { throw new AssertionError(e); }
                var content = (ViewGroup) activity.findViewById(android.R.id.content);
                var root = (ViewGroup) content.getChildAt(0);
                host.set(root);
                var web = (WebView) root.getChildAt(0);
                web.stopLoading();
                web.loadData("<body style='background:#101820'></body>", "text/html", "UTF-8");
            });
            instrumentation.waitForIdleSync();
            var menuBounds = new Rect();
            scenario.onActivity(activity -> {
                var root = host.get();
                var web = root.getChildAt(0);
                var menu = root.getChildAt(1);
                assertEquals(0, web.getTop());
                assertEquals(root.getHeight(), web.getHeight());
                assertEquals(0, menu.getTop());
                assertTrue(Math.abs(menu.getLeft() + menu.getRight() - root.getWidth()) <= 1);
                assertTrue(menu.getGlobalVisibleRect(menuBounds));
                assertEquals(activity.getString(R.string.native_menu), menu.getContentDescription());
            });
            var automation = instrumentation.getUiAutomation();
            var capture = automation.takeScreenshot();
            try (var output = instrumentation.getTargetContext().openFileOutput("native-menu-test.png", 0)) {
                assertTrue(capture.compress(Bitmap.CompressFormat.PNG, 100, output));
            }
            automation.executeAndWaitForEvent(() -> {
                instrumentation.sendPointerSync(android.view.MotionEvent.obtain(0, 0,
                    android.view.MotionEvent.ACTION_DOWN, menuBounds.centerX(), menuBounds.top + 10, 0));
                instrumentation.sendPointerSync(android.view.MotionEvent.obtain(0, 0,
                    android.view.MotionEvent.ACTION_UP, menuBounds.centerX(), menuBounds.top + 10, 0));
            }, event -> event.getEventType() == android.view.accessibility.AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED, 5000).recycle();
            assertFalse(automation.getRootInActiveWindow().findAccessibilityNodeInfosByText("Diagnostic local").isEmpty());
        }
    }
}
