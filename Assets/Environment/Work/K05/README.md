# K05 阿尔卑斯山体地表

[整山色彩图](V01/Textures/TerrainTint_BaseColor.png)为 4096 × 4096 的 RGB 纹理。覆盖东西 14,112 米、南北 10,584 米，世界原点位于贴图中心。以高程、坡度、局部洼地与林线分布生成颜色乘数。使用世界坐标采样，路面材质按磨痕与铺装权重减弱大范围染色。

从工程根目录运行 [landform.py](../../../../Scripts/Assets/Environment/Alpes/landform.py)，需要先生成 Relief 版 Alpes.bin。由 [import_alpes_snow.py](../../../../Scripts/Import/import_alpes_snow.py) 的 `-ReliefImport` 入口构建 M_Landform，引用已有雪层、土路和沥青材质贴图。保留原有文件时，若重绘色彩图需在 UE 编辑器中对贴图重新导入。

09 首轮村道带绿，调整后在沥青位置排除了地表色图。验收时检查远坡、村道和窄土径间的色差。该层只参与渲染，不影响轮胎接触。
