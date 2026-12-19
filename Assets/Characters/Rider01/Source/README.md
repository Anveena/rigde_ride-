# Loïc Bruni 选人展示模型

这套资产用于站立选人展示。脸部和头型参考 UCI 正面及 100% 侧面，服装采用 UCI 正面可见的红色队服与世锦赛袖口。背面与鞋部细节按现有可见资料估计，躯干标识为可编辑的视觉重绘。 [人物参考图](../../../../Research/Characters/Bikes/Loïc%20Bruni/README.md)

- `Jersey.svg` 是可编辑赛服图案，`Jersey.png` 是 4096 × 4096 导入贴图。可执行 `resvg Jersey.svg Jersey.png` 重新栅格化。布料法线由 `Scripts/Assets/Characters/build_rider01_display.py` 生成并打包。
- `Rider01Display` 使用 17 骨骼站立蒙皮。`Rider01Idle` 是带微小胸腔和肩膀起伏的循环待机，`Rider01IdleAccent` 是转头和轻微转肩，再回到相同站姿。
- 用 `blender --background --factory-startup --python-exit-code 1 --python Build.py -- <输出目录>` 生成 `.blend`、含动作的 `.glb`、正面、斜面与胸口近景。分析参考照留在资料目录，模型贴图由项目源生成。

头部以 MakeHuman 解剖数据为底，修改脸部、领口、头发、眼睛及配色。原始 `base.obj` 和两个 `.target` 均来自 MakeHuman 上游，使用项目列出的 CC0 资产许可。赛服、护具、鞋和手套在 `Scripts/Assets/Characters/build_rider01_display.py` 内生成。 [MakeHuman 许可说明](https://github.com/makehumancommunity/makehuman/blob/master/LICENSE.md) · [随附资产许可](LICENSE.ASSETS.md)

此版本的限度是已有照片只支持外观近似，动作是选人站姿，骑行和攻击动作需要针对骑行座姿另行制作。
