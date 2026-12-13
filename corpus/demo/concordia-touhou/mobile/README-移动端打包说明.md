# 幻想乡日常 · 移动端打包指南（A2 纯本地离线方案）

本目录基于 **Pyodide (WebAssembly) + PWA + Capacitor**，100% 复用 `play/` 的无头 Python 游戏引擎（`app_session.py`、`core/`、`sidequest/`、`combat/duel.py`、`gm.py`），**无需后端服务器**，包含首页内置 API 配置、139 位角色选择、28 天四季日历、商铺/产业/背包/存档导出导入，以及回合制文字符卡对决。

---

## 一、平时修改 `play/` 代码后的同步命令

每次改动了 `play/` 下的 Python 逻辑或剧情数据，执行一次即可同步到移动端：

```powershell
python build_bundle.py
```

它会把无头 Python 核心与 `playdata_world.json` 打包到 `www/py_bundle.zip`（约 800 KB，自动排除 `pygame`、`saves/` 与个人 `API配置.txt`）。

---

## 二、先在电脑/手机浏览器本地试玩（零安装，10 秒）

```powershell
cd corpus\demo\concordia-touhou\mobile
python -m http.server 8765 --directory www
```

浏览器打开 `http://127.0.0.1:8765` 即可试玩（同局域网手机也可以直接访问你电脑的局域网 IP:8765）。

---

## 三、发给 iOS 朋友最快方式：免费 PWA（0 元 / 免 Mac）

1. 把 `mobile/www/` 文件夹部署到 **GitHub Pages**、**Cloudflare Pages** 或 **Vercel**（全免费）。
2. iOS 朋友用 Safari 打开链接 → 点底部「分享」→ **「添加到主屏幕」**。
3. 桌面出现独立图标，打开是全屏无地址栏的原生感 App；首次加载后 Service Worker 会缓存资源，后续断网也能纯离线运行。

---

## 四、打包 Android APK（Windows 本机直接可打）

前提：本机已安装 Node.js 18+ 与 Android Studio（含 Android SDK）。

```powershell
cd corpus\demo\concordia-touhou\mobile
npm install
npx cap add android
npm run cap:sync
npx cap open android
```

在 Android Studio 中点击 **Build → Build Bundle(s) / APK(s) → Build APK(s)**，即可产出 `.apk` 发群里给朋友直接安装。

> **可选：彻底离线包体（不依赖首次联网拉取 Pyodide CDN）**  
> 如果希望朋友装完 APK **第一次打开也不需要任何网络**，从 [Pyodide Releases](https://github.com/pyodide/pyodide/releases) 下载 `pyodide-core-0.27.4.tar.bz2` 解压到 `www/pyodide/`（保留 `pyodide.js`、`pyodide.asm.js`、`pyodide.asm.wasm`、`python_stdlib.zip` 即可，约 12 MB），`pyodide-worker.js` 会自动优先读取本地 `./pyodide/`。

---

## 五、打包 iOS `.ipa`（TestFlight 或 SideStore）

在 macOS（或 GitHub Actions macOS runner）上执行：

```bash
cd corpus/demo/concordia-touhou/mobile
npm install
npx cap add ios
npm run cap:sync
npx cap open ios
```

在 Xcode 中选择 Team 签名后：
- 有 Apple Developer 账号（\$99/年）：Archive → Distribute App → **TestFlight**，发链接给朋友一键安装；
- 无开发者账号：导出未签名 `.ipa`，朋友通过 **SideStore** 侧载。
