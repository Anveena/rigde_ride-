# Ski11 · LINE Bacon 108

2026/27 · LN261771 · 平均 R17.4 m。内部静态试配。按[原厂规格](https://lineskis.com/en-us/p/bacon-108-skis-ln261771)取 184 cm，头、腰、尾宽 142 / 108 / 137 mm。以[项目图库](../../../../Research/Skis/LINE/Bacon%20108/README.md)的 01、02 两张正投影参考分别映射顶底。左右分图，板底视角交换板序。原图、图案与标识未核实发行授权，两个模型文件均含参考贴图，禁止随游戏打包。

[Blender 分件](Source/Ski11.blend) · [GLB](Export/Ski11.glb) · [补充参考](https://blisterreview.com/gear-reviews/2023-2024-line-bacon-108)

左板尾标注 184 cm。板面拼成白色 8 号球，板底 LINE 与 Bacon 对角分布。原厂给出 12-2-12 轮廓、2.5 × 2.2 mm 钢刃和后移 40 mm。模型取 2 mm 中拱，两端总翘高借用 2023/24 同尺码实测，旧款的 6 mm 中拱未沿用。钢刃按 2.5 mm 宽与 2.2 mm 高建模。

## 放样与装配

- 按图像逐行测边，剔除阴影和倒角，以选定宽度校准平滑截面。距头 162 / 956 / 1687 mm 设前肩、腰、后肩。以标称长度作投影，板底内刃侧纵向轮廓弧长约 1855.82 mm，不计横向侧切。转弯半径未作物理标定。
- 头尾起翘长各 354 / 325 mm，端点高 61 / 51 mm，拱高 2 mm，最大总厚 12.8 mm。侧形、支承区和安装位置为模型选值，测评中压平中拱时的端高仅供造型参考，缺同货号裸板无载实测。
- Blender 米制，板头 −Y，骑手右侧 −X。左右根位于支承平面，X 为 +190 / −190 mm。各板 Binding 后移 40 mm，BootSole 高 40 mm。315 mm 靴底，前后趾跟锚点距靴底中心各 157.5 mm。按 [Ski02](../Ski02/README.md) 的卡头分件改为分体平装座、按刹车所在处板宽外扩收臂。固定器配色为示意，未验证真实穿戴、释放、UE 或赛事表现。不得作为实物安装依据。

## 再生成

在仓库根目录设置 BLENDER_EXE 为 Blender 5.3 可执行文件后运行。使用 Blender 自带 NumPy，依赖对应的本地图和[参数表](../../../../Scripts/Assets/Vehicles/ski_freeride_spec.py)。生成器会覆盖本款源场景、GLB 和说明。

~~~powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski_freeride.py -- 11
~~~

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski11/SM_Ski11`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
