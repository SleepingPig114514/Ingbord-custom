# Ingbord 本地定制版

本仓库是 [Miatoo/Ingbord](https://github.com/Miatoo/Ingbord)（作者：**Miatoo**）的**本地定制衍生版**，不是原项目的官方发行。

- 上游项目：https://github.com/Miatoo/Ingbord
- 基线版本：**v1.0.1-oss**（本仓库 `package.json` 的 `version` 与上游一致）
- 本仓库：https://github.com/SleepingPig114514/Ingbord-custom

## 许可证

原项目采用 **CC-BY-NC-SA-4.0**（署名—非商业性使用—相同方式共享 4.0 国际）。本仓库是其衍生作品，按**同一协议**发布：

- 保留原作者 Miatoo 的署名，保留原始 `LICENSE` 文件；
- **不得商用**（NonCommercial）；
- 再分发本仓库或其修改版，必须沿用 CC-BY-NC-SA-4.0；
- 本仓库所有改动同样受该协议约束，不额外附加限制。

如需商用，必须另行取得原作者的单独授权。

## 修改清单

以下改动均在 v1.0.1-oss 原码基础上完成，逐条写明文件与方法。

### 1. 生成镜头图时姿态叠加改为覆盖

- 文件：`src/utils/drawingLayers.ts`
- 方法：`appendPoseLayer` 在拼装图层时先过滤掉已有的 `role === 'pose'` 层，再插入新生成的姿态层。
- 原因：原版每点一次「生成镜头图」就多叠一张姿态透明层，叠几层后画面脏、导出也脏。现在新图直接替换旧姿态层，其余绘制层保留。

### 2. 切换同级标签页丢 3D 姿态

- 文件：`src/features/storyboard/components/MainWorkspace.tsx`
- 方法：把 `Pose3DView` 改为**常驻挂载**——3D 视图容器一直在 DOM 里，切到别的视图时只把外层 `display` 设为 `none`（`viewMode === 'pose3d' ? 'flex' : 'none'`），其他视图按需渲染在其后。
- 原因：原版按 `viewMode` 条件渲染，切走即卸载组件，Three.js 场景被销毁，再切回来姿态和机位全丢。

### 3. 3D 姿态随工程持久化（原版没有）

- 文件：`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：新增 `captureScene` / `restoreScene`（内部实现 `captureSceneData` / `restoreSceneData`），序列化内容为：
  - 每个角色的**根变换**（位置/旋转/缩放）；
  - 每根**骨骼的四元数**旋转；
  - **相机**状态（机位与朝向）。
- 写入位置：`shot.sourceParams.pose3d.scene`。
- 写回时机：切换镜头时、关闭/离开页面前、以及每 10 秒的自动写回（`window.setInterval(persist, 10000)`）；载入镜头时若 `sourceParams.pose3d.scene` 存在则调 `restoreSceneData` 还原。
- 原因：原版 3D 姿态只活在内存里，换镜头或刷新就归零，分镜无法回溯。

### 4. 多 LOD 模型的骨骼恢复修复

- 文件：`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：恢复姿态时**遍历 `skeleton.bones` 全表**，而不是只 `traverse` 场景图；并对「图里有、但不在 `skeleton.bones` 列表里的骨骼」做兜底处理，再按父级是否在 `skeleton.bones` 中判定骨骼层级根。
- 原因：一个模型可能带多套 skeleton，部分骨骼挂在场景图之外的独立节点上，只 `traverse` 会漏掉它们，恢复后姿态错位或部分骨骼不动。

### 5. 保存 / 另存为给出可见提示

- 文件：`src/features/storyboard/components/Header.tsx`
- 方法：保存成功后调用 `showSaveNotice('已保存：<路径>', 'ok')`，给出可见反馈。
- 原因：原版保存后界面无任何提示，用户不确定是否写盘成功。

### 6. 桌面桥注入

- 文件：`public/desktop-shim.js`（新增）、`index.html`
- 方法：`desktop-shim.js` 把 `window.clapboardDesktop` 接到本机 `/api/desktop/*` 磁盘工程库；`index.html` 在 `main.tsx` 之前以普通 script 引入 `/Ingbord/desktop-shim.js`。
- 说明：这一层只在使用 `tools/` 里的桌面安装层时才真正生效，纯浏览器打开时对应接口不存在。

## 桌面安装层（`tools/` 三个文件）

| 文件 | 作用 |
|---|---|
| `tools/Ingbord.bat` | 双击入口，用 `pythonw`/`py -w` 静默拉起 `ingbord-app.py` |
| `tools/ingbord-app.py` | 本地服务：绑 `127.0.0.1:8731`，托管 `dist` 静态文件 + `/api/desktop/*` 磁盘工程库 + 系统对话框接口 |
| `tools/edge-app-launch.py` | 用 Edge 的 `--app` 模式开一个独立窗口指向 `127.0.0.1:8731` |

**为什么存在：**

- 浏览器页面无法调用系统的打开/保存对话框，工程文件只能下载到默认下载目录，无法「就地保存到指定路径」；
- 浏览器里的键盘手势（Ctrl+滚轮缩放、Ctrl+W、F5 等）会干扰绘图与 3D 视图操作，误触即丢未保存内容。

**工作方式：**

1. `Ingbord.bat` 启动 `ingbord-app.py`；
2. 服务在 `127.0.0.1:8731` 提供 `dist` 页面与 `/api/desktop/*` 接口（工程读写、系统对话框）；
3. `edge-app-launch.py` 用 Edge `--app` 起独立窗口，没有地址栏与标签页，键盘手势不再干扰；
4. 工程数据落在 `tools/ingbord-data`。

## 已知限制

以下都是**当前实现的实际限制**，不是待办清单的修辞：

- `tools/edge-app-launch.py` 里 Edge 路径**写死**为 `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`。64 位机器上 Edge 通常装在 `C:\Program Files\Microsoft\Edge\Application\`，需自行改这一行。
- `tools/ingbord-app.py` 里 `_DIALOG_PYTHON` **写死**为 `C:/Python314/python.exe`；该文件不存在时会回退到 `sys.executable`（多数情况可用，但若回退的解释器缺依赖则对话框不可用）。
- 端口**固定 8731**，被占用时服务起不来，没有自动换端口的逻辑。
- **只支持 Windows**（`.bat` 入口、Edge 路径、PowerShell 探测进程都按 Windows 写）。
- 源码改动需要自行 `npm install` 后构建；`dist/` 已构建并提交，**直接用不需要装 Node**。

## 使用

直接跑构建产物（推荐，不需要 Node）：

1. 把整个仓库放到任意目录；
2. 双击 `tools/Ingbord.bat`（或 `python tools/ingbord-app.py`）；
3. 浏览器打开 `http://127.0.0.1:8731`，或用 `python tools/edge-app-launch.py` 开独立窗口。

改源码：

```bash
npm install
npm run dev      # 开发
npm run build    # 构建到 dist/
```

## 上游同步说明

本仓库不是原项目的 fork 式安全合并，而是「按本地需求覆盖文件」的发布版：`src/` 下被修改的文件已整体替换为本地版本。若上游发布新版本，直接 `git pull` 上游再覆盖会产生冲突，需要人工比对，不能假定可自动合并。

## 致谢

原项目作者 **Miatoo**，及其开源发布的 [Ingbord](https://github.com/Miatoo/Ingbord)。本仓库的绝大部分代码来自原项目。
