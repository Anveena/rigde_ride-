# Snowboard03 · Salomon Assassin Pro 159

[可编辑场景](Source/Snowboard03.blend) · [左前脚 GLB](Export/Snowboard03.glb) · [型号、年款和原图](../../../../Research/Snowboards/Salomon/Assassin%20Pro/README.md)

2026/27 · L49292000。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 1590 mm，头、腰、尾宽 301 / 255 / 301 mm。[尺码依据](https://salomongcc.com/pages/size-chart)。中标小号数字可辨为 159。按 159 表取头腰尾宽，有效刃 1205、接雪长 1115、站距 570、侧切 7.9 m。
- Rock Out Camber，定向双向板。两端有斜切肩，灰色顶面中缝接徽标，蓝黑板底字标在板头半区。
- 顶面采用 [02-topsheet-and-base.png](../../../../Research/Snowboards/Salomon/Assassin%20Pro/02-topsheet-and-base.png) 第 170–1828 行，底面采用 [02-topsheet-and-base.png](../../../../Research/Snowboards/Salomon/Assassin%20Pro/02-topsheet-and-base.png) 第 176–1826 行。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- 每脚 2×6 孔，横向 40、纵向 20 mm，孔组中心相对固定盘向尾偏 10 mm。试配站距 570 mm，固定器中点位于几何中心后 5 mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 1205 mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | -3.01 | 3.01 | 49.00 | 5.00 |
| 103.35 | -139.25 | 139.25 | 14.00 | 6.71 |
| 198 | -150.50 | 150.50 | 1.64 | 7.92 |
| 238.5 | -149.40 | 149.40 | 0.00 | 8.35 |
| 492.9 | -134.48 | 134.48 | 7.10 | 10.57 |
| 515 | -133.51 | 133.51 | 7.04 | 10.66 |
| 683.7 | -128.50 | 128.50 | 5.40 | 10.34 |
| 800 | -127.50 | 127.50 | 5.40 | 10.30 |
| 906.3 | -128.33 | 128.33 | 5.40 | 10.32 |
| 1085 | -133.49 | 133.49 | 7.08 | 10.64 |
| 1097.1 | -134.01 | 134.01 | 7.10 | 10.59 |
| 1351.5 | -148.85 | 148.85 | 0.00 | 8.35 |
| 1403 | -150.50 | 150.50 | 2.38 | 7.80 |
| 1486.65 | -139.24 | 139.24 | 13.00 | 6.71 |
| 1590 | -3.01 | 3.01 | 46.00 | 5.00 |

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 3
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 3 --goofy
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard03/SM_Snowboard03`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
