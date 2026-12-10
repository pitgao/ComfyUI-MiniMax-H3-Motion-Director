# MiniMax H3 Motion Director — Mixed R2V 完整改造版

## 版本基线

- 上游底座：`neuweiler/ComfyUI-MiniMax-H3-Motion-Director`
- 基线提交：`b5dfbe15fda5eb81c15704650ab5ed324a8a08ba`
- 改造分支：`feature/mixed-r2v-anchor-video-frames`
- 目标环境：ComfyUI 0.48.0 或更新版本；需要官方 MiniMax H3 `MiniMaxH3AddGuide` 节点。
- 不要求升级 Python、PyTorch、CUDA，也不更改模型目录。

## Mixed R2V 新功能

### 1. 原始参考视频抽帧

在 R2V 片段中上传参考视频后，可以直接提取原视频首帧、真实尾帧（`last`）或任意秒数帧。提取后立即预览，修改时间后可再次提取。

提取文件保存在 ComfyUI `input/minimax_mixed_frames/`，不会把抽出的图片伪装成普通 Picture 素材。

### 2. 首尾帧独立硬绑定

首帧和尾帧分别有独立启用开关，来源可分别选择：

- 从参考视频抽帧；
- 上传独立图片；
- 使用 Anchor Ladder 某个边界锚点。

因此支持 Video/Video、Anchor/Anchor、Video/Anchor、Anchor/Video 等组合，也可只绑定一端。

硬绑定使用 ComfyUI 0.48.0 官方 `MiniMaxH3AddGuide`，在 Motion Context 合并后注入，帧索引按可见片段范围计算：

- 首帧：可见输出起点；
- 尾帧：最后一个可见输出帧，不是 H3 对齐填充区。

### 3. 参考视频独立开关

“将参考视频作为 H3 动作/镜头参考传入”与帧抽取相互独立：

- 开启：原视频作为 H3 R2V 视频参考；
- 关闭：不把视频序列送入 H3，但仍可从它抽取首尾或自定义帧并硬绑定。

原始视频 asset 始终保留。

### 4. Anchor Ladder

在 Mixed 时间线顶部的 Anchor Ladder 条带中：

- 开启 / 关闭软锚点；
- 规划边界、编辑 beat 和 prompt；
- 预演锚点故事板；
- 单个边界重跑；
- 批准、拒绝、选择边界；
- PNG + JSON sidecar 缓存；
- 提示词、参考素材、画布和种子变化会使对应锚点缓存失效。

Anchor Ladder 的锚点以软参考图形式注入 R2V；如果首尾硬绑定来源选择 Anchor Ladder，则对应锚点还会通过官方 H3 Add Guide 作为硬帧注入。

### 5. Re-ground

Mixed 时间线每个片段边界增加 Re-ground 控制。启用后，在视觉 Motion Context 开启的前提下，从链首 Segment 1 的上下文重新建立当前片段的视觉基准，而不是继续沿用上一片段的累计漂移。

Selective Run 的依赖闭包会包含链首片段。

## H3 运行时兼容

插件不再依赖固定的 ComfyUI 版本号判断 H3 兼容性。启动时会检查官方 H3 节点签名、关键帧/参考素材 Payload 合并行为，以及 PackedLayout 的实际结构。

- 官方原生能力通过行为探测后直接使用，不重复安装补丁；
- 仅在识别到受支持的旧版接口时安装兼容包装；
- 包装带稳定标记，重复初始化或模块重载不会重复叠加；
- 发现其他插件的未知包装或官方接口无法识别时，会停止不安全的修改；
- 官方节点调用按当前 `execute()` 签名适配；若参考视频、音频或关键帧输入不再受支持，会明确报错，不会静默丢弃素材。

启动日志会显示当前 PackedLayout 和 Payload 的实际兼容模式。详细设计见 [H3_RUNTIME_COMPAT.md](docs/H3_RUNTIME_COMPAT.md)。

## 缓存

- 原视频抽帧：源视频身份、帧索引、时间、提取图片 tensor hash；
- 硬帧绑定：来源类型、asset identity、开关和图片 hash；
- Re-ground：源上下文策略版本；
- Anchor Ladder：每个边界的 prompt、beat、seed、参考图/视频、画布与 FPS 指纹。

Anchor Ladder 文件位于 ComfyUI 输出目录下的 `minimax_seg_cache/<node_id>/anchors/`。

## 安装

1. 完全退出 ComfyUI Desktop 和 ComfyUI 后端。
2. 下载并解压本安装包。
3. 在解压后的根目录打开 PowerShell，执行：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\Install_Mixed_R2V.ps1
```
4. 默认安装到：

`E:\Programs\ComfyUImodels\custom_nodes\ComfyUI-MiniMax-H3-Motion-Director`

5. 脚本会把当前活动插件目录备份为 `.pre_mixed_r2v_时间戳.disabled`，不会覆盖或删除已有的 `.disabled` 原版备份。
6. 重新启动 ComfyUI。

脚本不会升级 Python、PyTorch、CUDA、ComfyUI，也不会移动或修改模型文件。

## 自动化检查

CI 检查包含：

- Python 源码 `compileall`；
- Web 前端 `.js` / `.mjs` 语法检查；
- Mixed Re-ground、Selective Run 依赖、Anchor Ladder 规划和缓存指纹单元测试；\n- H3 Payload 原生合并行为、关键帧/参考顺序及幂等包装测试。

这些检查不等同于在用户机器上执行真实 H3 视频生成。安装后建议先用 5 秒小片段测试：
1. 只启用视频抽帧，确认首尾帧预览正确；
2. 开启一个硬首帧和一个硬尾帧，确认生成没有越界错误；
3. 单独运行 Anchor Ladder 预演；
4. 批准锚点后执行完整填充；
5. 测试 Re-ground 与 Selective Run。
