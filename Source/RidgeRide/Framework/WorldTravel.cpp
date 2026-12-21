#include "WorldTravel.h"
#include "Async/Async.h"
#include "Debug/RideInputStream.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Launch/RidgeLaunch.h"
#include "Launch/RidgeScenes.h"
#include "Misc/CommandLine.h"
#include "Misc/PackageName.h"
#include "Player/Input/RidgeViewport.h"
#include "World/Terrain/MountainData.h"

namespace
{
    uint64 NewRideKey()
    {
        const FGuid Key=FGuid::NewGuid();
        const uint64 Value=(uint64(Key.A)<<32)|Key.B;
        return Value ? Value : 1;
    }
}

// Single local game, including both split-screen views. A reader may borrow
// this binding only within a frame. Staging never redirects active queries.
struct FResidentRide
{
    FRidgeLaunch Config;
    TOptional<MountainMap::FMap> Terrain;
    uint64 Instance=NewRideKey();

    static TSharedPtr<FResidentRide>& Active()
    {
        // The commandlet also needs the catalog, before its field has been baked.
        static TSharedPtr<FResidentRide> Binding=[]()
        {
            auto Start=MakeShared<FResidentRide>();
            auto C=FRidgeLaunch::Parse(FCommandLine::Get());
            if (C.Error.IsEmpty()) C.Error=FRideInputStream::Preflight(C);
            if (!C.Error.IsEmpty()) Start->Config.Error=MoveTemp(C.Error);
            else Start->Config=MoveTemp(C);
            return Start;
        }();
        return Binding;
    }
};

const FRidgeLaunch& FRidgeLaunch::Get()
{
    return FResidentRide::Active()->Config;
}

const MountainMap::FMap& MountainMap::Data()
{
    auto& Active=*FResidentRide::Active();
    if (!Active.Terrain)
    {
        FString Error;
        if (!Active.Terrain.Emplace().Prepare(Active.Config.World,Error))
        {
            Active.Terrain.Emplace();
            UE_LOG(LogTemp,Error,TEXT("%s"),*Error);
            FPlatformMisc::RequestExitWithStatus(false,3);
        }
    }
    return Active.Terrain.GetValue();
}

#if WITH_DEV_AUTOMATION_TESTS
TWeakPtr<FResidentRide> FRideTravel::ResidentForTest() const
{
    return FResidentRide::Active();
}
#endif

uint64 FRideTravel::WorldId()
{
    return FResidentRide::Active()->Instance;
}

uint64 FRideTravel::Begin(bool Menu)
{
    check(IsInGameThread());
    if (bRecovering || Phase==ERideTravel::Traveling || Phase==ERideTravel::Starting || Phase==ERideTravel::Priming) return 0;
    Pending.Reset();
    Failure.Reset();
    bReturning=Menu;
    Phase=ERideTravel::Loading;
    return ++Serial;
}

uint64 FRideTravel::Load(const FRideDestination& Target)
{
    const uint64 Ticket=Begin(false);
    if (Ticket) Destination=Target;
    return Ticket;
}

uint64 FRideTravel::Rematch()
{
    if (!Round || Busy()) return 0;
    const auto& C=FRidgeLaunch::Get();
    return Load({C.Scene,C.ModeName,C.Spawn,{},Home.Players});
}

uint64 FRideTravel::ReturnToMenu()
{
    return Begin(true);
}

bool FRideTravel::Cancel(uint64 Ticket)
{
    if (bRecovering || !Ticket || Ticket!=Serial || (Phase!=ERideTravel::Loading && Phase!=ERideTravel::Prepared)) return false;
    Pending.Reset();
    Phase=ERideTravel::Cancelled;
    return true;
}

bool FRideTravel::Complete(uint64 Ticket)
{
    if (Ticket!=Serial || Phase!=ERideTravel::Loading || !Pending) return false;
    if (!Pending->Config.Error.IsEmpty())
    {
        bRecovering=false;
        Failure=Pending->Config.Error;
        Pending.Reset();
        Phase=ERideTravel::Failed;
        UE_LOG(LogTemp,Display,TEXT("RideTravel rejected %llu %s"),Ticket,*Failure);
        return false;
    }
    Phase=ERideTravel::Prepared;
    return true;
}

void FRideTravel::Pump(URidgeViewport& View)
{
    if (Phase==ERideTravel::Loading && !Pending)
    {
        Pending=MakeShared<FResidentRide>();
        auto& C=Pending->Config;
        // Copy process preferences only. No playback cursor, lab parameters,
        // spawn override or input queue belongs to the next round.
        C.Fps=Preferences.Fps;
        C.Hud=Preferences.Hud;
        C.Debug=Preferences.Debug;
        C.DebugPage=Preferences.DebugPage;
        C.Record=Preferences.Record;
        C.ExplicitQuick=true;
        C.MenuOnly=bReturning;
        if (bReturning)
        {
            C.Map=TEXT("/Engine/Maps/Entry");
            Pending->Instance=0;
        }
        else if (Destination.Scene.IsEmpty() || Destination.Players<1 || Destination.Players>2)
            C.Error=TEXT("Invalid scene or player count");
        else
        {
            C.Scene=Destination.Scene;
            C.Spawn=Destination.Spawn;
            C.Quick=Destination.Players;
#if WITH_DEV_AUTOMATION_TESTS
            if (!FixtureDirectory.IsEmpty())
                RidgeScenes::ResolveCatalog(C,Destination.Variant,FixtureDirectory);
            else
#endif
                RidgeScenes::Resolve(C,TEXT(""),Destination.Variant);
            if (C.Error.IsEmpty()) C.SetMode(Destination.Mode.IsEmpty() ? C.ModeName : Destination.Mode);
        }
        if (C.Error.IsEmpty() && !FPackageName::DoesPackageExist(C.Map))
            C.Error=TEXT("Missing level ")+C.Map;
        if (C.Error.IsEmpty()) Pending->Terrain.Emplace().Prepare(C.World,C.Error);

        // Only a ticket crosses the dispatch boundary. Cancellation immediately
        // frees all staged buffers, even if the notification is still queued.
        AsyncTask(ENamedThreads::GameThread,[Weak=TWeakObjectPtr<URidgeViewport>(&View),Ticket=Serial]()
        {
            if (Weak.IsValid()) Weak->Travel.Complete(Ticket);
        });
        return;
    }
    if (Phase!=ERideTravel::Prepared) return;
    Phase=ERideTravel::Traveling;
    View.CloseFrontEnd();
    View.PrimeTravelAssets(Pending->Instance, bReturning ? 0 : Pending->Config.Quick,
        Pending->Config.World.Partition.IsValid());
    auto* Game=View.GetGameInstance();
    if (Pending->Config.Quick<2 && Game->GetLocalPlayers().Num()>1)
        Game->RemoveLocalPlayer(Game->GetLocalPlayers()[1]);
    UGameplayStatics::OpenLevel(View.GetWorld(),FName(*Pending->Config.Map),true);
}

void FRideTravel::Install(UWorld& World)
{
    // InitGame runs after old-world EndPlay and before any RestartPlayer.
    if (Phase!=ERideTravel::Traveling)
    {
        const auto& C=FRidgeLaunch::Get();
        Preferences={C.DebugPage,C.Fps,C.Hud,C.Debug,C.Record};
        Home={C.Scene,C.ModeName,C.Spawn,{},FMath::Max(C.Quick,1)};
        return;
    }
    if (World.GetOutermost()->GetName()!=Pending->Config.Map)
    {
        Failure=TEXT("Unexpected travel destination");
        Pending=MakeShared<FResidentRide>();
        Pending->Config.MenuOnly=true;
        Pending->Instance=0;
    }
    Round=0;
    bRecovering=false;
    RideSurface::ResetSupportCursor();
    FResidentRide::Active()=MoveTemp(Pending);
    Phase=ERideTravel::Starting;
}

void FRideTravel::Started()
{
    Round=NewRideKey();
    Phase=ERideTravel::Playing;
    UE_LOG(LogTemp,Display,TEXT("RideSession pid=%u world=%llu round=%llu scene=%s"),
        FPlatformProcess::GetCurrentProcessId(),WorldId(),Round,*FRidgeLaunch::Get().Scene);
}

void FRideTravel::Recover(const FString& Reason)
{
    // Preserve the original ticket until the menu is usable again. A
    // partially constructed level cannot be the target of cancellation.
    check(Phase==ERideTravel::Starting);
    bReturning=bRecovering=true;
    Phase=ERideTravel::Loading;
    Failure=Reason;
}

void FRideTravel::Shutdown()
{
    ++Serial;
    Phase=ERideTravel::Idle;
    bRecovering=false;
    Round=0;
    Pending.Reset();
}
