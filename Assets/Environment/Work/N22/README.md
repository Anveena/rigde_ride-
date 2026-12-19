# N22 · 冷灰板岩片堆

Alpes N 组，V01。原点在坡面中央，长轴 X，与坡面法线对齐。占地 2.7 × 1.3 米，露出约 0.35 米，埋入 0.306 米。仅作环境装饰。

原创程序网格由 28 块岩石组成。倾斜节理面、层理和切口控制几何轮廓，同一组空间采样产生铁锈斑、晶屑、石英脉与裂隙，使用固定随机种子。

在工程根目录使用装有 NumPy、SciPy、Pillow 的 Python 执行 `python Scripts/Assets/Environment/Alpes/talus_variants.py N22`。

[近景 4968 面](V01/Export/N22.glb) · [远景 768 面](V01/Export/N22_LOD1.glb) · [Blender 近景预览](V01/Review/N22.png)

两个 GLB 使用米制 Y 向上，单材质，嵌入同一 sRGB 底色。UE 目标目录为 `/Game/RidgeRide/Environment/Field/N22`。由地图脚本另接 [DirectX 法线](V01/Textures/T_N22_Normal.png) 与 [遮蔽度、粗糙度、金属度](V01/Textures/T_N22_ORM.png)。实机接入检查见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。
