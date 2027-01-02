# catchFlutter

用于配合 `catchAll` 在已安装 LSPosed 的测试机上抓取 Flutter 应用 HTTPS 流量的轻量级 LSPosed 模块。

## 原理

Flutter 应用使用内置在 `libflutter.so` 中的 BoringSSL 校验服务端证书，不会读取 Android 系统/用户 CA 证书库。本模块在目标进程加载 `libflutter.so` 时，通过 `dl_iterate_phdr` 定位其可执行段并匹配 BoringSSL 的 `ssl_verify_peer_cert` / `ssl_crypto_x509_session_verify_cert_chain` 特征码，直接将其修补为返回校验通过，无需外部 Hook 框架依赖。

支持架构：`arm64-v8a`、`armeabi-v7a`、`x86_64`、`x86`（已启用 16KB 页大小对齐）。

## 编译

```bash
cd helpers/catchFlutter
ANDROID_HOME=/Users/leo/Developer/SDKs/Android/sdk ./gradlew :app:assembleRelease
```

生成的 APK 位于：

`app/build/outputs/apk/release/app-release.apk`

## 安装与使用

1. 安装 APK 到测试机：
   ```bash
   adb install -r app/build/outputs/apk/release/app-release.apk
   ```
2. 打开 **LSPosed 管理器 → 模块 → catchFlutter**，开启模块并勾选需要抓包的 Flutter 应用（例如「霸王茶姬」`com.chagee.application.cn`）。
3. 强行停止并重新启动目标应用。
4. 查看日志确认已生效：
   ```bash
   adb logcat -s CatchFlutter
   ```
   正常会看到 `Matched ... at +0x...` 和 `Patched libflutter.so successfully`。
