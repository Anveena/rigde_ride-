# Snowboard06 · Burton Custom Camber 158

[可编辑场景](Source/Snowboard06.blend) · [左前脚 GLB](Export/Snowboard06.glb) · [型号、年款和原图](../../../../Research/Snowboards/Burton/Custom%20Camber/README.md)

2026/27 · 27WIN-106881 Faded。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 1580 mm，头、腰、尾宽 297 / 254 / 297 mm。[尺码依据](https://www.burton.com/en-us/products/mens-burton-custom-camber-snowboard-106881)。板尾 58 与 158 行对应。有效刃 1215、接雪 1165、半径 7.9 m，站距 560、后移 12.5。
- 传统单拱，深蓝渐变顶面与黄色紫色底图同取 Faded。前后定位箭头在第 868、1640 行，槽唇、压块和端塞按图估算，使用试制双螺栓转接盘。
- 顶面采用 [01-burton.png](../../../../Research/Snowboards/Burton/Custom%20Camber/01-burton.png) 第 125–2300 行，底面采用 [01-burton.png](../../../../Research/Snowboards/Burton/Custom%20Camber/01-burton.png) 第 125–2300 行。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- 两段 Channel 滑槽，每脚两枚 M6 中线螺栓，间距 40 mm 为试配选值。试配站距 560 mm，固定器中点位于几何中心后 12.5 mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 1215 mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | -16.63 | 16.63 | 49.00 | 5.00 |
| 79 | -126.73 | 126.73 | 19.00 | 6.35 |
| 162.74 | -146.54 | 146.54 | 3.00 | 7.52 |
| 195 | -148.50 | 148.50 | 0.73 | 7.90 |
| 219.999 | -148.07 | 148.07 | 0.00 | 8.18 |
| 421.86 | -136.84 | 136.84 | 3.80 | 9.96 |
| 522.5 | -132.33 | 132.33 | 5.33 | 10.69 |
| 802.5 | -127.00 | 127.00 | 8.10 | 10.30 |
| 802.64 | -127.00 | 127.00 | 8.10 | 10.30 |
| 1082.5 | -132.33 | 132.33 | 5.45 | 10.62 |
| 1173.94 | -136.37 | 136.37 | 4.10 | 9.92 |
| 1385 | -148.07 | 148.07 | 0.00 | 7.90 |
| 1410 | -148.50 | 148.50 | 1.04 | 7.61 |
| 1485.2 | -136.81 | 136.81 | 12.00 | 6.59 |
| 1580 | -22.27 | 22.27 | 44.00 | 5.00 |

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 6
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- 6 --goofy
```

## UE 选装

内部选装页使用 `/Game/RidgeRide/Vehicles/Snowboards/Snowboard06/SM_Snowboard06`。局内使用同类代理模型。见[导入与复验](../../../../Docs/Art/雪具模型索引.md#ue-选装)。
