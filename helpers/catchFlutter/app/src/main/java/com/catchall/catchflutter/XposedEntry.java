package com.catchall.catchflutter;

import android.util.Log;

import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage;

public final class XposedEntry implements IXposedHookLoadPackage {
    private static final String TAG = "CatchFlutter";
    private static volatile boolean patched = false;

    @Override
    public void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) {
        if (lpparam == null || lpparam.packageName == null) {
            return;
        }
        if ("com.catchall.catchflutter".equals(lpparam.packageName)) {
            return;
        }

        if (!NativeBridge.ensureLoaded()) {
            return;
        }

        Log.i(TAG, "Loaded in package: " + lpparam.packageName + " (process: " + lpparam.processName + ")");
        tryPatch("handleLoadPackage");

        hookRuntimeLoad(lpparam.packageName);
        hookFlutterJni(lpparam.classLoader, lpparam.packageName);
    }

    private void hookRuntimeLoad(final String pkg) {
        for (String method : new String[]{"loadLibrary0", "load0"}) {
            try {
                XposedBridge.hookAllMethods(Runtime.class, method, new XC_MethodHook() {
                    @Override
                    protected void afterHookedMethod(MethodHookParam param) {
                        if (patched) {
                            return;
                        }
                        if (mentionsFlutter(param.args)) {
                            tryPatch("Runtime." + method + "(" + pkg + ")");
                        }
                    }
                });
            } catch (Throwable t) {
                Log.w(TAG, "Failed to hook Runtime." + method, t);
            }
        }
    }

    private void hookFlutterJni(ClassLoader classLoader, final String pkg) {
        if (classLoader == null) {
            return;
        }
        try {
            Class<?> flutterJni = XposedHelpers.findClassIfExists(
                    "io.flutter.embedding.engine.FlutterJNI", classLoader);
            if (flutterJni == null) {
                return;
            }
            // Only hook Java methods here. Hooking native methods (like nativeInit) before
            // libflutter.so runs RegisterNatives in JNI_OnLoad can cause RegisterNatives to fail.
            XposedBridge.hookAllMethods(flutterJni, "loadLibrary", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    if (!patched) {
                        tryPatch("FlutterJNI.loadLibrary(" + pkg + ")");
                    }
                }
            });
            XposedBridge.hookAllMethods(flutterJni, "init", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    if (!patched) {
                        tryPatch("FlutterJNI.init(" + pkg + ")");
                    }
                }
            });
        } catch (Throwable t) {
            Log.w(TAG, "Failed to hook FlutterJNI", t);
        }
    }

    private static boolean mentionsFlutter(Object[] args) {
        if (args == null) {
            return false;
        }
        for (Object arg : args) {
            if (arg instanceof String) {
                String value = (String) arg;
                if ("flutter".equals(value) || value.endsWith("libflutter.so") || value.contains("/libflutter.so")) {
                    return true;
                }
            }
        }
        return false;
    }

    private static void tryPatch(String trigger) {
        if (patched) {
            return;
        }
        int result = NativeBridge.nativePatchFlutter();
        if (result == 2) {
            patched = true;
            Log.i(TAG, "Patched libflutter.so successfully via " + trigger);
        } else if (result == 1) {
            patched = true;
        } else if (result < 0) {
            Log.w(TAG, "libflutter.so found via " + trigger + " but patching did not succeed");
        }
    }
}
