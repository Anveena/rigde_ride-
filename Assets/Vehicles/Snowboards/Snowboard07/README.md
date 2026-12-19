# Snowboard07 · CAPiTA Mercury 158W

[可编辑场景](Source/Snowboard07.blend) · [左前脚 GLB](Export/Snowboard07.glb) · [型号、年款和原图](../../../../Research/Snowboards/CAPiTA/Mercury/README.md)

2026/27 · FRD05 Mercury。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 1580 mm，头、腰、尾宽 307 / 263 / 307 mm。[尺码依据](https://capitasnowboarding.com/products/capita-mercury-mens-snowboard-2027)。腰侧 58W，按原厂第九列取 158W、有效刃 1223、五段侧切 7.9/3/−1.5/3/7.9 m。[经销表](https://getboards.com/capita-mens-mercury-snowboard-2027/)列参考站距 22 英寸、后移半英寸，头尾列 309，采用原厂 307。
- 混合拱形，腰线加入短反弧。按色度排除浅色图右侧灰色阴影，板底字标在橙色板头半区。
- 顶面采用 [01-capita.jpg](../../../../Research/Snowboards/CAPiTA/Mercury/01-capita.jpg) 第 462–4002 行，底面采用 [02-capita.jpg](../../../../Research/Snowboards/CAPiTA/Mercury/02-capita.jpg) 第 406–4038 行。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- 每脚 2×6 孔，横向 40、纵向 20 mm，前后孔组中心相对各自固定盘偏 -10 / 10 mm，向尾为正。按加入波刃或反弧后的采样最窄处校准腰宽，中心修正量 −0.662 mm，至两肩衰减为零。试配站距 560 mm，固定器中点位于几何中心后 12.7 mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 1210 mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | -3.07 | 3.07 | 50.00 | 5.00 |
| 90.06 | -131.19 | 131.19 | 19.00 | 6.52 |
| 185 | -153.50 | 153.50 | 6.50 | 7.79 |
| 219.62 | -152.70 | 152.70 | 4.00 | 8.17 |
| 320.74 | -146.78 | 146.78 | 0.00 | 9.09 |
| 522.7 | -136.30 | 136.30 | 4.74 | 10.70 |
| 556.16 | -135.09 | 135.09 | 5.30 | 10.72 |
| 790 | -131.80 | 131.80 | 7.00 | 10.30 |
| 1023.84 | -135.09 | 135.09 | 5.30 | 10.61 |
| 1082.7 | -137.31 | 137.31 | 4.11 | 10.62 |
| 1259.26 | -146.78 | 146.78 | 0.00 | 9.12 |
| 1360.38 | -152.70 | 152.70 | 4.00 | 8.17 |
| 1395 | -153.50 | 153.50 | 6.50 | 7.79 |
| 1489.94 | -130.62 | 130.62 | 19.00 | 6.52 |
| 1580 | -6.14 | 6.14 | 50.00 | 5.00 |

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 7
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 7 --goofy
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard07/SM_Snowboard07`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
