# Bike02 · Santa Cruz V10 8 MY25 DH X01

[棚拍](Review/Studio.png) · [侧面](Review/DriveSide.png) · [分件 Blender](Source/Bike02.blend) · [GLB](Export/Bike02.glb) · [装配记录](Review/Detail.md)

采用 [MY25 DH X01](https://www.santacruzbicycles.com/en-au/products/v-10-dh-x-01-2025) Gloss Black Sparkle，M 码、混合轮组、高位、中立前伸。参考[官方车型支持页与分解图](https://www.santacruzbicycles.com/pages/product-support/v-10-8-my25)及[本地十张资料](../../../../Research/Bikes/Santa%20Cruz/V10%208%20MY25%20DH%20X01/README.md)。轮轴、几何、前后叉和摇臂的建模参数见 [spec.json](Source/spec.json)。

在 Blender 材质预览或支持清漆和环境光的 GLB 查看器中观察。三张贴图已嵌入，包含黑色底漆和稀疏闪点、金属度与粗糙度、切线法线。主架与后叉独立。传动侧字样沿下管表面投射，按照片估计字形和深灰反射，未确认的非传动侧未复刻。头标外形与小字、胎块花纹、螺纹、线材及后拨仍有简化。仅供内部装配与外观研究。

播放 V10_VPP（24 fps，第 1–49 帧）查看后悬挂。第 1、13、25 帧分别为空载、半压缩和全压缩。链条上、下直段随端点调整，未模拟逐节传动和张紧。前叉、转向、曲柄和座杆保留独立节点。Blender 米制，−Y 前，−X 为骑手右。比赛用途待验。

## 在仓库根目录复现

```powershell
& $env:BLENDER_EXE -b -t 5 --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/bike_series.py -- Bike02
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Validation/check_v10.py -- Assets/Vehicles/Bikes/Bike02/Export/Bike02.glb Saved/Temp/Assets/V10.json
```

[专车代码](../../../../Scripts/Assets/Vehicles/bike02_rebuild.py)负责 V10 前后架、连杆、后胆和烘焙。旧版 bike02.py 仍保留作历史复现，运行时请将输出指向临时目录。
