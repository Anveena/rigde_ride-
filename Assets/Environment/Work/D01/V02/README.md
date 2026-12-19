# D01 · 红白赛事带 · V02

Alpes 16 版沿用 [V01 网格](../V01/Export/SM_D01_Ribbon_LOD0.glb)和原材质槽，保留尺寸、锚点与 UV。此目录仅存新的材质纹理。RGB 为 sRGB 底色，A 为线性粗糙度。

- [Ribbon](Textures/T_D01_Ribbon_Weather.png)，512 × 512 像素，平均粗糙度 0.44。

从工程根目录运行 [制作脚本](../../../../../Scripts/Assets/Environment/Alpes/obstacle_weather.py) 重建本件，依赖 NumPy、SciPy 和 Pillow。

```
python -B Scripts/Assets/Environment/Alpes/obstacle_weather.py D01
```

在 UE 5.9 中以 `-LookD01` 运行[导入脚本](../../../../../Scripts/Import/import_alpes_obstacles.py)，将本件材质接入 `/Game/RidgeRide/Environment/Field/D01`。使用[检查记录](../../../../../Saved/Reports/Assets/D01/V02/Weather.json)核对尺寸与通道。
