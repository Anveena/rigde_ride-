# Snowboard01 · Rossignol XV 156

2026-12-12 重建的内部外观与静态试配样件。按 [RENV101000 2024/25 和 RGNHC04 M/L 黑色固定器](../../../../Research/Snowboards/Rossignol/XV%20156/README.md)制作。板面、板底使用仓库已有的商品照片作 UV 来源，GLB 和 Blender 文件均内嵌图片，仅供内部评审。未确认再发行许可，勿纳入发布包。

- [可编辑 Blender 源文件](Source/Snowboard01.blend)与[左脚在前 GLB](Export/Snowboard01.glb)使用米制，Blender 板头 −Y、右侧 −X、向上 +Z。根节点在无载板长中点的支承平面投影。模型静态，无碰撞、蒙皮或动画。源场景保留分件，GLB 按父件和测量用途合并成 9 个网格，共 136912 个三角形。
- 板长按平面投影 1560 mm，板头、腰、尾宽目标 300 / 255 / 290 mm。无载翘曲、侧切曲线及五金尺寸按设计和照片估算。共用图的 159 字样由独立几何字标覆盖并改为 156，保留原图不变。尺码细节与高背结构仍需同版实物比对。
- 前后固定器中心相距 540 mm，整体后移 30 mm。前后脚相对横站向外各 14°。局部 +X 指向鞋尖，靴底基准在固定器上方 29 mm。右前脚配置用生成参数切换，保持板体和涂装朝向。两组 2×4 孔位仅验证上述组合。
- [评审记录](Review/重建验收.md) · [完整本地批次](../../../../Saved/Reports/Assets/Snowboard01/xv-rebuild-03/review.md)

## 复现

在仓库根运行。使用 Blender 5.3.1。第二行输出到临时目录，使用新批次名复测。`--product` 含 Cycles 产品图，`--details` 只生成 EEVEE 补图。去掉 `--goofy` 生成左前脚，增加 `--blend` 和目标路径保存可编辑场景。

```powershell
$test = 'Saved/Temp/Assets/XVTest.glb'
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard01.py -- --output $test --goofy
$batch = 'Saved/Reports/Assets/Snowboard01/test-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Validation/inspect_xv.py -- --asset $test --output "$batch-fit" --product
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Validation/render_model_review.py -- --asset $test --preset snow --forward=-Y --output $batch
python .agents/skills/ridge-model-capability-qa/scripts/inspect_asset.py $test
python .agents/skills/ridge-model-fidelity-qa/scripts/check_views.py $test $batch --preset snow --coverage full
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard01/SM_Snowboard01`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
