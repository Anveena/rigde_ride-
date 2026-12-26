using UnrealBuildTool;
using System.IO;

public class RidgeRide : ModuleRules
{
    public RidgeRide(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateIncludePaths.Add(ModuleDirectory);
        PrivateDependencyModuleNames.Add("Protobuf");
        if (Target.Platform == UnrealTargetPlatform.Mac)
        {
            // Each generated Protobuf implementation needs its own translation unit.
            bUseUnity = false;
            PrivateDependencyModuleNames.Add("RHI");
            PublicFrameworks.Add("Metal");
        }
        PrivateIncludePaths.Add(Path.GetFullPath(Path.Combine(ModuleDirectory, "../../Intermediate/RidgeProtocol")));
        // BuildSettings V8 skips Tests/ in game targets. Keep automation in standalone development builds.
        if (Target.Type == TargetType.Game && Target.Configuration != UnrealTargetConfiguration.Shipping)
        {
            bForceIncludeTestsFolder = true;
        }
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "InputCore", "ApplicationCore" });
        PrivateDependencyModuleNames.AddRange(new[] { "Json", "Slate", "SlateCore", "ProceduralMeshComponent" });
    }
}
