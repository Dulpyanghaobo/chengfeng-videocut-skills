# 用户视频制作偏好

- 为工程师厂长制作或审看视频，先读`$CODEX_HOME/profiles/changzhang-editing.md`（未设置 `CODEX_HOME` 时读取 `~/.codex/profiles/changzhang-editing.md`）。画幅、人物窗、素材、三维使用与成片验收均按这份个人档案和当期要求执行。其他创作者使用自己的要求。

# 动画任务先安装 Skills

- 本仓本地动画任务开始前，先在仓库根目录执行 `node bin/install-local-skills.cjs doctor`。缺少技能时执行 `node bin/install-local-skills.cjs install`，再检查到四项均为 `ready` 后读取对应的 `SKILL.md`。
- 安装范围为 `auto-video-edit`、`auto-video-assets`、`auto-video-motion`、`adas-series-intro`，注册到 `$CODEX_HOME/skills`（未设置时为 `~/.codex/skills`）。Windows 使用目录联接，其他平台使用目录符号链接；先解析真实路径，再访问各技能引用的脚本、素材和参考文档。
- 已经指向本仓的安装可重复执行；同名但来自其他位置的目录或链接保留并报告，不自动删除或覆盖。
- 安装技能后可在下一轮对话发现；当前对话可直接读取安装回执中 `source` 下的 `SKILL.md`。不要仅凭目录存在声称宿主已加载。
- 技能安装和渲染环境分别检查。需要汽车动画工具包或辅助驾驶开头渲染时，在 `automotive-video` 执行 `npm ci`，并检查任务实际需要的 FFmpeg/FFprobe；不因安装本地技能自动安装或升级旧 Plugin / Runtime。
