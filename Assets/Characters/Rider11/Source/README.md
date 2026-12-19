# 尽墨for车选人模型

这套选人高模在原有米制角色基础上重新雕整面颊、下颌与眼部，调整深色连帽外套和裤腿的形状，给服装添加编织法线和矢量拉链。使用本地单张正面镜像照比对五官和大体造型。侧脸、耳朵、头部纵深与下装仍是造型近似。

- `Scripts/Assets/Characters/build_rider11_display.py` 在 Blender 5.3 中生成可编辑场景，同时导出 `Rider11Display.glb` 和 `Rider11Display.fbx`。GLB 内含独立的 `Rider11Idle` 待机循环与 `Rider11IdleAccent` 短暂侧望。这两个动作在同一站姿开始和结束。
- [ZipperTape.svg](ZipperTape.svg) 是拉链的可编辑矢量母版，[ZipperTape.png](ZipperTape.png) 是 256×4096 的透明栅格。模型 UV 取图内的不透明区域，便于实时导入。PNG 可在关闭滚动条、设备像素比为 1、画布 256×4096 的浏览器中打开 SVG，以透明背景重新栅格化。
- 当前骨架用于选人页待机展示，带 21 个骨骼，保留头、脊柱、手臂、腿与脚的权重。骑行输出需要单独制作变形验证、关节点与 LOD。

传入 Blender 的可执行程序路径，构建到 `Saved` 下的评审目录。

```powershell
& $blender -b --python-exit-code 1 --python ./Scripts/Assets/Characters/build_rider11_display.py -- `
    --out .\Saved\Work\Assets\ArtDrafts\Rider11Rebuild\V3 --render
```
