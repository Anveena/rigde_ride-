# Rider02 · 2026-12-13 静态面部重建

UE 5.9 MetaHuman Character，Windows，RTX 4090。使用[本地登记照片](../../../../../Research/Characters/Bikes/Jackson%20Goldstone/sources.json)。没有补拍，没有把肖像照片上传到纹理服务。03 无帽闭嘴照用于正面比例，01、03、04、06 四张照片用于整体特征比较。03 也参与了拟合，因此不能当作独立测试集。缺少与 03 相同表情、同焦距的侧面和斜侧照片，侧向深度保留为制作假设。

## 皮肤

1. 先在 [V17](V17/README.md) 上固定机位与灯光，纹理池从 1000 MB 增至 3000 MB，同时让 Face 组件请求贴图常驻。重复帧的画面左、右颊局部对比度从 1.1750、1.0462 增至 1.3673、1.2474。等待时间也发生了变化。[原始记录](../../../../../Saved/Reports/Assets/Rider02/20261213-Rebuild/SkinV17/contrast.json)和[纹理清单](../../../../../Saved/Reports/Assets/Rider02/20261213-Rebuild/SkinV17/face-textures.json)来自独立评审工程，未修改游戏配置。
2. [V18](../../Source/Rider02V18.zip) 只调皮肤，保留 17 号纹理。粗糙度从 1.115 调至 1.086，调整肤色、眼下和唇部。V19 将雀斑强度由 0.235 收至 0.195，密度由 0.49 收至 0.42。
3. 在 [V20](../../Source/Rider02V20.zip) 副本上经 Epic 服务下载 MetaHuman 原生纹理，保存为 [V21](../../Source/Rider02V21.zip)。两版体型、面部控制点、相机、光照和皮肤参数一致。面部底色、法线及凹隙从 1024² 升为 4096²，身体纹理为 2048²。V21 初次加载时材质还显示 32² 的占位纹理，改在三帧预热后读取，[重载报告](../../../../../Saved/Reports/Assets/Rider02/20261213-Rebuild/V21/Neutral/report.json)中三项均为 4096²。没有执行自动绑定。

[同脸型 1K 与 4K 局部原像素对照](SkinComparison.png) · [V20 读数](../../../../../Saved/Reports/Assets/Rider02/20261213-Rebuild/V20/Face/skin.json) · [V21 读数](../../../../../Saved/Reports/Assets/Rider02/20261213-Rebuild/V21/Face/skin.json)

| 局部对比度 | 额头 | 画面左颊 | 画面右颊 | 鼻梁 |
| --- | ---: | ---: | ---: | ---: |
| 柔光 V20 | 1.594 | 1.465 | 1.258 | 1.839 |
| 柔光 V21 | 1.566 | 1.600 | 1.261 | 1.819 |
| 原灯光 V20 | 1.413 | 1.268 | 1.765 | 1.719 |
| 原灯光 V21 | 1.364 | 1.323 | 1.900 | 1.714 |

按 [V17 检查方法](V17/SkinReview.md)计算。柔光左颊提升约 9%，右颊差别很小，额头和鼻梁略降。高清贴图不能恢复照片里无法辨别的个人毛孔。对比度还受光照、压缩和渲染噪声影响。

## 轮廓与人脸特征

从 V18 截图和 03 照片中取 MediaPipe 点位。以眼距 100 对齐，取三档裁切的中位偏差，建立 [47 个控制点目标](../../Source/v19_targets.json)。[V19](../../Source/Rider02V19.zip) 三次反馈修正后，UE 控制点到目标的均方根距离从 1.792 mm 降至 1.352 mm。该值只能衡量执行目标的程度。V20 按实测响应分别调整鼻底、唇线、颧部和虹膜。V21 只换纹理。V22 与 V23 都从 V21 分支。

| 版本 | 眉 | 眼 | 鼻 | 唇 | 下颌 | SFace 均值 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| V17 同批重拍 | 1.73 | 0.58 | 4.38 | 2.74 | 4.20 | −0.0073 |
| V19 | 2.03 | 0.61 | 4.26 | 2.61 | 4.89 | −0.0135 |
| V20 | 1.89 | 0.54 | 4.37 | 2.44 | 4.79 | −0.0018 |
| V21 | 1.87 | 0.55 | 4.33 | 2.38 | 5.04 | −0.0055 |
| [V22](../../Source/Rider02V22.zip) | 1.83 | 0.54 | 5.57 | 3.93 | 5.52 | 0.0045 |
| [V23](V23/README.md) | 2.05 | 0.55 | 4.67 | 2.07 | 5.09 | 0.0009 |

前五列为正面二维区域关键点平均距离，越小越好。眼角参与对齐，眼周误差可能偏小。SFace 在 DirectML 上执行，四张真人照片两两互比均值 0.5642。跨域分数没有校准，不能换算成人像还原率。V22 下唇厚度降到 11.19，低于 03 的 12.38，眼睑与下颌位移分别为 1.212 和 4.586 mm，超过 1 和 4 mm 提示线。保留[该批数据](../../../../../Saved/Reports/Assets/Rider02/20261213-Rebuild/V22/Face/metrics.json)供回看。

## 复建

- 在同版独立评审工程恢复归档，保持 `Content/CharacterReview/Rider02VNN.uasset` 路径。已有同名资产由构建脚本直接读取。V21 可直接恢复；如需由 V20 重新申请源纹理，须先登录 Epic，再显式运行[纹理下载脚本](../../../../../Scripts/Assets/Characters/download_rider02_textures.py)。下载脚本拒绝覆盖已有 V21。后续静态评审不需要再次下载。
- 使用 [V13 的本机依赖](V13/FaceComparison.md#本机复跑)。[拟合脚本](../../../../../Scripts/Assets/Characters/fit_rider02_face.py)接受 V18 试拍目录和目标 JSON 输出路径。已保存目标供重放，避免每轮重复拟合。
- 按 [V5 启动方法](README.md#复跑)调用[构建脚本](../../../../../Scripts/Assets/Characters/build_rider02_metahuman.py)。设置 `RIDGE_SINGLE_REVIEW=1`、`RIDGE_HEAD_DRAFT=0`，分别以 `RIDGE_RIDER_VARIANT=v17` 和待测版本执行。每版分开运行 `RIDGE_RIDER_PHASE=studio` 和 `neutral`。为缺失的新版本生成源资产后，归档同名 uasset 到 Source 目录。
- 对每种灯光用[合并脚本](../../../../../Scripts/Validation/merge_rider02_reviews.py)依次传入基准、候选和新批次的 Studio 或 Neutral 目标目录。运行 Build-HeadReviewSheet.ps1，柔光另运行 Build-Rider02PortraitSheet.ps1。用 [人脸验证](../../../../../Scripts/Validation/compare_rider02_faces.py)参数 `--batch 新批次目录 --versions v17 v23 --out 新批次目录/Face`，用[皮肤测量](../../../../../Scripts/Validation/measure_rider02_skin.py)传入两套光照的正面图。[皮肤对照脚本](../../../../../Scripts/Validation/Build-Rider02SkinSheet.ps1)接受 V20 和 V21 批次根目录及输出 PNG 路径。
