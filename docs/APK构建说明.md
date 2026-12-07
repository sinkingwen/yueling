# Android APK 构建说明

项目已提供 `mobile/eas.json` 的 `preview` 配置，输出内部测试用 APK。构建前需有 Expo 账号，并确保源码中不包含真实 API Key 或个人数据。

```bash
cd mobile
npm install
npx eas-cli login
npx eas-cli build --platform android --profile preview
```

云端构建完成后，EAS 会提供下载地址。安装到真机后，在“服务端地址”中填写同一 Wi-Fi 下电脑的 `http://<局域网IP>:8000`；电脑端用 `HOST=0.0.0.0 ./run.sh` 启动。

本地构建可执行 `npx expo run:android`，但需要 JDK 17、Android Studio 和 Android SDK。每次提交验收包应记录版本、构建编号、源码提交号、下载校验值和真机测试结果。

本仓库只提供可复现配置；在未实际完成 EAS/本地构建与真机安装前，不应声称“APK 已产出或验证”。
