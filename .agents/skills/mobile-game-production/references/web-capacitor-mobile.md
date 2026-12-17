# Mobile Web, Capacitor Hybrid & Lightweight Engines Reference

## Mobile Browser & WebGPU Realities
- **Safari 26 / iOS 26:** WebGPU is enabled by default in Safari 26 and `WKWebView` on iOS 26+ (graduated from iOS 18.2+ experimental toggles). Always retain an explicit **WebGL2** fallback path (`three.js` `WebGLRenderer`) for iOS `<= 18` devices.
- **Chrome Android:** WebGPU is stable from **Chrome 121+** on Android 12+ Qualcomm Adreno and Arm Mali GPUs; detect `navigator.gpu?.requestAdapter()` cleanly before selecting `WebGPURenderer`.
- **iOS `WKWebView` OOM Trap (Critical):** `webglcontextlost` or WebGPU `device.lost` / sudden white/black reloads in iOS Safari or `WKWebView` are overwhelmingly unrecoverable **Jetsam OOM process kills**—often emitting zero JS exceptions.
  - **Pin a fixed Wasm memory ceiling** (`INITIAL_MEMORY == MAXIMUM_MEMORY` under `<= 256–512 MB`); dynamic `memory.grow` frequently fails contiguous OS allocations on iOS.
  - Explicitly call `.dispose()` / `buffer.destroy()` / `texture.destroy()` on scene transitions.
  - Listen for `webglcontextlost` (`e.preventDefault()`) / `device.lost` and Capacitor `appStateChange` to rebuild GPU resources after OS backgrounding.

## Viewport, Safe Areas & Mobile Input Hygiene
- Include `<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">` in `index.html`.
- Keep interactive canvas margins clear of the iOS Dynamic Island, Home Indicator, and Android 16 edge-to-edge cutouts:

```css
html, body, #game-canvas {
  margin: 0; width: 100%; height: 100%;
  overflow: hidden; overscroll-behavior: none;
  touch-action: none; user-select: none; -webkit-user-select: none;
}
.hud-safe {
  padding: env(safe-area-inset-top) env(safe-area-inset-right)
           env(safe-area-inset-bottom) env(safe-area-inset-left);
}
```

- Unlock Web Audio (`AudioContext.resume()`) strictly inside the first `pointerdown` / `touchend` user gesture and suspend audio on `visibilitychange` (`document.hidden`).
- Transcode glTF textures with `gltfpack` `-tc color -tu normal,attrib -tl 1024` (`KTX2Loader` + `BasisTextureLoader`) so mobile GPUs sample hardware ASTC/ETC2 rather than decompressing PNGs into `RGBA8` RAM.

## Capacitor 6/7/8 Store Wrapper Checklist
- Package the Vite `dist/` bundle offline inside the native app (no remote game-code `server.url` in production—App Store Review rejects thin live-website wrappers without native integration).
- **Mandatory Capacitor Release Guards:**
  - Set `server.cleartext: false` and `android.allowMixedContent: false` in `capacitor.config.*`.
  - Wire native haptics (`@capacitor/haptics`), lifecycle (`@capacitor/app` `appStateChange`), and native StoreKit 2 / Play Billing 8 / ATT / UMP plugins rather than browser payment popups inside digital-goods games.
  - Configure Android project Gradle/SDK to target **API 36**, build **16 KB aligned** `.aab` (`arm64-v8a`), and bundle iOS `PrivacyInfo.xcprivacy` + `NSUserTrackingUsageDescription` in `ios/App/App/`.
  - Verify the Capacitor project via `python scripts/mobile_release_pipeline.py audit-mobile-project <dir> --engine web`.
- **Unresolved:** Exact Capacitor 8 minor-version plugin compatibility matrix for third-party IAP/UMP plugins—pin explicit versions in `package.json` and run native Xcode 26 + Gradle builds on CI.

## When to Pick Lightweight Mobile Engines Over Full 3D Engines
| Stack | Base Runtime | Best Fit | Avoid When |
|---|---|---|---|
| **Defold** (C++/Lua) | `~1–3 MB` | Hyper-casual, 2D/light-3D, instant/mini-games where `< 20 MB` install size drives CPI/CTR | Heavy 3D PBR/custom render pipelines or large C#/C++ teams |
| **Flutter Flame** | `~15–25 MB` | App-first mobile shells embedding 2D games/puzzles sharing Dart state | 3D worlds, console/PC parity, or shader-heavy combat |
| **Three.js + Capacitor** | Web + WebView | Simultaneous web portal + store-wrapped casual/2D/stylized-3D | Heavy 3D scenes needing native ADPF thermal control or large Wasm heaps |
