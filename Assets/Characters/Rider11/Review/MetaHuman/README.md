# Rider11 · 尽墨for车 · MetaHuman V4

后续眉眼返工见 [MetaHuman V9](BrowsV9/README.md)。本页保留 V4 的基准图和体型检查记录。

2026-12-12，UE 5.9，Windows，RTX 4090。**通过 · 可编辑人物造型样件。暂缓 · 正式外观、选人和比赛。**

[正面](Rider11-Front.png) · [斜侧](Rider11-Quarter.png) · [全身绑定姿参考](Rider11-Body.png) · [头部比较](comparison.png) · [本机完整批次](../../../../../Saved/Reports/Assets/Rider11MetaHuman/20261212-v04/review.md)

## 模型来源与调整

使用 [UE 评审工程](../../../../../Saved/CharacterQuality/CharacterQuality.uproject) 中的 `/Game/CharacterReview/Rider11MetaHumanV4`。原生 MetaHuman Character 源文件 SHA-256 为 `e1311e8f35e97ba27d261fd419f3812d50cdca004e2e3d58fafa02876e8172c0`。工程位于本地 Saved 目录，另存有[单文件备份](../../Source/Rider11MetaHumanV4.zip)。恢复备份时保留原来的 Content/CharacterReview 路径，避免覆盖后续编辑。源文件依赖同版 UE 和 MetaHuman Creator 核心数据，未包含引擎插件或已组装角色。

[用户提供的正面镜像照](../../../../../Research/Characters/Promoters/尽墨for车/README.md) 是本轮唯一身份参考。按原照方向手工标注可见眉眼、鼻翼与唇缘，按双眼中心间距折算到基准正面图。照片暖光、分辨率和镜像造成的不确定性保留。没有从正面估计鼻梁纵深，也没有为手机遮住的下巴指定目标。参考照片没有作为皮肤贴图导入。

- **BaseV1** 从本机 Kelvin 预设复制，移除胡须，使用 Casual 短发、Natural 眉、Fine 睫毛和深色 DefaultGarment。记录该预设的 79 个面部控制点。
- **V2** 在基准上调整 32 个控制点，保留毛发绑定。V1 评审出现毛发缺失，未采用。
- **V4** 在 V2 上将身高目标改为 176 cm，沿用旧骑手样件的尺度假设。V3 回读时约束未激活，未采用。人物实际年龄、身高、耳形、侧后轮廓及下装均缺可靠参考。

## 检查与限制

| 检查项 | 状态 | 证据 / 实测 | 对当前用途的影响 |
| --- | --- | --- | --- |
| 真实 UE 角色和渲染 | 通过 | [4K 渲染报告](body-report.json)中 Body 30,455 顶点、Face 33,845 顶点，15 个面部材质槽 | 具备可继续编辑的头身数据 |
| 八方向全身、正面与斜侧近照 | 通过 | 10 张 3840 × 2160 原图。自动检查提示 270° 侧面亮区占比低，复核原图可见完整人物 | 当前为参考姿，未按自然待机验收 |
| 近看外观 | 需返工 | 发丝、眉毛、眼睑与毛孔可见。眉峰仍偏高，颌角偏硬，短发顶部起伏比参考弱 | 需继续修形，不能按真人还原签收 |
| 身份参考 | 缺参考 | 缺无遮挡下巴、侧脸、背面与全身尺度 | 保留造型假设 |
| 默认试穿服 | 需返工 | 全身正面右肩及腹部露肤，改变身高后仍存在 | 需适配连帽外套、骑行服和护具，试穿服不用于发布 |
| 表情、动作与 UE 运行 | 未验证 | 面部绑定、高分辨率源贴图和正式组装未完成 | 尚不能判断眨眼、眼神、微表情、待机、骑行 IK 或双屏表现。旧版试配值不可移用 |

## 复跑

使用[构建脚本](../../../../../Scripts/Assets/Characters/build_rider11_metahuman.py)和[固定机位 QA](../../../../../Scripts/Validation/review_meta_human_head.py)。本机评审工程需要 MetaHumanCharacter、PythonScriptPlugin 和 ReviewStudio。脚本读取已存在的同名资产，不覆盖手工编辑。改配方时另用新的资产版本。先以 `fit` 拍摄 V4 全身，另用 `compare` 跑基准、V2 和 V4 头部对照。头部比较会检查能否组装，未绑定时 UE 会报告原因。

```powershell
$project = (Resolve-Path 'Saved/CharacterQuality/CharacterQuality.uproject').Path
$script = (Resolve-Path 'Scripts/Assets/Characters/build_rider11_metahuman.py').Path
$env:RIDGE_RIDER_PHASE = 'fit'
$process = Start-Process -FilePath $Editor -ArgumentList @(
  ('"' + $project + '"'), ('-ExecutePythonScript="' + $script + '"'),
  '-RenderOffScreen', '-Unattended', '-NoSplash', '-corelimit=4'
) -WindowStyle Hidden -PassThru -Wait
$latest = Get-ChildItem Saved/CharacterQuality/Saved/RiderReview -Directory |
    Sort-Object Name -Descending | Select-Object -First 1
./Scripts/Validation/Build-HeadReviewSheet.ps1 -ReviewDirectory $latest.FullName
```

每批先确认 report.json 的 status、资产名和分辨率，再检查 [PNG 统计](body-checks.json) 与原图。相机和顶点包围盒以厘米记录。近照为水平视角 31°、距离 108 cm，全身为 685 cm。曝光偏移 −1.6 EV，四盏灯使用通用脚本强度的 38%。
