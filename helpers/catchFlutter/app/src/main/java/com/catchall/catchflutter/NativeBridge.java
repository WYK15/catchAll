package com.catchall.catchflutter;

import android.util.Log;

final class NativeBridge {
    private static final String TAG = "CatchFlutter";
    private static volatile boolean loaded = false;

    private NativeBridge() {}

    static boolean ensureLoaded() {
        if (loaded) {
            return true;
        }
        synchronized (NativeBridge.class) {
            if (loaded) {
                return true;
            }
            try {
                System.loadLibrary("catchflutter");
                loaded = true;
                return true;
            } catch (Throwable t) {
                Log.e(TAG, "Failed to load libcatchflutter.so", t);
                return false;
            }
        }
    }

    /**
     * @return 2 if newly patched, 1 if already patched, 0 if libflutter.so is not loaded yet,
     *         -1 if libflutter.so was found but no pattern matched or patching failed.
     */
    static native int nativePatchFlutter();
}
