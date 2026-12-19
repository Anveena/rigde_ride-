# Ski02 · Rossignol Hero Athlete FIS GS Factory 188 R22

双板静态展示与试配样件，FW26/27，RAPGQ01000。独立左右板各有钢刃、侧墙、R22 平台和银红配色的前后固定器。按[原厂规格](https://www.rossignol.com/us-en/hero-athlete-fis-gs-factory-188-r22-RAPGQ01000.html)取 188 cm、101 / 65 / 82 mm 和全拱形。30 m 为标称转弯半径。板型曲线与固定器尺寸按[项目参考图](../../../../Research/Skis/Rossignol/Hero%20Athlete%20FIS%20GS%20Factory%20188%20R22/README.md)估算，固定器为搭配示意。不得将模型量规用于真实装备配装。

- [Blender 源场景](Source/Ski02.blend) 保留独立分件。[GLB](Export/Ski02.glb) 保留左右板根节点和靴底锚点，合并各板的静态零件。
- [板面](Textures/HeroTop.png) 和 [板底](Textures/HeroBase.png) 均为 512×8192，按图案独立绘制。未嵌入商品照或字体文件。品牌、标识与涂装仅作内部评审，尚未核实发行许可。
- [验收记录](Review/模型验收.md) · [本地 4K 批次](../../../../Saved/Reports/Assets/Ski02/hero-01/review.md) · [产品图](../../../../Saved/Reports/Assets/Ski02/hero-01-fit/product.png)

## 装配

Blender 米制，−Y 朝板头、−X 朝骑手右侧、+Z 朝上。各板原点在板长中点向无载支承平面的投影。左右板中心距 38 cm。各自相对于板中心向后 93 mm 设置绑定器原点，鞋底比支承面高 53 mm，鞋尖朝板头。当前按 315 mm 靴底测试，未实现释放、移动档位、板体弯曲或滑行动画。以 GLB 实际导入后的局部矩阵为准。

## 再生成与复测

从工程根运行，使用 Blender 5.3.1 自带的 Python 3.13 和 NumPy，环境变量 `BLENDER_EXE`、`BLENDER_PYTHON` 由本地配置。重画印花需要 Pillow 13.0.0、Windows Arial Bold 与 Arial Black。验收用 python-fcl 0.7.0.11。在项目已保存的 PNG 上直接建模可跳过重画步骤。示例写到新的测试目录。

```powershell
$deps = Join-Path (Get-Location) 'Saved/Work/Tools/hero_deps'
& $env:BLENDER_PYTHON -m pip install --only-binary :all: --no-deps --target $deps Pillow==13.0.0 python-fcl==0.7.0.11
$env:PYTHONPATH = $deps
$asset = 'Assets/Vehicles/Skis/Ski02'
$batch = 'Saved/Reports/Assets/Ski02/hero-' + (Get-Date -Format yyyyMMdd-HHmmss)
$glb = 'Saved/Temp/Assets/Ski02Test.glb'
& $env:BLENDER_PYTHON Scripts/Assets/Vehicles/ski02_livery.py --output "$asset/Textures"
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski02.py -- --output $glb --blend Saved/Temp/Assets/Ski02Test.blend
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Validation/render_model_review.py -- --asset $glb --preset snow --forward=-Y --output $batch
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 --python-expr "import sys;sys.path.insert(0,'Saved/Work/Tools/hero_deps')" -P Scripts/Validation/inspect_hero.py -- --asset $glb --output "$batch-fit" --product --sweep
& $env:BLENDER_PYTHON .agents/skills/ridge-model-capability-qa/scripts/inspect_asset.py $glb
& $env:BLENDER_PYTHON .agents/skills/ridge-model-fidelity-qa/scripts/check_views.py $glb $batch --preset snow --coverage full
```

[建模脚本](../../../../Scripts/Assets/Vehicles/ski02.py) 复用 [XV 生成器](../../../../Scripts/Assets/Vehicles/snowboard01.py) 的公制网格函数。[涂装脚本](../../../../Scripts/Assets/Vehicles/ski02_livery.py) 按板头起算的毫米位置绘制，字形和条纹需结合 4K 近景检查。[量测脚本](../../../../Scripts/Validation/inspect_hero.py) 从 GLB 读取左右板完整三角形并采样动作。

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski02/SM_Ski02`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
