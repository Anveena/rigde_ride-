# Ski10 · K2 Mindbender 101

2026/27 · KS261790 · R20.5 m。内部静态试配。按[原厂规格](https://k2snow.com/en-us/p/mindbender-101-mens-skis-ks261790)取 185 cm，头、腰、尾宽 130 / 101 / 122 mm。以[项目图库](../../../../Research/Skis/K2/Mindbender%20101/README.md)的 01、02 两张正投影参考分别映射顶底。左右分图，板底视角交换板序。原图、图案与标识未核实发行授权，两个模型文件均含参考贴图，禁止随游戏打包。

[Blender 分件](Source/Ski10.blend) · [GLB](Export/Ski10.glb) · [补充参考](https://blisterreview.com/gear-reviews/2026-2027-k2-mindbender-101)

板尾可读 185 cm。深绿板面与橙红板底各有连续跨板图案。后移、端高和拱高参考同年同尺码实测，其实测直线长 1851 mm、三围 130 / 100.5 / 121.5 mm。按图库 03 的侧视间隙扣除并排板偏移，估计前后起翘段与厚度。

## 放样与装配

- 按图像逐行测边，剔除阴影和倒角，以选定宽度校准平滑截面。距头 161 / 1020 / 1715 mm 设前肩、腰、后肩。以标称长度作投影，板底内刃侧纵向轮廓弧长约 1862.94 mm，不计横向侧切。转弯半径未作物理标定。
- 头尾起翘长各 302 / 348 mm，端点高 49.5 / 31 mm，拱高 3.5 mm，最大总厚 12.4 mm。侧形、支承区和安装位置为模型选值，测评中压平中拱时的端高仅供造型参考，缺同货号裸板无载实测。
- Blender 米制，板头 −Y，骑手右侧 −X。左右根位于支承平面，X 为 +190 / −190 mm。各板 Binding 后移 68 mm，BootSole 高 40 mm。315 mm 靴底，前后趾跟锚点距靴底中心各 157.5 mm。按 [Ski02](../Ski02/README.md) 的卡头分件改为分体平装座、按刹车所在处板宽外扩收臂。固定器配色为示意，未验证真实穿戴、释放、UE 或赛事表现。不得作为实物安装依据。

## 再生成

在仓库根目录设置 BLENDER_EXE 为 Blender 5.3 可执行文件后运行。使用 Blender 自带 NumPy，依赖对应的本地图和[参数表](../../../../Scripts/Assets/Vehicles/ski_freeride_spec.py)。生成器会覆盖本款源场景、GLB 和说明。

~~~powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski_freeride.py -- 10
~~~

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski10/SM_Ski10`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
