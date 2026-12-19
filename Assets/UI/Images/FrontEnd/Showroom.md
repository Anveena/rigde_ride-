# 赛前展示室

窗景使用同目录的 `T_AlpineWindow.png`。镜头运动时，窗景和边框共用后墙坐标。地面、墙面和光源随预览场景创建，由 `Source/RidgeRide/UI/Selection/RidgeShowroom.cpp` 布置。

## 刷新卡片

1. 构建包含雪具的 Win64 Development 试玩包，在包里运行 `-ExecCmds="Automation RunTests RidgeTools.RenderCards" -TestExit="Automation Test Queue Empty"`。检查日志中所有卡片渲染成功。
2. 将包内 `RidgeRide/Saved/SelectionAtlases/T_LoadoutCards.png` 核对后复制到本目录。图集按骑手、自行车、单板、双板排序。每格 320 × 180，8 列 9 行，索引由 `FRidgeSelection::CardSlot` 提供。
3. 用 UnrealEditor-Cmd 的 PythonScript 命令运行 `Scripts/Import/import_selection_atlases.py`，加 `-CardsOnly` 只导入卡片。重新打包验证。

## 重建材质

先确认 UE 已导入窗景纹理。用 UnrealEditor-Cmd 加 `-AllowCommandletRendering -RenderOffscreen -run=pythonscript -script=Scripts/Import/build_showroom.py`，脚本路径按项目根目录解析为绝对路径。重建的地面和墙面材质放在 `/Game/RidgeRide/UI/Selection/Turntables`。在试玩包运行 `RidgeBikes.Selection` 并传入 `-BikeScreenshots`，检查正面、侧面和背面的实机截图。
