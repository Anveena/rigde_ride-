# Rider11 · 尽墨for车 · MetaHuman V29 眉毛和下唇

2026-12-12，UE 5.9，Windows，RTX 4090。采用 V29 作为静态造型候选，保留 [V22 基准](../MidfaceV22/README.md)。身高约束沿用 176 cm 的制作假设。

[4K 正面](v29-front.png) · [左前斜](v29-left-quarter.png) · [右前斜](v29-right-quarter.png) · [左侧面](v29-left-profile.png) · [八机位对照](comparison.png) · [本机对照批次](../../../../../../Saved/Reports/Assets/Rider11MetaHuman/20261212-brow-lip-v29/review.md) · [源资产](../../../Source/Rider11MetaHumanV29.zip)

## 取舍

[唯一参考](../../../../../../Research/Characters/Promoters/尽墨for车/README.md)为用户提供的暖光镜像正面照。对照时按瞳距和双眼中点等比取景。照片瞳距约 120 像素，渲染约 466 像素。参考眉身较平，外侧有转折。下唇边界模糊，实际厚度和侧面轮廓均缺参考。

- V23 只收下唇，V24 增加收薄幅度并调整眉弓。V25 的整条眉毛偏浓。
- V26 至 V28 使用相同的下唇和眉弓，比较三种毛流。V26 眉尾细，V28 太淡。V27 选用 M_Messy，外侧毛发更清楚。V29 保持下唇方案，将眉头降低、外侧略抬。
- 选 V29。对比 V22，尾端更短更厚，外侧转折更清晰。比 V27 的眉尾稍平，眉头仍可见一些散毛，眉尾的精确轮廓缺清晰参考。

## 骑手与保真度 Skill 复验

按[头部专项](../../../../../../.agents/skills/ridge-rider-model-qa/SKILL.md#角色模型验收)拍摄七个固定机位及一个 −12° 低机位。编辑器单视口离屏输出 3840 × 2160，水平视角 31°，俯视距离 116 cm，其他机位 108 cm。灯光强度乘 0.38，曝光偏移 −1.6 EV。

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 下唇收薄 | 通过 | [实测数据](report.json)中三处垂直间距由 8.42 / 10.39 / 8.13 mm 降至 6.22 / 8.07 / 5.94 mm。中央减少约 22%。正面和侧面未见中立姿态张口。 |
| 眉毛 | 静态调整通过 | 毛发和眉弓均有调整。眉尾控制点最大位移 2.23 mm。左右前斜未见悬空，真实毛流和浓淡仍缺参考。 |
| 附近区域 | 通过 | 上唇受检点最大位移 0.36 mm，嘴角 0.17 mm，眼睑 0.48 mm，下巴 0.25 mm，鼻尖和鼻翼为 0 mm。 |
| 网格与截图 | 通过 | 三版头身网格顶点、三角面和材质槽计数一致。[24 张截图](image-checks.json)无近黑或头顶触边提示。重启编辑器后 V29 的 79 个控制点与出图时一致。 |

下唇测量取唇缝与下唇外缘对应控制点 49/9、50/4、34/16 的垂直距离。该读数用于版本比较，不能当作原照中本人的尺寸，也不代表嘴唇前后方向的厚度。角色未完成绑定、高分辨率源贴图和正式组装。动态表情、说话与游戏表现未验证，未替换游戏内资源。

## 复建

在[评审工程](../../../../../../Saved/CharacterQuality/CharacterQuality.uproject)中打开 `/Game/CharacterReview/Rider11MetaHumanV29`。归档内 uasset 的 SHA-256 为 `da3d2dad2831a99cb36a086ce68785ce1d3ea73607c54cbad1e45233446d3a56`。恢复时保留 Content/CharacterReview 路径和同版 MetaHuman Creator 核心数据。

按 [V4 说明](../README.md#复跑)运行[构建脚本](../../../../../../Scripts/Assets/Characters/build_rider11_metahuman.py)。阶段 `lip_shape` 和 `lip_line` 拍摄候选，`lip_review` 复验 V22、V27、V29。脚本保留同名资产。各批位移相对本批首项，最终对照以 V22 为基准。报告完成后运行以下命令。

```powershell
./Scripts/Validation/Build-Rider11BrowSheet.ps1 -ReviewDirectory $latest.FullName -Labels v22,v29 -Portrait
./Scripts/Validation/Build-Rider11BrowSheet.ps1 -ReviewDirectory $latest.FullName -Labels v22,v29
./Scripts/Validation/Build-Rider11BrowSheet.ps1 -ReviewDirectory $latest.FullName -Labels v22,v29 -Lips
```
