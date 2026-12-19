# N33 · 外露侧根

主根随路坎缓弯，四道分叉和小根回入土层。建议主轴斜穿路肩，避开最常骑行的压实带。

## V01

- 近景网格长宽约 1.139 × 0.540 米，地上 8.4 厘米、埋地 9.0 厘米。GLB 以米计，Y 轴向上，X 轴沿长边，根节点在地表。仅用于视觉布置。
- [近景](V01/Export/N33.glb) 1088 个三角面，[远景](V01/Export/N33_LOD1.glb) 174 个三角面。单材质，双面裁切，共用 [2048 × 2048 RGBA 图集](V01/Textures/N33_BaseColor.png)。树皮、落叶和针叶由项目代码生成。
- [Blender 预览](V01/Review/Quarter.png) 中的中性地面用于观察埋深。两档网格通过 verify_forest.read 的面、法线、UV、图集一致性检查。
- UE 接入路径为 `/Game/RidgeRide/Environment/Field/N33`，由地图组统一导入，关卡验证见[地图文档](../../../../Docs/Maps/Alpes/Alpes.md)。

## 复建

[源脚本](../../../../Scripts/Assets/Environment/Alpes/edge_roots.py) 依赖 NumPy、SciPy 和 Pillow。以下命令从工程根目录运行。第二条命令重绘 N33 和 N34 两件模型的预览。

```powershell
python -B Scripts/Assets/Environment/Alpes/edge_roots.py N33
blender --background --factory-startup --python-exit-code 1 --python Scripts/Assets/Environment/Alpes/edge_roots.py -- --preview
```
