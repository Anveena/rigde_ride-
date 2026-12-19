# Bruni 真人感头部试作

## 第三轮

把额部形体和发型分开比较。相对 V2，额头中央的采样点向后收了约 1.35 毫米，眉间区域平均向后收了约 0.91 毫米。鼻尖和口周的采样点无位移，眼睑区域最大位移约 0.08 毫米。斜侧实拍的帽檐遮住部分额头，因此这轮不能从照片取得额头的真实深度。

比较原发型、长侧刘海和较贴头的短侧分。选用短侧分作为下一轮基准。长侧刘海盖住一部分发际线，短侧分保留额头和眉形供后续对照。评审图仍使用临时短袖，肩部可见局部穿插，留在正式赛服的验收记录中。

[前后七视角对照](V3/Comparison.png) · [新版正面](V3/Bruni-Front.png) · [新版右侧](V3/Bruni-RightProfile.png) · [新版右斜侧](V3/Bruni-RightQuarter.png)

最终对照跑了 14 张 2160 × 2160 截图。网格和位移检查无提示，画面检查未发现近黑帧或头顶触边。动作与 4K 选人界面另行验收。 [网格和位移记录](V3/report.json) · [截图检查](V3/image-checks.json) · [验收与复跑说明](../../../../../.agents/skills/ridge-rider-model-qa/SKILL.md#角色模型验收)

可编辑候选为[独立评审工程](../../../../../Saved/CharacterQuality/CharacterQuality.uproject)中的 `/Game/CharacterReview/BruniHeadStudyV3Casual`。

## 第二轮

在已配准的头模上调整鼻梁和面颊的 5 个控制点。发色和眉色改为更接近参考照的深棕，压低发丝高光。保留第一轮的机位，另加一个与 100% 参考照方向接近的右斜侧机位。四张图均以 2160 × 2160 实时渲染。

[正面](V2/Bruni-Front.png) · [斜侧](V2/Bruni-Quarter.png) · [侧面](V2/Bruni-Profile.png) · [参考方向](V2/Bruni-ReferenceSide.png) · [100% 侧脸参考](../../../../../Research/Characters/Bikes/Loïc%20Bruni/04-100-percent-profile.webp)

在[独立 UE 评审工程](../../../../../Saved/CharacterQuality/CharacterQuality.uproject)中打开 `/Game/CharacterReview/BruniHeadStudyV2` 可旋转查看。正式选人资产还需完成面部高分辨率源贴图、角色绑定和赛服适配。

## 第一轮

三张 2160 × 2160 的图由 UE 5.9 编辑器中的同一 MetaHuman 预览模型生成。用 UCI 正面照和原始底模的正面渲染做本地轮廓配准，保留自然鼻梁、眼睑、嘴唇、耳朵和发丝。正面匹配得到 180 个轮廓对应点，改动了 64 个可编辑控制点。

- [正面](Bruni-Front.png)
- [斜侧](Bruni-Quarter.png)
- [侧面](Bruni-Profile.png)
- [正面参考](../../../../../Research/Characters/Bikes/Loïc%20Bruni/03-uci-headshot.png)
- [独立 UE 评审工程](../../../../../Saved/CharacterQuality/CharacterQuality.uproject)

评审资产位于独立工程的 `/Game/CharacterReview/BruniHeadStudy`。侧面取底模深度和正面约束，短袖是用于看头颈衔接的临时试穿件。此处使用本机 MetaHuman 预览材质。正式选人资产还需完成面部高分辨率源贴图、角色绑定和赛服适配。
