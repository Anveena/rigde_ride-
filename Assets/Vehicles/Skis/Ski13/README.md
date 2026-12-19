# Ski13 · Völkl Revolt 104

2026/27 · V2610154 · R24.2 / 19 / 22.2 m。内部静态试配。按[原厂规格](https://volkl.com/en-us/p/revolt-104-skis-v2610154)取 180 cm，头、腰、尾宽 132 / 104 / 122 mm。以[项目图库](../../../../Research/Skis/V%C3%B6lkl/Revolt%20104/README.md)的 01、02 两张正投影参考分别映射顶底。左右分图，板底视角交换板序。原图、图案与标识未核实发行授权，两个模型文件均含参考贴图，禁止随游戏打包。

[Blender 分件](Source/Ski13.blend) · [GLB](Export/Ski13.glb) · [补充参考](https://blisterreview.com/gear-reviews/ski-reviews/2020-2021-volkl-revolt-104)

右支可读 180 cm。顶面首尾各拼出一张脸，底面拼画按底视顺序排列。按 01 左支头尾约 y=108 / 1897 px、中间 Team 推荐线约 y=1016 px，推得后移约 14 mm，另一条更靠后的安装线不用于试配。按 03 侧视拟合较深的前翘与短而陡的尾翘，2021/22 旧款 188 cm 实测后移 17.5 mm、端高 68.5 / 43 mm，跨代跨尺寸仅供对照。

## 放样与装配

- 按图像逐行测边，剔除阴影和倒角，以选定宽度校准平滑截面。距头 167 / 962 / 1604 mm 设前肩、腰、后肩。以标称长度作投影，板底内刃侧纵向轮廓弧长约 1820.12 mm，不计横向侧切。转弯半径未作物理标定。
- 头尾起翘长各 330 / 182 mm，端点高 66 / 38 mm，拱高 4.5 mm，最大总厚 11.7 mm。侧形、支承区和安装位置为模型选值，测评中压平中拱时的端高仅供造型参考，缺同货号裸板无载实测。
- Blender 米制，板头 −Y，骑手右侧 −X。左右根位于支承平面，X 为 +190 / −190 mm。各板 Binding 后移 14 mm，BootSole 高 40 mm。315 mm 靴底，前后趾跟锚点距靴底中心各 157.5 mm。按 [Ski02](../Ski02/README.md) 的卡头分件改为分体平装座、按刹车所在处板宽外扩收臂。固定器配色为示意，未验证真实穿戴、释放、UE 或赛事表现。不得作为实物安装依据。

## 再生成

在仓库根目录设置 BLENDER_EXE 为 Blender 5.3 可执行文件后运行。使用 Blender 自带 NumPy，依赖对应的本地图和[参数表](../../../../Scripts/Assets/Vehicles/ski_freeride_spec.py)。生成器会覆盖本款源场景、GLB 和说明。

~~~powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski_freeride.py -- 13
~~~

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Skis/Ski13/SM_Ski13`。左右板合并展示。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
