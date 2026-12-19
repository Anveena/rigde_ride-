# Snowboard05 · HEAD Daymaker LYT 156

[可编辑场景](Source/Snowboard05.blend) · [左前脚 GLB](Export/Snowboard05.glb) · [型号、年款和原图](../../../../Research/Snowboards/HEAD/Daymaker%20LYT/README.md)

2026/27 · 330516。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 1560 mm，头、腰、尾宽 291 / 246 / 291 mm。[尺码依据](https://steep.jp/wp-content/uploads/2026/06/26-27_head_SB_cata_single.pdf#page=12)。156 行列腰宽 246 (250)、有效刃 1211、半径 7.9/7.8/7.9 m、站距 580、后移 10。按普通版取 246，头尾宽按照片估算。
- Hybrid Camber DCT，中段收腰轻微起伏。白色顶面为上下倒影，蓝色板底的 HEAD 字样朝上。板尾标明 156。
- 顶面采用 [01-topsheet.webp](../../../../Research/Snowboards/HEAD/Daymaker%20LYT/01-topsheet.webp) 第 60–850 行，底面采用 [02-base.webp](../../../../Research/Snowboards/HEAD/Daymaker%20LYT/02-base.webp) 第 71–839 行。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- 每脚 2×5 孔，横向 40、纵向 20 mm，孔组中心相对固定盘向尾偏 0 mm。试配站距 580 mm，固定器中点位于几何中心后 10 mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 1210 mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | -3.93 | 3.93 | 46.00 | 5.00 |
| 95.16 | -135.23 | 135.23 | 13.00 | 6.62 |
| 180 | -145.50 | 145.50 | 0.36 | 7.76 |
| 193.44 | -145.36 | 145.36 | 0.00 | 7.91 |
| 444.6 | -131.31 | 131.31 | 6.80 | 10.31 |
| 500 | -128.83 | 128.83 | 6.58 | 10.65 |
| 780 | -123.00 | 123.00 | 3.80 | 10.30 |
| 785 | -123.00 | 123.00 | 3.80 | 10.30 |
| 1080 | -129.24 | 129.24 | 6.71 | 10.58 |
| 1115.4 | -130.83 | 130.83 | 6.80 | 10.39 |
| 1366.56 | -145.10 | 145.10 | 0.00 | 7.91 |
| 1390 | -145.50 | 145.50 | 1.07 | 7.64 |
| 1464.84 | -135.23 | 135.23 | 13.00 | 6.62 |
| 1560 | -3.93 | 3.93 | 43.00 | 5.00 |

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 5
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 5 --goofy
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard05/SM_Snowboard05`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
