using UnrealBuildTool;

public class RidgeRideEditorTarget : TargetRules
{
    public RidgeRideEditorTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.V8;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_9;
        ExtraModuleNames.Add("RidgeRide");
    }
}
