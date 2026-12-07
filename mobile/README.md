# 悦龄 Expo 原生端

同一套后端 API 的原生 Android/iOS 客户端，补足 PWA 在局域网 HTTP 下的语音限制，并使用系统通知。

## 运行

```powershell
cd mobile
npm install
npx expo prebuild
npx expo run:android
```

需要 JDK 17 + Android Studio/SDK。连接页填写服务端地址：

- Android 模拟器：`http://10.0.2.2:8000`
- 真机：`http://<电脑局域网IP>:8000`（同一 Wi-Fi）

## 已实现

- 原生语音识别（`expo-speech-recognition`）
- 语音播报（`expo-speech`）
- 拨号 / 短信（`Linking` + `expo-sms`）
- 提醒的本地系统通知（`expo-notifications`）：打开「提醒」授权，每条提醒只安排一个本地通知，语音取消和列表撤销会同步取消本机通知。
- 助手 / 订单 / 提醒 / 我的四个页面
- 意图理解结果展示（点击“理解：…”查看轨迹）
- 照护模式（大字、较慢播报、高对比度、简化导航）
- 字号、语速、音量、语音开关与服务端切换

## 打包 APK

推荐使用仓库已配置的 EAS `preview` 云端构建，产物为内部测试 APK：

```powershell
cd mobile
npm install
npx eas-cli login
npx eas-cli build --platform android --profile preview
```

本地 Release 构建需先执行 `npx expo prebuild`，然后进入 `android` 运行 `./gradlew assembleRelease`（Windows 使用 `.\gradlew assembleRelease`）。完整步骤和验收注意事项见 `docs/APK构建说明.md`。

## 说明

- 界面中的外卖为沙箱订单，模拟支付，不扣款；
- 电话/短信最后一步由系统应用完成；
- 通知权限被拒绝时，提醒仍保存在服务端，但不会弹系统通知；
- 真机验收：设置两条短时提醒，反复刷新列表；取消一条后锁屏，核对保留项只通知一次、取消项不通知。Android 如未授权「闹钟和提醒」，通知可能延迟；修改原生权限后需重新构建 App。
- 已安排的本机通知可在离线时触发；其他设备的取消或重置须等本机回到前台并连接服务端后同步。
- 原生语音识别需要开发版/正式包，Expo Go 不支持该模块。
- 仓库提供的是可复现构建配置；APK 只有在 EAS/本地构建并完成真机安装后才算通过验收。
