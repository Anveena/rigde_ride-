# Rider02 · V5 与 V13 的正面特征验证

2026-12-12，本机 Windows，RTX 4090，静态造型专项。模型保持原样。按骑手和保真度 Skill 检查已归档的正面机位。结论为 **需返工**。V13 更接近照片，身份特征差距仍大。优先复核脸宽与眼距的比例，随后调闭嘴笑和鼻唇位置。避免直接将下列二维比例写成三维缩放量。

[轮廓及误差图](FaceComparison.png) · [逐图数值和校验值](FaceMetrics.json) · [同机位原图与参考](../../../../../../Saved/Reports/Assets/Rider02MetaHuman/20261212-v13/Studio/portraits.png) · [参考照片登记](../../../../../../Research/Characters/Bikes/Jackson%20Goldstone/README.md)

## 整体特征

使用 [OpenCV 人脸检测及识别流程](https://docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html)。YuNet 检测，SFace 五点对齐至 112 × 112，特征向量归一化后取点积。每个版本用 Studio 柔光和 Neutral 原灯光各一张正面 3840 × 2160。四张参照同权。01、04、06 有帽子或明显笑容，03 无帽、闭嘴微笑。排除远景 02 与墨镜侧面 05。

| 版本与灯光 | 01 | 03 | 04 | 06 |
| --- | ---: | ---: | ---: | ---: |
| V5 柔光 | −0.049 | −0.093 | −0.092 | −0.078 |
| V13 柔光 | −0.045 | −0.024 | −0.060 | −0.027 |
| V5 原灯光 | −0.060 | −0.085 | −0.104 | −0.078 |
| V13 原灯光 | −0.035 | −0.019 | −0.050 | −0.040 |

V5 均值 −0.0800，V13 均值 −0.0376。四张照片六次两两比较的均值为 0.5642，范围 0.4727 至 0.6744。V13 两种灯光之间为 0.9422。将模型截图按 03 的检测框宽度约 119 像素等比缩小，再独立检测和对齐，V5 与 V13 的均值为 −0.0835 和 −0.0345。单独复测 [V12 批次](../../../../../../Saved/Reports/Assets/Rider02MetaHuman/20261212-face/CheckV12/metrics.json) 得到 V5 为 −0.0855，V12 为 −0.0691。重复拍摄基线存在波动，个别配对的微小差值不宜单独解读。

余弦越大表示该模型提取的特征方向越接近。未用真实照片与 UE 渲染的配对集校准，不换算成相似百分比或身份概率。四张照片来自同一个人，八组比较共享素材。不能据此判断皮肤反光、表情自然度或真实身份。

## 可调整的比例

用 [MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python) 估计 478 个点，仅取二维投影。左右眼各以内外眼角中点定位，两眼中心间距统一为 100。校正平移、画面内旋转与等比缩放。以检测框长边的 1.4、1.6、1.8 倍裁切并重测。误差图按对应点欧氏距离求均值，眼角已参与对齐，眼周误差会偏小。数值文件各统计数组依次为均值、最小值、最大值。裁切变化范围不代表统计置信区间。

| 测量 | 03 主参考 | V5 | V13 | V13 缩小后 |
| --- | ---: | ---: | ---: | ---: |
| 颊宽 | 242.21 | 224.46 | 226.88 | 226.71 |
| 下颌宽 | 195.41 | 179.70 | 182.48 | 181.80 |
| 眼线至下巴 | 187.32 | 189.94 | 187.98 | 187.34 |
| 眼线至鼻底 | 70.58 | 75.86 | 74.22 | 73.93 |
| 眼线至唇缝中点 | 104.45 | 111.39 | 107.72 | 107.21 |
| 嘴角相对唇缝的抬高量 | 2.49 | 8.22 | 6.70 | 6.39 |
| 下唇厚度 | 12.38 | 15.46 | 14.58 | 14.46 |

- 四张照片颊宽均值分别落在 232.99 至 247.86 之间，下颌宽为 189.65 至 202.58。V13 两项都低于下界。先验证眼距、镜头和面部横向比例，保留下巴高度。轮廓偏窄不能直接推出颧骨需要前移。
- 仅按 03 的闭嘴笑，V13 鼻底和唇缝中点偏低，嘴角相对抬得多，下唇仍偏厚。露齿笑会改变口宽、颊宽和眼睑开合。照片焦距、俯仰和表情不统一，鼻孔朝向及深度仍需侧面证据。

## 本机复跑

[验证脚本](../../../../../../Scripts/Validation/compare_rider02_faces.py) 仅本地读取，未保存特征向量或完整人脸点集。输入为已登记的照片、两版压缩源资产及各批次的 UE 报告与截图。脚本检查照片、权重和归档哈希并记录 PNG 哈希。SFace 在 [ONNX Runtime DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) 设备 0 上运行，性能记录有 12 次 DirectML 计算事件。原尺寸输入还通过 OpenCV CPU 计算复核，余弦均超过 0.999。MediaPipe 运行在 CPU。

本次使用 Python 3.13、opencv-contrib-python 5.1.0.95、onnxruntime-directml 1.24.4、mediapipe 0.10.35、numpy 2.3.5、matplotlib 3.11.2。依赖与权重仅保存在 Saved 临时目录。清理后需按脚本的 SHA-256 恢复 [yunet.onnx](https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx)、[sface.onnx](https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx)、[landmarker.task](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task) 到 FaceQA/Models，下列命令使用本机 Python 解释器路径变量 $Python。

```powershell
$env:PYTHONPATH = "$PWD/Saved/Work/Assets/Characters/Rider02Study/FaceQA/Lib"
& $Python Scripts/Validation/compare_rider02_faces.py
```

下一轮把新旧两版置于同一批次目录下的 Studio 和 Neutral 子目录，分别提供两套光照的 report.json 与正面图，传入 `--batch`、`--versions` 和独立的 `--out` 目录，避免覆盖本次结果。
