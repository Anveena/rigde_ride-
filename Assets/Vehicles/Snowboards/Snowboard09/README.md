# Snowboard09 · Jones Flagship 161

[可编辑场景](Source/Snowboard09.blend) · [左前脚 GLB](Export/Snowboard09.glb) · [型号、年款和原图](../../../../Research/Snowboards/Jones/Flagship/README.md)

2026/27 · J.27.SNM.FLA。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 1610 mm，头、腰、尾宽 296 / 252 / 283 mm。[尺码依据](https://www.jonessnowboards.com/products/mens-flagship-snowboard)。孔距约 27.65 像素对应 20 mm，换算约 1610，取 161。有效刃 1200、接雪 1090、半径 9.1 m、参考站距 560。目录后移 20 以居中站姿为基准，实物图两组常规孔的中点相对几何中心后移约 60。
- Freeride CamRock，前长后短，横向抬刃。顶面木纹在前，帆船在后，板底山峰朝向板头。底高的两处零点取距端部 330 和 190 mm。
- 顶面采用 [01-jones.jpg](../../../../Research/Snowboards/Jones/Flagship/01-jones.jpg) 第 105–2330 行，底面采用 [01-jones.jpg](../../../../Research/Snowboards/Jones/Flagship/01-jones.jpg) 第 105–2330 行。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- 每脚 2×6 孔，横向 40、纵向 20 mm，前后孔组中心相对各自固定盘偏 -10 / 10 mm，向尾为正。每组末排向尾 40 mm 另有一对 Float Pack 孔。试配站距 560 mm，固定器中点位于几何中心后 60 mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 1200 mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | -6.66 | 6.66 | 65.00 | 5.00 |
| 120.75 | -135.58 | 135.58 | 24.00 | 6.94 |
| 220.57 | -147.73 | 147.73 | 6.50 | 8.14 |
| 235 | -148.00 | 148.00 | 5.22 | 8.28 |
| 330 | -144.54 | 144.54 | 0.00 | 9.09 |
| 585 | -131.97 | 131.97 | 4.65 | 10.81 |
| 684.25 | -128.79 | 128.79 | 6.10 | 10.56 |
| 878 | -126.00 | 126.00 | 6.92 | 10.30 |
| 949.9 | -126.31 | 126.31 | 7.00 | 10.28 |
| 1145 | -130.21 | 130.21 | 5.11 | 10.48 |
| 1175.3 | -131.21 | 131.21 | 4.70 | 10.30 |
| 1420 | -141.36 | 141.36 | 0.00 | 7.81 |
| 1435 | -141.50 | 141.50 | 0.45 | 7.63 |
| 1505.35 | -134.76 | 134.76 | 9.70 | 6.71 |
| 1610 | -5.80 | 5.80 | 37.00 | 5.00 |

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 9
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 9 --goofy
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard09/SM_Snowboard09`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
