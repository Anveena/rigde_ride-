# Bike01 · S-Works Demo 11 S3

本次重建采用 94527-01（CHAR-DLMMET-WHT），S3 高中轴、中性前伸量。按[用户原图和同涂装图库](../../../../Research/Bikes/Specialized/S-Works%20Demo%2011/README.md)重新构造一体式碳架、后叉和连杆、双肩前叉、轮组、传动、制动、把组及座组。几何基准见[原厂规格表](https://www.specialized.com/ae/en/s-works-demo-11/p/4293955)。独立年款未确认。实车标识仅作内部评审，发布授权未确认。

- [可编辑 Blender 源文件](Source/Demo11-S3.blend)和[自包含 GLB](Export/Bike01.glb)
- [前斜视图](Review/Demo11-S3.png)、[传动侧正视图](Review/Demo11-S3-DriveSide.png)、[漆面近景](Review/Demo11-S3-Paint.png)、[漆面评审（v5）](Review/Paint.md)和[装配记录（v4）](Review/Rebuild.md)。文件名含 Fork-before 和 Fork-after 的图仅用于旧版对照。
- [前胎和前叉 SVG 与 PNG 对应表](Source/ForkDecals/README.md)。两胎使用同一母版，按各自半径投影。S-WORKS 改为沿下管曲面投射的轮廓网格，轮圈、座杆与曲柄小字为近似排版。

## 查看车架涂装

用 Blender 材质预览或渲染模式观察，转动车身看条状高光和弹簧倒影。GLB 查看器需支持 `KHR_materials_clearcoat` 并开启环境照明。实体模式的单色显示会隐藏漆面细节。

[漆面脚本](../../../../Scripts/Assets/Vehicles/bike01_paint.py)由重建脚本调用，重新展开主架、后上叉和后下叉，写入三张共用的 2048 × 2048 贴图。BaseColor 使用 sRGB。MetallicRoughness 的 G 存粗糙度、B 存金属度，和切线空间 Normal 一样按非颜色数据读取。清漆层独立控制。三张贴图随源文件和 GLB 打包。旧版 Bike01-Carbon.png 不再驱动车架。

## 观察后悬挂

在 Blender 播放第 1–49 帧，或在支持动画的 GLB 查看器中播放 `RearSuspension`。第 1、13、25 帧依次为中立、半行程和全压缩，第 49 帧回到中立。装配演示固定主车架，后轴上升 200 mm。上摇臂和下拉杆分别通过两圆求交保持销轴闭合。弹簧沿后胆轴向缩短。隐藏连杆为拟合布局，未标定实车杠杆率、阻尼和受力。链条、飞轮和输出轮随同轴后叉运动，未模拟踩踏和换挡。

座杆按[Demo 11 装配页](https://support.specialized.com/kb/sp_da-dk/content/ECV3-9461/Demo-11-Opstning-og-tilbehr)使用 250 mm 长和 30.9 mm 外径。SeatpostAxis 沿自身记录轴向从中立位移动 −42 至 +43 mm，分别对应插入 160 至 75 mm。以杆底至夹头中心为模型量测基准。夹头和抓鞍点随动。此范围仅用于数字样件。

Blender 以米计，−Y 前、−X 骑手右、Z 上。车根位于轴间中点投影，空载平地 Z = 0。前后轮标称 29 × 2.4 和 27.5 × 2.4，轴高 37.5、35.6 cm。轮胎实体外径按设计轮廓测量，规格和实测分列见记录。源文件按零件编辑。GLB 仅按同父件和材质合批，保留刚体枢轴。每个有方向的空节点在 axis_blender 中记录 Blender 局部方向。驱动端需要读取该向量，转向和座杆不沿世界竖轴。

## 在仓库根目录复现

使用 Blender 5.3.1，令 `$env:BLENDER_EXE` 指向可执行文件，`$python` 指向 Python 3。每次检查用独立新目录。重建会同时写入 Source 和 Export。旧版 bike01.py 继续提供基础几何函数，直接运行它会生成旧车。

```powershell
$glb = 'Assets/Vehicles/Bikes/Bike01/Export/Bike01.glb'
$out = 'Saved/Reports/Assets/Bike01/' + (Get-Date -Format yyyyMMdd-HHmmss)
& $env:BLENDER_EXE -b -t 4 --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/bike01_rebuild.py -- --output $glb
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Validation/render_model_review.py -- --asset $glb --preset bike --forward=-Y --output "$out/full"
& $env:BLENDER_EXE -b -t 6 --gpu-backend opengl --factory-startup --python-exit-code 1 -P Scripts/Validation/check_bike01.py -- $glb "$out/Details" --movie
& $python .agents/skills/ridge-model-fidelity-qa/scripts/check_views.py $glb "$out/full" --preset bike --coverage full
& $python .agents/skills/ridge-model-capability-qa/scripts/inspect_asset.py $glb > "$out/inventory.json"
```

check_bike01.py 可在末尾加 `--measure` 跳过局部出图。测试仅覆盖 GLB 导入、有限姿态采样及指定网格相交检查。选装导入器会合并静态网格，现有 UE 资源和试玩代理均未随本次制作更新。
