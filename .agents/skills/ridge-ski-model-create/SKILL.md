---
name: ridge-ski-model-create
description: 在 Ridge Ride 用 Blender 按实物资料创建、重建或精修双板滑雪板。处理成对板型、左右分图、前后卡头、刹车和独立抬板，导出可复查的源文件与 GLB。仅做验收时用 ridge-snow-model-qa。
---

# 双板创建流程

先读 [Ski02 制作记录](../../../Assets/Vehicles/Skis/Ski02/README.md) 和对应 Review，查看 [生成器](../../../Scripts/Assets/Vehicles/ski02.py) 中的截面、装配及导出顺序。用样板对照细节密度，按目标款重定所有尺寸、涂装和配装。

## 定款和放样

1. 查 [型号库](../../../Research/Skis/README.md) 与型号目录的原图、来源、年款、货号、尺码。缺项主动检索同货号原厂尺码表、目录及同版实拍，保存网址、量法与分歧。区分标称、照片估计和设计选值。参考未获发行授权时仅作内部评审，保留出处，避免将图库打入游戏。
2. 在 Scripts/Assets/Vehicles 用毫米建模，导出米。板头向 Blender −Y，映射 UE 厘米为 (−y, −x, z) × 100（输入米）。先校平原图并分离投影阴影，记录从头到尾的截面站位、两侧边线、板底离地和芯厚。用光顺曲线过渡，端部加密，分层做金属刃、底材、侧墙、顶面倒角。分别复核投影长度、弧长、最大宽、腰宽和接雪区。
3. 两板独立建立 Ski_L、Ski_R 局部坐标。先区分竞速平尾、双翘、变半径或左右专用刃形，分别标定前后接触点及安装线。Hero 的 1880 mm、R22 垫板和 93 mm 后移只适用于该例。平装款重做安装座，检查刹车绕过实际腰宽。
4. 按原图确定每支板的顶底及头尾。保留跨板拼画、左右异色、分段字标。可参考 [分层绘图](../../../Scripts/Assets/Vehicles/ski02_livery.py) 用毫米定位条纹、金属件和字形。 从板底看文字检查镜像。让反光随材质变化，避免把棚拍高光作为金属结构。

## 配装与复测

- 每支板下单独设 Binding_L/R、BootSole、Toe、Heel 和内外刃、抓点。一次装一侧，沿靴底量规定位前后卡头、翼片、承托垫、锁止杆、收拢刹车和紧固件。单独抬一板检查另一板不跟随。实测靴长、卡口间隙、接触高度及左右镜像关系。
- [Hero 检测器](../../../Scripts/Validation/inspect_hero.py) 的量规和取景绑定样板规格。换款后改用实测局部坐标，分别看两板正反面、前后卡头和量规近景。做横坡与压刃抽样，按 SnowPose.h 采样分腿、错板、交叉与收回，记录投影相交位置、错高、完整板体、固定器和靴底之间的最小间距。

## 按结构选生成器

- 竞速款按 [Ski01](../../../Scripts/Assets/Vehicles/ski01.py) 写独立规格，调用[竞速结构](../../../Scripts/Assets/Vehicles/ski_race.py)。截面站位从板头起算，固定器偏移从板中起算。按款增加[顶底绘图](../../../Scripts/Assets/Vehicles/ski_race_livery.py)，先生成纹理再导出。尤其检查前爪下沿与靴尖转角，碰撞时在源场景分离翼片、支承垫与壳体复查，调整真实重叠部位后重测。
- 平装款先写[型号参数](../../../Scripts/Assets/Vehicles/ski_freeride_spec.py)，再用[全山板生成器](../../../Scripts/Assets/Vehicles/ski_freeride.py)。按图取两侧轮廓站位、内外刃起翘和安装点。用尾标或可读文字确定左右分图顺序。看板底时板序会交换，核对跨板图案连续性。以下示例会更新 Ski06 文件，新增款改用自己的编号。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski_freeride.py -- 6
```

## 从项目根复测

```powershell
$batch = 'fit-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $env:BLENDER_PYTHON Scripts/Validation/review_snow.py Ski02 --batch $batch
```

将示例 ID 换成本款。设置 BLENDER_EXE 和配套的 BLENDER_PYTHON，让 Blender 能导入 python-fcl（可用 PYTHONPATH 指向匹配版本的依赖目录）。只调量规时加 `--measure-only`。批处理预设两中心相距 380 mm，靴距 315 mm。若新量规或站距不同，同步修改检测器中的量规顶点、接触点和动作坐标。保留 SkiBody、Hardware、Toe_Contact、Heel_Contact 的左右后缀；其它层级需要显式映射后再测。
输出在 Saved/Reports/Assets/资产ID/批次名，装配与产品图在同级带 -fit 后缀的目录。脚本调用下列初筛工具，仍需另外开图核对。

## 交付

- 在 Assets/Vehicles/Skis/SkiNN 保存 Source 可编辑分件 .blend，打包纹理后再按可运动父件合批导出 Export 同名 GLB。README 写规格、参考链接、选值、复现命令。重新导入 GLB 检查材质、锚点父链和尺寸。
- 按 [雪具验收](../ridge-snow-model-qa/SKILL.md) 和[通用约定](../../../Docs/Art/Standards/模型验收通用约定.md) 在独立批次跑 render_model_review.py，使用 `--preset snow --forward=-Y`。调试可加 `--quick`，交付查十张 4K 原图及装配局部。用 [外观检查](../ridge-model-fidelity-qa/SKILL.md) 的 check_views.py 核对 full 和哈希，按 [能力检查](../ridge-model-capability-qa/SKILL.md) 清点节点。
- Review 留存版本、参考与偏差、问题机位、修正后证据及分用途结论。重导后更新全部对应证据。区分静态装配、离线量规与 UE 穿戴、抓板和比赛实测，缺参考和未验证项明确列出。
