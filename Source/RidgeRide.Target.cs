using UnrealBuildTool;

public class RidgeRideTarget : TargetRules
{
    public RidgeRideTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Game;
        DefaultBuildSettings = BuildSettingsVersion.V8;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_9;
        ExtraModuleNames.Add("RidgeRide");
    }
}
