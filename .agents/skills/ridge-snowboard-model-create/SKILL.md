---
name: ridge-snowboard-model-create
description: 在 Ridge Ride 用 Blender 按实物资料创建、重建或精修单板滑雪板。处理侧切翘曲、板面板底、孔组或滑槽、绑带与左右前脚，导出可复查的源文件与 GLB。仅做验收时用 ridge-snow-model-qa。
---

# 单板创建流程

先读 [Snowboard01 制作记录](../../../Assets/Vehicles/Snowboards/Snowboard01/README.md) 和对应 Review，查看 [生成器](../../../Scripts/Assets/Vehicles/snowboard01.py) 中的截面、装配及导出顺序。用样板对照细节密度，按目标款重定所有尺寸、涂装和配装。

## 定款和放样

1. 查 [型号库](../../../Research/Snowboards/README.md) 与型号目录的原图、来源、年款、货号、尺码。缺项主动检索同货号原厂尺码表、目录及同版实拍，保存网址、量法与分歧。区分标称、照片估计和设计选值。参考未获发行授权时仅作内部评审，保留出处，避免将图库打入游戏。
2. 在 Scripts/Assets/Vehicles 用毫米建模，导出米。板头向 Blender −Y，映射 UE 厘米为 (−y, −x, z) × 100（输入米）。先校平原图并分离投影阴影，记录从头到尾的截面站位、两侧边线、板底离地和芯厚。用光顺曲线过渡，端部加密，分层做金属刃、底材、侧墙、顶面倒角。分别复核投影长度、弧长、最大宽、腰宽和接雪区。
3. 分别拟合趾刃、跟刃与头尾收尖。检查定向后移、非对称腰线和多段反拱。燕尾按凹口拆开末端网格，钢刃和侧墙跟随缺口，检查背面有无跨口三角形。
4. 顶底分别用实测图案边界设 UV，校准肩宽、孔组、中心线和端部标识。确认商品图示例长度与建模尺码，避免错误数字、烘焙的螺钉或重复孔位。 从板底看文字检查镜像。让反光随材质变化，避免把棚拍高光作为金属结构。

## 配装与复测

- 按插孔或 Channel 定位 Binding_Front、Binding_Rear，保留局部 BootSole、Toe、Heel 及头腰尾两刃抓点。实际装配盘、螺钉与孔位对齐。按脚背和跟部做 EVA、镂空高背、后倾调节、跟环、带孔齿带、缝线、棘轮和支轴。检查悬空和穿插。
- [XV 检测器](../../../Scripts/Validation/inspect_xv.py) 有样板专用尺寸。换款按自己的孔位、站距、角度和脚码复测。翻转前脚时调整左右脚、扣具及抓点映射，保留涂装方向。用靴底量规核对承托射线、趾跟外探、两侧逐度压刃净空，记录实际验证的组合。

## 复用现有板型

先查[系列参数表](../../../Scripts/Assets/Vehicles/snowboard_specs.py)。每款的 Photo 用原图像素行标定两端和孔距，Board 用毫米设置宽度、站位及插孔，中拱曲线横坐标为归一化板长。换图后逐行看掩膜边界，复查近白板面、阴影和反光，避免轮廓跳到旁边的板底。图中有尺码小字时先放大核对，按相符尺码选规格。

[系列生成器](../../../Scripts/Assets/Vehicles/snowboard_series.py) 复用 XV 的装配件。以 02 为例，第一条命令会更新该款的分件、导出物和说明，第二条只导出反脚试件。新增款按新编号录入，勿覆盖已有款。历史 snowboard02.py 仅生成裸板。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 2
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 2 --goofy
```

燕尾复测用横平面切割整张网格，取同一纵向位置的左右外缘。凹口会把内部顶点推向板头，单按顶点纵坐标分组可能把凹口宽度误读成板腰。

## 从项目根复测

```powershell
$batch = 'fit-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $env:BLENDER_PYTHON Scripts/Validation/review_snow.py Snowboard02 --batch $batch --goofy Saved/Temp/Assets/boards/goofy
```

将示例 ID 换成本款。设置 BLENDER_EXE 和配套的 BLENDER_PYTHON。只调量规时加 `--measure-only`。把同名反脚 GLB 放在独立目录，用 `--goofy 目录` 补测。普通款保留 Deck、Insert_Rim、M6_Bolt 和 EVA 功能名。滑槽另设 Channel_Rail 和根属性 mount=Channel。当前量规取两枚相距 40 mm 的中线螺钉，此数值是样件设计选择。非对称双向款保持同一物理跟刃，换向须连同板图转 180°。
输出在 Saved/Reports/Assets/资产ID/批次名，装配与产品图在同级带 -fit 后缀的目录。脚本调用下列初筛工具，仍需另外开图核对。

## 交付

- 在 Assets/Vehicles/Snowboards/SnowboardNN 保存 Source 可编辑分件 .blend，打包纹理后再按可运动父件合批导出 Export 同名 GLB。README 写规格、参考链接、选值、复现命令。重新导入 GLB 检查材质、锚点父链和尺寸。
- 按 [雪具验收](../ridge-snow-model-qa/SKILL.md) 和[通用约定](../../../Docs/Art/Standards/模型验收通用约定.md) 在独立批次跑 render_model_review.py，使用 `--preset snow --forward=-Y`。调试可加 `--quick`，交付查十张 4K 原图及装配局部。用 [外观检查](../ridge-model-fidelity-qa/SKILL.md) 的 check_views.py 核对 full 和哈希，按 [能力检查](../ridge-model-capability-qa/SKILL.md) 清点节点。
- Review 留存版本、参考与偏差、问题机位、修正后证据及分用途结论。重导后更新全部对应证据。区分静态装配、离线量规与 UE 穿戴、抓板和比赛实测，缺参考和未验证项明确列出。
