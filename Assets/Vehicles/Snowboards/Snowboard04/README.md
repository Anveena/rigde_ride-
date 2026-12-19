# Snowboard04 · HEAD E.B.I. LYT 156

[可编辑场景](Source/Snowboard04.blend) · [左前脚 GLB](Export/Snowboard04.glb) · [型号、年款和原图](../../../../Research/Snowboards/HEAD/E.B.I.%20LYT/README.md)

2026/27 · 330035。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 1560 mm，头、腰、尾宽 309 / 268 / 297 mm。[尺码依据](https://steep.jp/wp-content/uploads/2026/06/26-27_head_SB_cata_single.pdf#page=7)。156 行列腰宽 268、有效刃 1125、半径 8.4/7.2 m、站距 560、后移 15。头尾按图宽比估算。目录后移与几何中点后移基准有别，按图核对长板头和孔组。
- Hybrid Camber Pop 长定向板。头端削角，顶面有浅棕色窗口。橙色燕尾按顶面第 815–865 行分叉，底面按第 829–864 行分别配准。尾刃沿各齿尖和凹口闭合。尾部标字 156。
- 顶面采用 [01-topsheet-and-base.webp](../../../../Research/Snowboards/HEAD/E.B.I.%20LYT/01-topsheet-and-base.webp) 第 45–865 行，底面采用 [01-topsheet-and-base.webp](../../../../Research/Snowboards/HEAD/E.B.I.%20LYT/01-topsheet-and-base.webp) 第 46–864 行。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- 每脚 2×6 孔，横向 40、纵向 20 mm，孔组中心相对固定盘向尾偏 -10 mm。试配站距 560 mm，固定器中点位于几何中心后 85 mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 1125 mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | -4.63 | 4.63 | 65.00 | 5.00 |
| 140.4 | -138.50 | 138.50 | 22.00 | 7.26 |
| 234 | -152.06 | 152.06 | 6.00 | 8.35 |
| 280 | -154.50 | 154.50 | 1.03 | 8.77 |
| 304.2 | -154.05 | 154.05 | -0.00 | 8.97 |
| 585 | -138.86 | 138.86 | 5.47 | 10.84 |
| 624 | -137.50 | 137.50 | 5.70 | 10.81 |
| 860 | -134.00 | 134.00 | 5.70 | 10.29 |
| 1076.4 | -136.98 | 136.98 | 5.70 | 10.39 |
| 1145 | -138.99 | 138.99 | 5.05 | 10.32 |
| 1404 | -148.50 | 148.50 | 0.00 | 7.47 |
| 1405 | -148.50 | 148.50 | 0.00 | 7.45 |
| 1560 | -128.90 | 128.90 | 29.00 | 5.00 |

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 4
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 4 --goofy
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard04/SM_Snowboard04`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
