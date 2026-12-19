# Rider11 · 尽墨for车 · MetaHuman V9 眉眼专项

2026-12-12，Windows，UE 5.9，RTX 4090。采纳 V9 作为静态造型基准，保留 [V4](../README.md) 供复查。角色身高继续使用 176 cm 的制作假设。

[正面](v9-front.png) · [左前斜](v9-left-quarter.png) · [右前斜](v9-right-quarter.png) · [七机位对照](comparison.png) · [本机原照与眉眼对照](../../../../../../Saved/Reports/Assets/Rider11MetaHuman/20261212-brows-v9/Final/brows.png) · [可编辑源资产](../../../Source/Rider11MetaHumanV9.zip)

## 对照与取舍

[原照](../../../../../../Research/Characters/Promoters/尽墨for车/README.md)只有一张暖光镜像正面。按瞳距和双眼中点对齐，保留原方向和原有光照。原照两眉之间留白较宽，眉身走向平缓。V4 眉头靠下、眉峰尖、眉尾细长，中立脸也容易显得皱眉。下面的高度均来自三维控制点，不代表原照中测得的真人尺寸。

- V5 只换成 FlatThick，V6 另调整眉骨。两版的眉头都过于浓重。
- V7 与 V8 使用同一组控制点。短平眉 S_FlatThin 的内侧留白和长度更接近参考，M_Full 过宽。V7 眉尾偏低，眼睑控制点相对 V4 最多移动 0.891 mm。
- V9 与 V10 均从 V4 复制，调整 7 个眉区控制点并补偿 4 个眼睑控制点。V10 的 M_Shaded 眉尾偏细、弧度仍大。V9 保留短平眉，黑色素参数为 0.98。沿用 V4 头发、睫毛、皮肤和衣装。

## 验收

按骑手与保真度 Skill 的头部专项和[固定机位规范](../../../../../../.agents/skills/ridge-rider-model-qa/SKILL.md#角色模型验收)复查。使用编辑器离屏高分辨率截图，输出为 3840 × 2160。正面与侧向距离 108 cm，俯视 116 cm，水平视角 31°，四盏灯强度乘 0.38，曝光偏移 −1.6 EV。评审画面没有使用照片贴图。

| 项目 | 结果 | 证据与限制 |
| --- | --- | --- |
| 静态眉形 | 通过 | 眉头相对 V4 上移 4.43 / 4.66 mm，眉峰各上移 1.88 mm，眉尾上移 0.76 / 0.83 mm。眉头抬升更多，内侧斜度减小，正面眉身更平。 |
| 邻近区域 | 通过 | [回读报告](report.json)中眼睑最大位移 0.584 mm，鼻尖、口周及下巴所查控制点位移为 0 mm。检查值为控制点三维位移，不涵盖全部顶点。 |
| 机位与网格 | 通过 | V4、V9 共 14 张[图像检查](image-checks.json)未提示近黑或头顶触边。左右前斜未见眉毛悬空或穿入眼睑。重开后 V9 的 79 个控制点与初次采集一致，头身顶点数、三角形数和材质槽数与 V4 一致。 |
| 与本人一致性 | 缺参考 | 眉尾局部仍较疏，原照模糊且左右亮度不同，无法确认精确毛流、眉色、两侧差异及侧面深度。 |
| 表情和游戏表现 | 未验证 | 尚未绑定和组装，缺高分辨率源贴图。不能用静帧判断眨眼、抬眉或骑行时表情。V4 试穿服的肩腹穿插未在本轮处理。 |

## 源文件和复跑

[本机评审工程](../../../../../../Saved/CharacterQuality/CharacterQuality.uproject)中打开 `/Game/CharacterReview/Rider11MetaHumanV9`。如需恢复单文件备份，在同版本且具备 MetaHuman Creator 核心数据的评审工程中保留 `Content/CharacterReview` 路径。归档内 uasset 的 SHA-256 为 `b5d47d0f247db2b1ade93c23e6d495171b66e9c955a0f10443a4a95c24500e1d`。主游戏没有切换资源。

按 [V4 复跑步骤](../README.md#复跑)运行[构建脚本](../../../../../../Scripts/Assets/Characters/build_rider11_metahuman.py)，将 `RIDGE_RIDER_PHASE` 设为 `brow_review`。同名资产存在时读取既有编辑。用 `brows`、`straight`、`level` 可分别复查前三组候选，各批报告的位移均相对本批首项。以最后一批 V4 和 V9 的实测差为准。确认报告完成后在工程根目录另运行下列命令。

```powershell
./Scripts/Validation/Build-Rider11BrowSheet.ps1 -ReviewDirectory $latest.FullName
```
