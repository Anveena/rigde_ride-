#include "RideTraceIdentity.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Framework/RidgeGameMode.h"
#include "HAL/FileManager.h"
#include "Hash/Blake3.h"
#include "Launch/RidgeLaunch.h"
#include "Loadout/RidgeCatalog.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Player/Input/RidgeViewport.h"
#include "Serialization/JsonSerializer.h"
#include "Simulation/Bike/BikeSimulation.h"

namespace
{
    FString TraceManifestHash(const FString& Path, bool Build)
    {
        TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*Path));
        if (!Reader || Reader->TotalSize()<=0 || Reader->TotalSize()>4*1024*1024) return {};
        TArray<uint8> Bytes;
        Bytes.SetNumUninitialized(int32(Reader->TotalSize()));
        Reader->Serialize(Bytes.GetData(),Bytes.Num());
        if (Reader->IsError()) return {};
        if (Build)
        {
            FString Text,Version,Executable;
            FFileHelper::BufferToString(Text,Bytes.GetData(),Bytes.Num());
            TSharedPtr<FJsonObject> Info;
            const TSharedPtr<FJsonObject>* Files=nullptr;
            if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Info) || !Info ||
                !Info->TryGetStringField(TEXT("Version"),Version) || Version.IsEmpty() ||
                !Info->TryGetObjectField(TEXT("Files"),Files) || !Files || !*Files ||
#if PLATFORM_MAC
                // Signing the bundle changes its executable after BuildInfo is sealed.
                !Info->TryGetStringField(TEXT("PreSignExecutableSHA256"),Executable) ||
#else
                !(*Files)->TryGetStringField(TEXT("RidgeRide/Binaries/Win64/RidgeRide.exe"),Executable) ||
#endif
                Executable.Len()!=64) return {};
        }
        return LexToString(FBlake3::HashBuffer(Bytes.GetData(),Bytes.Num()));
    }
}

FRideTraceIdentity FRideTraceIdentity::Manifest()
{
    // BuildInfo binds the packaged executable and cooked assets. The actual
    // scene catalog binds the payload lengths and CRCs verified by ReadWorld,
    // including a data-only replacement in a private copy of this build.
    static const FRideTraceIdentity Loaded=[]()
    {
        FRideTraceIdentity Id;
        if (FPlatformProperties::RequiresCookedData())
        {
            Id.Build=TraceManifestHash(FPaths::RootDir()/TEXT("BuildInfo.json"),true);
            Id.Content=TraceManifestHash(FPaths::ProjectDir()/TEXT("Maps/Scenes.pb"),false);
        }
        if (Id.Build.IsEmpty()) UE_LOG(LogTemp,Error,TEXT("RidgeTrace missing or invalid package BuildInfo.json"));
        if (Id.Content.IsEmpty()) UE_LOG(LogTemp,Error,TEXT("RidgeTrace missing package Maps/Scenes.pb"));
        return Id;
    }();
    return Loaded;
}

FRideTraceIdentity FRideTraceIdentity::Get(const FBikeSimulation& Sim)
{
    FRideTraceIdentity Id=Manifest();
    const auto* Viewport=GEngine ? Cast<URidgeViewport>(GEngine->GameViewport.Get()) : nullptr;
    const auto* World=Viewport ? Viewport->GetWorld() : nullptr;
    const auto* Mode=World ? World->GetAuthGameMode<ARidgeGameMode>() : nullptr;
    if (!Mode)
    {
        UE_LOG(LogTemp,Error,TEXT("RidgeTrace cannot identify local seats"));
        return Id;
    }

    // Same-build scalar bits only. Never hash padding, pointers, name pool
    // indices, wall-clock origins, display settings or input device IDs.
    FBlake3 Hash;
    auto Add=[&](const auto&... Fields) { (Hash.Update(&Fields,sizeof(Fields)),...); };
    auto Label=[&](const FString& Value)
    {
        Add(Value.Len());
        Hash.Update(*Value,Value.Len()*sizeof(TCHAR));
    };
    auto Position=[&](const FVector& V) { Add(V.X,V.Y,V.Z); };
    const auto& Launch=FRidgeLaunch::Get();
    Label(RidgeCatalog::EquipmentVersion());
    Label(Launch.Scene);
    Label(Launch.Spawn);
    Add(Launch.Mode,Launch.StartGate,Mode->GetPracticeMode());
    const auto& Lab=Mode->GetLab();
    Add(Lab.Straight,Lab.Jump,Lab.GravityIndex,Lab.DragIndex,Lab.Level);
    const int32 Count=Viewport->IsDualRide() ? 2 : 1;
    Add(Count);
    for (int32 Seat=0;Seat<Count;++Seat)
    {
        const auto& Choice=Viewport->GetSelection(Seat);
        Label(GetRidgeChoice(true,Choice.Rider).ModelId);
        Label(GetBikeChoice(Choice.Bike).ModelId);
        Label(Choice.EquipmentChoice().ModelId);
    }
    const auto& S=Sim.GetState();
    Position(Sim.GetSpawnPosition());
    Position(S.Position);
    Add(S.Yaw,S.TravelYaw,S.Pitch,S.Speed,S.VerticalSpeed,S.bGrounded,S.bAtGate);
    Add(S.Rig,S.ReserveRig,S.ParkStation,S.bMixedCourse,S.bSnow,S.bGoofy);
    Add(S.CoastRate,S.bAlternateSignature,S.CombatTier,S.Meter,S.Energy,S.Stability);
    Position(S.Support.Front);
    Position(S.Support.Rear);
    Add(S.Support.FrontGap,S.Support.RearGap,S.Support.Height,S.Support.Pitch,S.Support.Roll);
    Id.Initial=LexToString(Hash.Finalize());
    return Id;
}
