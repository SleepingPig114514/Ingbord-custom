# Ingbord 本地定制版

本仓库是 [Miatoo/Ingbord](https://github.com/Miatoo/Ingbord)（作者：**Miatoo**）的**本地定制衍生版**，不是原项目的官方发行。

> 本页 = 本仓库相对上游 v1.0.1-oss 的全部改动。上游原版说明（未改动、非主页）：[English](README-upstream.md) · [中文](README-zh.md)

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

### 7. 3D 姿态编辑器统一撤销队列

- 文件：`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：一个 `undoStackRef` / `redoStackRef`（`MAX_POSE_UNDO = 30`），快照类型为 `Pose3DScene`。以下操作**全部压同一个栈**：姿态预设、骨骼旋转、骨骼位移（移动模式）、IK 目标点拖动、视角 fov、相机倾斜、模型颜色、增删角色、增删道具、拖拽相机、相机预设。
- 快捷键：`Ctrl+Z` 撤销，`Ctrl+Y` 或 `Ctrl+Shift+Z` 重做，捕获级监听（先于画布自身的冒泡监听）。
- 原因：此前各操作各自记账或干脆不入栈，撤销只覆盖部分路径，用户无法按操作顺序回退。

### 8. 分镜列表撤销 / 重做

- 文件：`src/store/projectStore.ts`
- 方法：模块级 `shotHistory` / `shotFuture`，上限 `MAX_SHOT_HISTORY = 50`；`updateShot` 新增 `opts.history: 'push' | 'merge' | 'skip'`，**同一镜头 900ms 内的连续改动合并为一步**（`MERGE_WINDOW_MS = 900`，按镜头 id + 时间窗判定）；对外暴露 `undoShots` / `redoShots` / `undoDepth` / `redoDepth`。
- 原因：拖动滑块一类高频改动若逐帧压栈，一次拖动就会占满整个撤销队列，撤销要按几十次才退得回一步。

### 9. 模型颜色（tint）随工程持久化

- 文件：`src/types/index.ts`、`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：`Pose3DScene.tint` 与 `sourceParams.pose3d.tint` **同步写**（`{ color, strength }`，强度 0~1），载入镜头时优先读 `scene.tint`，缺省回退 `pose3d.tint`。
- 原因：此前染色只作用于当前 Three.js 材质，切镜头即丢，回到镜头又要重新调一次。

### 10. 道具 / 家具随工程持久化

- 文件：`src/types/index.ts`、`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：新增 `Pose3DScene.objects?: Pose3DSceneObject[]`，每项记录 `objectId` / `modelPath` / `name` / `position` / `quaternion` / `scale`；恢复时按 `objectId + modelPath` 认回同一个对象（不是按数组下标）。
- 兼容：旧快照没有 `objects` 字段时**不动现有对象**，不会被空数组清空场景。
- 原因：此前道具位置/旋转/缩放只在内存里，切镜头后摆放全部复位。

### 11. 视角滑块 5–170° 与复位

- 文件：`src/features/storyboard/pose3d/CameraControls.tsx`、`PoseEditorCanvas.tsx`
- 方法：`FOV_MIN = 5` / `FOV_MAX = 170`，取值按整数（`Math.round` 后夹取），复位按钮回 50°。拖动中只广播 `pose3d:fov`（`commit: false`），松手才写盘，同时写 `pose3d.camera.fov` 与 `pose3d.scene.camera.fov`（scene 不存在就不造）。
- 原因：原滑块范围窄且没有复位，长焦/广角两端都调不到；每帧写盘会把工程反复刷盘。

### 12. 相机倾斜（荷兰角）±180° 与复位

- 文件：`src/features/storyboard/pose3d/CameraControls.tsx`、`PoseEditorCanvas.tsx`
- 方法：`ROLL_MIN = -180` / `ROLL_MAX = 180`，复位 0°；存 `pose3d.scene.camera.roll`（缺失回退 `pose3d.camera.roll`，再缺省 0）。
- 实现：**渲染层叠加**——每帧 `lookAt` 之后对相机自身 Z 轴 `camera.rotateZ(roll)`。不改相机 `up`、不写控制器内部状态，所以控制器看到的仍是未倾斜的相机，拖动行为与无倾斜时**逐位一致**。
- 原因：直接给相机加欧拉 z 会让 OrbitControls 的球坐标增量打在倾斜后的坐标轴上，拖动方向与手感全变。

### 13. 倾斜不为 0 时，左键拖动方向跟随画面水平 / 垂直

- 文件：`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：倾斜存在时接管左键旋转——把鼠标位移**按倾斜角旋转**后，再交给控制器同一套球坐标增量（`_rotateLeft` / `_rotateUp`），灵敏度、极角 clamp、撤销压栈点都与原生一致。点中骨骼或手柄时仍走原来的拖拽逻辑；**右键平移与滚轮缩放保持原生**，不做接管。
- 原因：倾斜后画面的"上"已经不是世界的上，按屏幕方向拖会感觉相机在斜着走。

### 14. 关闭 OrbitControls 阻尼

- 文件：`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：`controls.enableDamping = false`，松手立即停止，不再有几帧滑行。
- 原因：阻尼滑行与逐帧撤销快照、与倾斜下的自定义拖动叠加时会拖尾，手感也不可控。

### 15. 键盘焦点放宽

- 文件：`src/features/storyboard/pose3d/PoseEditorCanvas.tsx`
- 方法：`Ctrl+Z` / `Ctrl+Y` 在 `range` / `color` / `checkbox` / `radio` / `button` 等控件上**仍然生效**；只在会吃掉字符输入的控件里让路：`textarea`、`contenteditable`，以及 `input` 的 `text` / `search` / `number` / `password` / `email` / `url` / `tel` 类型。
- 原因：调完滑块焦点还在滑块上，此时按 `Ctrl+Z` 原版什么都不发生，看着像撤销坏了。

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
- 相机倾斜依赖 OrbitControls 的**私有旋转方法**：Three 0.182 里是 `_rotateLeft` / `_rotateUp`（旧版是 `rotateLeft` / `rotateUp`）。已做双名兼容，两个都找不到时回退原生左键旋转并在控制台告警——此时倾斜仍能显示，但拖动方向不再跟随画面倾斜。升级 Three 后若改名，需同步改这一处。
- 倾斜拖动时**俯仰会随之变化**：左键拖动在倾斜坐标系里做，画面上看到的倾角可能偏离设定值 3–4°（设定参数本身不漂，撤销/持久化读到的仍是滑块的度数）。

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
