---
name: ridge-model-capability-qa
description: 验收 Ridge Ride 人车、人板能否实际装配和运动。用于 GLB 结构初筛、骨架与锚点、UE 试验场回放、接地、花式、碰撞恢复及分屏复测。外观还原另用 ridge-model-fidelity-qa。
---

# 比赛模型能力验收

## 先确定验什么

按[通用约定](../../../Docs/Art/Standards/模型验收通用约定.md)登记用途、版本、目标配置和证据。查[人车板需求 v1](../../../Docs/Art/Standards/人车板模型需求-v1.md)了解已知风险。版本冲突时以当前受测构建、输入映射和实际资产为准。

- **仅查结构或做制作准备**。列出已经存在的部件、父子关系、可标定点和缺项。用[资产清点脚本](scripts/inspect_asset.py)核对节点 ID、父件、网格与蒙皮引用、关节列表及动画轨道数。从项目根运行 `python .agents/skills/ridge-model-capability-qa/scripts/inspect_asset.py Assets/Characters/Rider11/Export/Rider11Display.glb`，按需追加其他文件。两个验收脚本仅用 Python 3 标准库。系统 python 不可用时，可将命令开头替换为本地 UE 安装下的 Python 解释器。脚本读取 GLB/glTF 元数据，局部平移换算为 cm，原始矩阵仍保留 glTF 单位。对照实际装配确认轴向、蒙皮变形、关节极限和 UE 映射。静态器材可由独立刚体驱动。
- **配装或比赛验收**。先在 UE 核对每席实际加载的网格、骨架、动画驱动、碰撞体和几何参数。列明源文件与运行时资源的对应依据。选装名称、展示待机、同款代理和通过的玩法自动化各自只证明其覆盖范围。正式件未进场时，代理可给出需求，正式件对应能力标 `未验证`。
- **全面验收**。同时使用[细节与还原度](../ridge-model-fidelity-qa/SKILL.md)，两项分别出结论。仅问某一动作时聚焦相关组合和必要的回归项。未要求修改时仅记录缺陷。

按对象读[骑手](../ridge-rider-model-qa/SKILL.md)、[自行车](../ridge-bike-model-qa/SKILL.md)或[单板与双板](../ridge-snow-model-qa/SKILL.md)的能力部分。人车或人板联验同时查双方。用实际组合标识每条结论，复测时一次只换一项。

## 复现和量测

1. 按[场景与用例](references/scenes.md)选入口。普通坡测接触、对抗及登车，混合坡测地表和换装，StylePark 测连续跳台与触地。固定初速、坡面、站姿、输入时刻及机位。选一个正常样本和一个边界样本。
2. 记录父件、局部坐标和轴向、允许范围及来源。按 UE 厘米统一坐标。把接触双方的局部目标经各自父件变换到同一世界帧，补上掌心、靴底等偏移。写明配对的法线应同向或相反。量位置误差、朝向误差、切向滑移、实体最小净距及关节余量。标明间隙正、穿入负。关节链长度、手到握点距离、触发半径分别记录。
3. 对照中立、进入、保持、极值、退出、回位和中断。按动作定义哪些步应接触、可释放或必须分离。记录首次异常步、峰值与持续步数。先查未限幅目标，再查 IK 或程序限幅后结果。目标被夹在极限、骨段被拉长或直接重置到目标时，继续核实真实可达性。主动脱把、离踏和抬轮按释放窗口判断。
4. 分开检查固定步状态、插值画面及真实蒙皮或刚体。物理代理零间隙还需独立测量网格。重心输入、骨盆位置、转动支点、实际质量分布分列，未做质量测量时不推算真实重心。涉及双人时在左右视口分别复查输入、相机、遮挡及恢复控制权。
5. 对整套比赛用途记录构建、硬件、画质、视口、路段、帧时间和模拟步耗时，注明性能预算来源。未知容差或预算先留实测与待定项，不用代理历史峰值自行设合格线。

## 判定

用[评审模板](assets/review.md)写入 `Saved/Reports/Assets/<资产ID>/<新批次>/review.md`。明确源模型、绑定、配装、动画、模拟或显示层的首个异常及复测动作。只有证据能区分责任时才指定改动层。向对应资产评审反馈经实测的需求，列出未验证范围和关键证据链接。

## 人车板目录与装配

DATA-05 在 PowerShell 7.5+、UE 5.9 Win64 Development 和[同一把根锁](../../../AGENTS.md#先锁再写交接后释放)下执行。先按[版本约定](../../../Docs/Engineering/Architecture/人车板目录与兼容性.md)核对范围。每次使用新的字母数字批次，旧包基线保留原样。基线可直接复用 Saved/Reports/Tests/Loadout/G23/MultiG2204。自行冻结时以旧版完整包为第一个参数运行 test_loadout_replay.py，省略 --reference。只用原消费步 CSV 跨构建比对。

~~~powershell
$env:UE_59_ROOT=(Get-ItemProperty 'HKCU:/Software/Epic Games/Unreal Engine/Builds').'5.9'
$py="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"
$pkg=Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$id=Get-Date -Format yyyyMMddHHmmss
$out="$PWD/Saved/Reports/Tests/Loadout/$id"
$ref="$PWD/Saved/Reports/Tests/Loadout/G23/MultiG2204"
$exp="$PWD/Saved/Packages/Win64/Experiments/$id"
function Invoke-LoadoutCheck([string]$Tool,[string[]]$Arguments) {
    & $py -I -B -X utf8 -u "Scripts/Validation/$Tool.py" @Arguments
    if ($LASTEXITCODE) { throw "$Tool failed with $LASTEXITCODE" }
}
Invoke-LoadoutCheck check_loadout_branches @("$out/Scan")
Invoke-LoadoutCheck test_loadout_variants @($pkg,"$out/Variants",$id)
Invoke-LoadoutCheck test_loadout_update @($pkg,"$out/Updates",$id)
Invoke-LoadoutCheck test_loadout_contract @($pkg,"$out/Contract",$id)
Invoke-LoadoutCheck test_loadout_menu @($pkg,"$out/Menu",$id)
Invoke-LoadoutCheck test_loadout_replay @($pkg,"$out/BaseReplay","--reference",$ref)
Invoke-LoadoutCheck compare_loadouts @($pkg,"$exp-Redirect","$out/Compare/Redirect")
$previous=$pkg
foreach ($label in 'Add','Rename','Skin') {
    Invoke-LoadoutCheck compare_loadouts @($previous,"$exp$label","$out/Compare/$label")
    Invoke-LoadoutCheck test_loadout_replay @("$exp$label","$out/${label}Replay","--reference",$ref,"--extended")
    $previous="$exp$label"
}
~~~

- [新增样例](../../../Scripts/Validation/test_loadout_variants.py)为四类各克隆一条配置，复用已有资源与卡片，测试 ID 不依赖原有前缀。P02 自备样本时，将完整制作源复制到 Saved/Temp/Tests 下独立工作区，保留 Assets/Loadouts/Catalog.json 相对路径，按样例添加唯一 ID、清除默认标记、填入同类绑定。用统一入口的 -DataOnly -Loadouts -Workspace 工作区 -BasePackage 原始包 -Version 新版本发布。程序、地图与 Cook 容器必须逐字节不变。查看各版 inventory.json、Variants 下的源、差异和 versions.csv。改名倒序及八件只换外观均应仅改变 appearance。[对比器](../../../Scripts/Validation/compare_loadouts.py)可单独接收两包和新报告目录。
- [更新](../../../Scripts/Validation/test_loadout_update.py)注入不兼容、缺安装资源和清单提交失败。检查 updates.csv、rollback.json。保留 Interrupted 未完成目录和 Redirect 重试包给[读取测试](../../../Scripts/Validation/test_loadout_contract.py)。检查 authoring.csv、runtime.csv、负例消息、日志和退出请求。坏包须在引擎日志中请求状态 2 退出且不得有建席或装配成功记录，不能只看外层启动器退出码，旧 ID 定向与原始包回退均应成功。
- [代码扫描](../../../Scripts/Validation/check_loadout_branches.py)核对生产 C++ 字面值、路径、序号、型号解析、合法类别和改名样本。findings.csv 应只有表头，fixtures.csv 全部为 True。覆盖词法检查，间接调用仍需动态回放。
- [选装](../../../Scripts/Validation/test_loadout_menu.py)核对单人、双人、卡片、车架拒绝、实际预览、分席发车、换装名称和招牌动作旋向。按 results.csv、game.log 与 Saved/Reports/Assets 截图逐项复核，持续加载或缺网格要保留原图并独立复测。[回放](../../../Scripts/Validation/test_loadout_replay.py)按 parity.csv 比较每组双席前 620 步、消费输入、事件和查询，检查互投命中、体力恢复、招牌动作、换装和重试。首差查 first.csv。复算时把包参数换成原始结果目录，另选新输出并加 --from-raw。保留每轮 run.json 的进程及后台采样。
- 另跑[完整回归与输入](../ridge-playtest/SKILL.md#int-与-phy)、[协议与场地更新](../ridge-world-data/SKILL.md#工具链与互读)。仅数据包由完整基包轮转管理，禁止覆盖旧实验或改统一指针。

## 骨架动作与接触接口

ART-02 对照[接口规范](../../../Docs/Art/Standards/骨架动作与接触接口.md)。固定工程根、G23 对应的完整包、UE 5.9 Python、Blender 5.3.1 与现有 Saved/Work/Tools/hero_deps 下的 python-fcl。样本 GLB 只读，扰动只在内存进行。按根协议持锁执行包回归。每轮换新输出目录，保留失败现场。

~~~powershell
$ErrorActionPreference = 'Stop'
$env:UE_59_ROOT=(Get-ItemProperty 'HKCU:/Software/Epic Games/Unreal Engine/Builds').'5.9'
$py="$env:UE_59_ROOT/Engine/Binaries/ThirdParty/Python3/3.13/Win64/python.exe"
$blender=$env:BLENDER_EXE
if (!$blender) { $blender="O:/Program Files/Blender Foundation/Blender 5.3/blender.exe" }
$pkg=Get-Content Saved/Packages/Win64/Unified/current.txt -First 1
$id=Get-Date -Format yyyyMMddHHmmss
$out="$PWD/Saved/Reports/Tests/Loadout/G24/$id"
New-Item -ItemType Directory $out | Out-Null
foreach ($name in 'actions','batches') {
    & $py -I -B -X utf8 "Scripts/Validation/test_rig_$name.py" "$out/$name" *> "$out/$name.log"
    if ($LASTEXITCODE) { throw "ART-02 $name" }
}
& $blender -b --factory-startup --python-exit-code 1 -P Scripts/Validation/inspect_xv.py -- --asset Assets/Vehicles/Snowboards/Snowboard01/Export/Snowboard01.glb --output "$out/Board" *> "$out/Board.log"
if ($LASTEXITCODE) { throw 'Board gauge' }
& $blender -b --factory-startup --python-exit-code 1 -P Scripts/Validation/test_rig_exports.py -- "$out/Rig" *> "$out/Rig.log"
if ($LASTEXITCODE) { throw 'Rig diagnostics' }
Get-Content "$out/Rig/assessment.json"
./Scripts/Validation/Test-Unified.ps1 -Package $pkg -Suite Full -Batch "${id}Full"
./Scripts/Validation/Test-RideModes.ps1 -Package $pkg -Batch "${id}Modes"
./Scripts/Validation/Test-Reproduction.ps1 -Package $pkg -Batch "${id}Replay"
~~~

- [动作](../../../Scripts/Validation/test_rig_actions.py)核对生产表、99 组输入、两种满槽分支和基础动作。按 cases.csv 查字段、行号、重复项和拒绝原因。姿态与旋转的独立预期随实现复审。另在 Full 的 Bike.log 核对 Style 的成功与过晚落地、StyleAnchors、SnowAnchors 和登车记录。四档回放与跨场地按[玩法验证](../ridge-playtest/SKILL.md#int-与-phy)判。
- [批次](../../../Scripts/Validation/test_rig_batches.py)核对库存、主导出、代理能力、依赖、回归和例外。逐项核对 inventory.csv、sources.csv 与 fixtures.csv，反序仍成功，坏定义、漏件和超批等逐一拒绝。新增库存先复核授权再更新清单。
- [导出](../../../Scripts/Validation/test_rig_exports.py)复用资产清点、Ski02 实体和靴底量规。[判据](../../../Scripts/Validation/rig_contract.py)对当前参考层级生效。核对 exports.json 的源摘要与节点索引，cases.json 每项 passed 为真且诊断匹配。按样本、节点或步号查实际值和期望。Board/measure.json 检查实物左前脚，右前脚只做配对夹具。ski.json 的各动作九对距离逐步须为正，移除错高应相交。
- **单独判资产。** 退出码只判采集与诊断。assessment.json 的 FAIL 仍是试配失败。按 Rider01-gaps.json 查缺骨和父件，按 pedal.json 回算每步锚点、屈曲与鞋底间隙，interpolation.json 留帧间超限。采样 0 至 120，步号除 4 加 1 为原 30 fps 帧，末帧闭环。已知缺陷作为负样本，变更后须保留旧结果并独立复测。正例、合成重接触和代理均不得代替正式配装。
