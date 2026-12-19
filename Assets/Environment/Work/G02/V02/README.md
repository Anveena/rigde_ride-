# G02 · 路侧岩块 · V02

Alpes 16 版沿用 [V01 网格](../V01/Export/SM_G02.glb)和原材质槽，保留尺寸、锚点与 UV。此目录仅存新的材质纹理。RGB 为 sRGB 底色，A 为线性粗糙度。

- [M_G02](Textures/T_G02_M_G02_Weather.png)，1024 × 1024 像素，平均粗糙度 0.81。

从工程根目录运行 [制作脚本](../../../../../Scripts/Assets/Environment/Alpes/obstacle_weather.py) 重建本件，依赖 NumPy、SciPy 和 Pillow。

```
python -B Scripts/Assets/Environment/Alpes/obstacle_weather.py G02
```

在 UE 5.9 中以 `-LookG02` 运行[导入脚本](../../../../../Scripts/Import/import_alpes_obstacles.py)，将本件材质接入 `/Game/RidgeRide/Environment/Field/G02`。使用[检查记录](../../../../../Saved/Reports/Assets/G02/V02/Weather.json)核对尺寸与通道。
