# N34 · 折枝和针叶残屑

六段风折枝、散落山毛榉枯叶与针叶，留出透土空隙。建议沿路肩分散放置，用坡面法线确定朝向，避免整团悬空。

## V01

- 近景网格长宽约 1.293 × 0.600 米，地上 6.3 厘米、埋地 2.0 厘米。GLB 以米计，Y 轴向上，X 轴沿长边，根节点在地表。仅用于视觉布置。
- [近景](V01/Export/N34.glb) 928 个三角面，[远景](V01/Export/N34_LOD1.glb) 148 个三角面。单材质，双面裁切，共用 [2048 × 2048 RGBA 图集](V01/Textures/N34_BaseColor.png)。树皮、落叶和针叶由项目代码生成。
- [Blender 预览](V01/Review/Quarter.png) 中的中性地面用于观察埋深。两档网格通过 verify_forest.read 的面、法线、UV、图集一致性检查。
- UE 接入路径为 `/Game/RidgeRide/Environment/Field/N34`，由地图组统一导入，关卡验证见[地图文档](../../../../Docs/Maps/Alpes/Alpes.md)。

## 复建

[源脚本](../../../../Scripts/Assets/Environment/Alpes/edge_roots.py) 依赖 NumPy、SciPy 和 Pillow。以下命令从工程根目录运行。第二条命令重绘 N33 和 N34 两件模型的预览。

```powershell
python -B Scripts/Assets/Environment/Alpes/edge_roots.py N34
blender --background --factory-startup --python-exit-code 1 --python Scripts/Assets/Environment/Alpes/edge_roots.py -- --preview
```
