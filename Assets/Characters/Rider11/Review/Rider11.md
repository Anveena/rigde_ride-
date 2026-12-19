# Rider11 · 尽墨for车

推广员 EX 彩蛋角色的静态评审稿。目前采用用户提供的[正面镜像照](../../../../Research/Characters/Promoters/尽墨for车/README.md)，用手工网格和自制材质表达偏分短发、五官正面轮廓与无标深色连帽外套。

| 交付物 | 用途 |
| --- | --- |
| [Rider11.blend](../Source/Rider11.blend) | 可编辑模型，含单独的五官、发束、服装和评审机位 |
| [Rider11.glb](../Export/Rider11.glb) | 米制静态交换文件，正面朝 Blender 的 −Y |
| [正面肖像评审](Rider11.png) · [全身评审](Rider11-Body.png) | 比例与造型对照 |
| [生成源码](../../../../Scripts/Assets/Characters/rider11.py) | 用 Blender 5.3.1 重建同一版 |

无遮挡正面、左右侧面、背面、站姿全身与服装特写有助于确认下巴、耳朵、头部纵深和身材比例。下装、鞋、双手姿态和背面为暂定，当前服装按自拍中的外观制作。比赛服、护具、骨骼、表情和实时 LOD 留待正式角色制作。

Blender 5.3.1 已验证评审文件重开和 GLB 重新导入。GLB 包含 64 个静态网格、366,232 个三角面和两张内嵌的生成眼部纹理。模型当前展示高度约 1.759 m，为造型预设。评审场景的背景和机位保存在 Blender 文件中。

在工程根目录执行以下命令可重建。用共享的 Blender 安装路径赋值到本地变量 `$blender` 后运行。

```powershell
& $blender -b --python ./Scripts/Assets/Characters/rider11.py -- `
    --output ./Assets/Characters/Rider11/Export/Rider11.glb `
    --blend ./Assets/Characters/Rider11/Source/Rider11.blend `
    --review ./Assets/Characters/Rider11/Review/Rider11.png `
    --body-review ./Assets/Characters/Rider11/Review/Rider11-Body.png
```
