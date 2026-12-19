# 山地车系列建模参数

每车一个 Source/spec.json。以下为示意，数值单位 mm，二维点 [前向,高度]，后轴地面投影为 [0,0]，前轴为 [wheelbase,前轮半径]。截面站点 [前向,高度,完整宽度,侧视完整厚度]，按管轴方向连续排列，至少两站，弯曲处加站。颜色用 sRGB 十六进制。请按照片用轮轴配准，记录原图与估算。头管上端取 [bb前向+reach,bb高+stack]，下端沿前下方延伸。管件相交处充分重叠。示意值不对应具体车辆。

```json
{
  "model":"Brand Model",
  "size":"M",
  "reference":"Trek/Session 9 X01 2025/01-studio-drive-side.jpg",
  "axles":[[320,720],[1420,704]],
  "wheelbase":1260, "radii":[375,356], "tire":62,
  "bb":[438,350], "head":[900,975], "angle":63, "headLength":110,
  "seat":[310,711], "saddle":[270,807], "bar":[910,1040], "barWidth":800,
  "travel":[200,200], "dual":true, "crank":165,
  "paint":"#ce2430", "rearPaint":"#343438", "fork":"#212128", "stanchion":"#bf9044",
  "brand":"TREK", "ink":"#ffffff", "tireBrand":"MAXXIS", "tireInk":"#ffce22",
  "top":[[310,700,39,35],[680,910,58,48],[921,938,57,70]],
  "down":[[438,350,76,80],[650,520,74,93],[954,880,60,95]],
  "post":[[438,350,60,59],[340,630,47,48],[310,711,39,40]],
  "pivot":[420,425], "upper":[350,600],
  "stay":[[0,356,19,26],[211,520,20,32],[350,600,20,28]],
  "chainstay":[[0,356,19,28],[420,425,24,45]],
  "link":[[350,600],[380,640],[462,570]],
  "shock":[[545,780],[462,570]], "coil":true, "spring":"#232323",
  "idler":[420,448], "motor":false,
  "extra":[{"name":"Brace","part":"frame","color":"#ce2430","path":[[351,600,42,48],[540,445,56,46]]}]
}
```

- reference 为 Research/Bikes 下的相对路径，axles 为该原图后、前轴像素坐标（原点左上），非标准侧视可省略 axles 并写明原因。radii、travel 为前、后顺序。tire 为胎宽。seat 为座管口，saddle 为鞍面中心，bar 为把横中心，head 为头管顶端，angle 为头管与地面夹角（度）。
- pivot 为后叉主枢点，upper 为后上叉前端，stay 由后轴至 upper，chainstay 由后轴至 pivot，成对生成，横向避轮。link 为摇臂二维轮廓点，连成多段销轴板，shock 为固定眼、活动眼。无摇臂或无导轮省略 link 或 idler。硬尾省略 shock、link，pivot 和 upper 仍填连接位置。extra 可选，part 可为 frame、rear 或 link，默认中置，可加 offset 数值生成左右对称件，值为单侧距中线距离。

## 可选细节

- `brandTube` 取 `top` 时将字标投到上管，默认在下管。`brandPanel` 可指定一个中置的 extra 部件名称，改为投射到该部件。`brandSpan` 是沿轮廓折线的起止比例，`brandHeight` 是字高上限。前叉字样和颜色由 `forkLabel`、`forkInk` 指定。
- `sidewall` 为胎壁胶色。`hubs` 是前、后开档宽度。`dropper` 为升降座杆内管颜色。`cage` 定义水壶架两个安装点，构建时按下管表面修正安装深度。
- `twinChain` 配合 `idler` 表示同轴双链轮。链条为中立姿态几何体。`frameset` 为真时仅生成车架组，保留装配假设用于定位，不生成前叉、车轮、鞍把和脚踏组件。
