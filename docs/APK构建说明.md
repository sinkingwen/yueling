# Android APK 构建说明

要装到 Android 手机上试，可以用 `mobile/eas.json` 里的 `preview` 配置打一个测试 APK。先准备 Expo 账号，检查源码里没有真实密钥或个人资料，再运行下面的命令。

```bash
cd mobile
npm install
npx eas-cli login
npx eas-cli build --platform android --profile preview
```

EAS 打包结束后会给下载地址。把 APK 装到手机上，手机和电脑连同一个 Wi-Fi，在 App 的「服务端地址」填 `http://<局域网IP>:8000`。电脑用 macOS / Linux 就运行 `HOST=0.0.0.0 ./run.sh`；用 Windows 就先装好后端依赖，再运行 `.\start.ps1`。

本地构建可执行 `npx expo run:android`，但需要 JDK 17、Android Studio 和 Android SDK。每次提交验收包应记录版本、构建编号、源码提交号、下载校验值和真机测试结果。

App 能连上服务端后，再测通知权限。设两条快到期的提醒，取消其中一条，然后锁屏。记下保留的那条是不是只响一次，取消的那条是不是没响。如果从另一台设备取消，收通知的手机要重新连上服务端才能同步。结果填到 [真机测试模板](research/真机测试记录模板.md)。

仓库里没有已经验收的 APK。要试陪伴，请打开网页版，原生端还没有这个入口。
