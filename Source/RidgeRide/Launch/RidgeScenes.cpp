#include "RidgeScenes.h"
#include "Debug/RideBaseline.h"
#include "RidgeLaunch.h"
#include "World/Protocol/RuntimeMessages.h"
#include "Misc/Parse.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"

namespace
{
    FString MapDirectory()
    {
#if WITH_EDITOR
        FString Stage;
        if (IsRunningCommandlet() && FParse::Value(FCommandLine::Get(),TEXT("RidgeBakeDir="),Stage)) return Stage;
#endif
        return FPaths::ProjectDir() / (FPlatformProperties::RequiresCookedData()
            ? TEXT("Maps") : TEXT("Saved/Maps/UnifiedPB"));
    }

    bool LoadScene(const WorldMessages::FCatalog& Catalog,const FString& Folder,WorldMessages::FScene& Entry,FString& Error)
    {
        if (!Catalog.ReadWorld(Folder,Entry,Error)) return false;
#if WITH_DEV_AUTOMATION_TESTS && UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
        // An isolated diagnostic fixture may populate an empty scene only.
        if (!Entry.Objects)
        {
            if (const auto Trial=RideBaseline::ReadTrial(Entry.World); Trial.IsSet() && !Trial.GetValue())
            {
                Error=TEXT("ObjectTrial fixture");
                return false;
            }
        }
#endif
        return true;
    }

    bool ResolveStudy(FRidgeLaunch& Config, const TCHAR* Line)
    {
        FString Mesh;
        const bool Requested=FParse::Value(Line,TEXT("RidgeMeshRide="),Mesh);
        if (!Requested && !FCString::Stristr(Line,TEXT("RidgeMeshSolids=")) &&
            !FCString::Stristr(Line,TEXT("RidgeStudyKit=")) && !FCString::Stristr(Line,TEXT("RidgeMeshStartCm="))) return false;
#if WITH_EDITOR
        if (Requested && !Mesh.IsEmpty() && Config.Scene.IsEmpty() && Config.At(TEXT("Start")))
        {
            Config.World.Mesh=Mesh;
            FParse::Value(Line,TEXT("RidgeMeshSolids="),Config.World.Solids);
            FParse::Value(Line,TEXT("RidgeStudyKit="),Config.StudyKit);
            FParse::Value(Line,TEXT("RidgeMeshStartCm="),Config.World.AheadCm);
            Config.Scene=TEXT("LocalStudy");
            Config.ModeName=TEXT("free");
            Config.DirectSession=Config.World.Route=true;
            return true;
        }
#endif
        Config.Error=TEXT("Mesh study requires an isolated editor session");
        return true;
    }
}

void RidgeScenes::Resolve(FRidgeLaunch& Config, const TCHAR* Line, const FString& Variant)
{
    if (!Variant.IsEmpty() && Config.Scene.IsEmpty())
    {
        Config.Error=TEXT("--variant requires --scene");
        return;
    }
    FString Ignored;
    if (FParse::Value(Line,TEXT("RidgeMountain="),Ignored) || FParse::Value(Line,TEXT("RidgeTrails="),Ignored) ||
        FParse::Param(Line,TEXT("RidgeLab")) || FParse::Value(Line,TEXT("-map="),Ignored))
    {
        Config.Error=TEXT("Use --scene instead of a map override");
        return;
    }
    if (ResolveStudy(Config,Line)) return;
    ResolveCatalog(Config,Variant,MapDirectory());
}

void RidgeScenes::ResolveCatalog(FRidgeLaunch& Config,const FString& Variant,const FString& Folder)
{
    RIDGE_PHASE(Convert);
    WorldMessages::FCatalog Catalog;
    bool Baking=false;
#if WITH_EDITOR
    FString Stage;
    Baking=IsRunningCommandlet() && FParse::Value(FCommandLine::Get(),TEXT("RidgeBakeDir="),Stage);
#endif
    if (!Catalog.Load(Folder,Baking,Config.Error))
    {
        Config.Error=TEXT("Invalid world definition ")+Config.Scene+TEXT(" ")+Config.Error;
        return;
    }
    if (Config.Scene.IsEmpty()) Config.Scene=Catalog.Default;
    for (auto& Entry : Catalog.Scenes)
    {
        if (Entry.Id!=Config.Scene) continue;
        if (!Variant.IsEmpty() && Variant!=Entry.Variant) break;
        Config.Scene=Entry.Id;
        Config.Map=Entry.Level;
        Config.ModeName=Entry.Mode;
        if (LoadScene(Catalog,Folder,Entry,Config.Error))
        {
            Config.World=MoveTemp(Entry.World);
            if (Config.At(TEXT("Start"))) return;
            for (const auto& Point : Entry.Spawns)
            {
                if (!Config.At(*Point.Name)) continue;
                Config.Spawn=Point.Name;
                if (Point.Guide!=INDEX_NONE) Config.World.GuideIndex=Point.Guide;
                else
                {
                    Config.World.StartXY=Point.XY;
                    Config.World.StartHeading=Point.Yaw;
                }
                return;
            }
            Config.Error=TEXT("Invalid spawn for scene");
            return;
        }
        Config.Error=TEXT("Invalid world definition ")+Config.Scene+TEXT(" ")+Config.Error;
        return;
    }
    Config.Error=TEXT("Unknown scene or variant ")+Config.Scene+TEXT(" ")+Variant;
}

bool RidgeScenes::LogCatalog()
{
    WorldMessages::FCatalog Catalog;
    FString Error;
    if (!Catalog.Load(MapDirectory(),false,Error))
    {
        UE_LOG(LogTemp,Error,TEXT("RidgeLaunch: %s"),*Error);
        return false;
    }
    UE_LOG(LogTemp,Display,TEXT("Maps/Scenes.pb default=%s"),*Catalog.Default);
    for (const auto& Entry : Catalog.Scenes)
    {
        TArray<FString> Points{TEXT("Start")};
        for (const auto& Point : Entry.Spawns) Points.Add(Point.Name);
        UE_LOG(LogTemp,Display,TEXT("Scene %s variant=%s spawn=%s"),*Entry.Id,*Entry.Variant,*FString::Join(Points,TEXT("|")));
    }
    return true;
}

const FRideWorld& FRideWorld::Get()
{
    return FRidgeLaunch::Get().World;
}
