# Blender 镜头制作与合成

## 先定剪辑，再决定重渲什么

先看源 `.blend` 或已有预览、原口播和已确认的剪后时间线。每个镜头写清在哪句进入，观众先认出什么，哪句触发可见变化，结果需要留多久，以及哪个画面接下去。比如讲三角网格，先让观众认出车，在说到用三角形表示表面时于同一车身露出网格，最后给出完整结果。对比前后保持主体的大小、方向和位置连续。

轮廓、拓扑、贴图、材质、镜头方向或动作节奏有问题时，先在 Blender 工作副本里处理，按实际口播渲染一条连续样片。光色与背景接不上时，再做合成。优先检查竖屏上的主体、字幕、安全区及同期人物位置。口播画中画从对应原片取，独立留给剪映。实物、技术示意和重建按实际来源标明。

## 按镜头输出

- 完整 Blender 镜头用 `fullframe`。高质量输出可先渲 PNG 序列，再以真实帧率编码成无字幕、无声底片。传给 `compose_shot.py` 的 `source` 是已有视频。
- 平面线框、标注或带透明背景的主体用 `alpha_overlay`。从源工程输出 RGBA 透明序列或已验证的透明视频，检查透明区和边缘。背景和前景都用镜头局部起点，按目标帧率、帧数准备。手头只有不透明 MP4 时，可做整画面剪辑，需透明叠加时从源工程另渲。
- 需要黏合到移动实拍场景时，在 Blender 合成器中实际建立并核对相机跟踪、接触阴影、反射、遮挡与色彩管理。保留 `.blend` 及相应通道。下列 FFmpeg 工具只处理整镜头和基本透明叠加。

## 基础工具

取自用户提供的《Cinematic Compositor Skill 通用影视合成扩展》。使用 Python 3.10+、Pillow、FFmpeg 和 FFprobe。工作目录用 `auto-video-edit` 源码目录，输出使用当前项目的独立目录。

```sh
python scripts/cinematic-compositor/probe_assets.py <素材> --output <素材报告.json>
python scripts/cinematic-compositor/validate_shot.py <shot.json>
python scripts/cinematic-compositor/compose_shot.py <shot.json> --output <独立镜头.mp4>
python scripts/cinematic-compositor/qc_shot.py <独立镜头.mp4> --outdir <质检目录> --width 1080 --height 1920 --fps <项目帧率>
```

按 [shot.json 格式](../scripts/cinematic-compositor/shot.schema.json) 提供 `shot_id`、模式、画幅、fps、镜头局部源文件及必要的透明前景。`start_frame_in_master` 用于记录剪后落点，脚本从源片段首帧开始合成。交接时同时记录 Chengfeng 工程修订、词句或字幕锚点、剪后起止帧、素材源区间和输出路径。工具保留输入画面比例，尺寸不足时留边。需要画面铺满时，按目标画幅在 Blender 重新取景和渲染。

## 审片及交接

打开成品检查入镜、动作触发、结果和退出。补查接缝两侧、材质、透明边缘及画面重点。核对实际导出的帧数、帧率和主时间线落点。合成镜头以 H.264 `yuv420p` MP4 作为画面素材交给 Chengfeng 工作台按锚点放置。给剪映时用现有剪后交接入口，镜头与人声、字幕、补充音效各走对应轨道。记录封装、视觉审片、音画同步及工作台实际验证的范围。
