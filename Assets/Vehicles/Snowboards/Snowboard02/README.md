# Snowboard02 · Salomon Highpath 159

[可编辑场景](Source/Snowboard02.blend) · [左前脚 GLB](Export/Snowboard02.glb) · [型号、年款和原图](../../../../Research/Snowboards/Salomon/Highpath/README.md)

2026/27 · L45434200。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 1590 mm，头、腰、尾宽 304 / 257 / 301 mm。[尺码依据](https://salomongcc.com/pages/size-chart)。头腰尾宽取 159 表。GCC 列 1210 有效刃、1115 接雪长、570 站距和 7.7 m 半径，旧工程标注 7.2 m。按宽度和照片拟合渐变侧切，未强制单一半径。
- Rock Out Camber，脚下双拱，中段过渡平缓。顶面纵条及蓝色中线贯穿孔组，板底蓝字沿板长。实拍组距折算约 550，试配采用较接近的孔位。
- 顶面采用 [02-topsheet-and-base.png](../../../../Research/Snowboards/Salomon/Highpath/02-topsheet-and-base.png) 第 167–1830 行，底面采用 [02-topsheet-and-base.png](../../../../Research/Snowboards/Salomon/Highpath/02-topsheet-and-base.png) 第 171–1828 行。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- 每脚 2×7 孔，横向 40、纵向 20 mm，孔组中心相对固定盘向尾偏 0 mm。试配站距 550 mm，固定器中点位于几何中心后 35 mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 1210 mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | -3.95 | 3.95 | 56.00 | 5.00 |
| 55.65 | -114.20 | 114.20 | 37.00 | 5.97 |
| 119.25 | -145.04 | 145.04 | 13.00 | 6.94 |
| 193.98 | -151.96 | 151.96 | 1.80 | 7.88 |
| 200 | -152.00 | 152.00 | 1.51 | 7.95 |
| 254.4 | -150.19 | 150.19 | 0.00 | 8.50 |
| 492.9 | -135.93 | 135.93 | 8.60 | 10.42 |
| 555 | -133.31 | 133.31 | 7.60 | 10.76 |
| 636 | -130.75 | 130.75 | 6.10 | 10.62 |
| 811 | -128.50 | 128.50 | 6.10 | 10.30 |
| 954 | -129.96 | 129.96 | 6.10 | 10.34 |
| 1081.2 | -133.72 | 133.72 | 8.20 | 10.62 |
| 1105 | -134.68 | 134.68 | 8.04 | 10.57 |
| 1367.4 | -149.34 | 149.34 | 0.00 | 8.19 |
| 1410 | -150.50 | 150.50 | 2.61 | 7.72 |
| 1478.7 | -145.47 | 145.47 | 12.60 | 6.83 |
| 1590 | -4.82 | 4.82 | 37.50 | 5.00 |

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 2
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 2 --goofy
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard02/SM_Snowboard02`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
