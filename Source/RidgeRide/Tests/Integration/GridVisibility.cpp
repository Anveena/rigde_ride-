#include "GridVisibility.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Components/StaticMeshComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Player/Input/RidgeViewport.h"
#include "SceneView.h"
#include "Slate/SceneViewport.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"
#include "World/Collision/WorldQuery.h"

void FGridVisibility::Sample(URidgeViewport& View,TConstArrayView<TWeakObjectPtr<ARidgeBike>> Riders,
    uint64 Race,uint64 Step)
{
    const double Seconds=FPlatformTime::Seconds()-GStartTime;
    const auto& Players=View.GetGameInstance()->GetLocalPlayers();
    const uint64 Frame=GFrameCounter;
    const uint64 World=FRideTravel::WorldId();
    const auto Size=View.Viewport ? View.Viewport->GetSizeXY() : FIntPoint::ZeroValue;
    if (!RecordedSettings && View.Viewport)
    {
        RecordedSettings=true;
        UE_LOG(LogTemp,Display,TEXT("GridSetting engine.windowMode=%d"),int32(View.Viewport->GetWindowMode()));
        for (const TCHAR* Key : {TEXT("sg.ResolutionQuality"),TEXT("sg.ViewDistanceQuality"),TEXT("sg.AntiAliasingQuality"),
            TEXT("sg.ShadowQuality"),TEXT("sg.GlobalIlluminationQuality"),TEXT("sg.ReflectionQuality"),
            TEXT("sg.PostProcessQuality"),TEXT("sg.TextureQuality"),TEXT("sg.EffectsQuality"),TEXT("sg.FoliageQuality"),
            TEXT("sg.ShadingQuality"),TEXT("sg.LandscapeQuality"),TEXT("r.ScreenPercentage"),
            TEXT("r.SecondaryScreenPercentage.GameViewport"),TEXT("r.DynamicRes.OperationMode"),TEXT("r.TemporalAA.Upsampling"),
            TEXT("r.AntiAliasingMethod"),TEXT("r.VSync"),TEXT("t.MaxFPS"),TEXT("r.Shadow.MaxResolution"),
            TEXT("r.Shadow.MaxCSMResolution"),TEXT("r.ShadowQuality"),TEXT("r.Shadow.CSM.MaxCascades"),
            TEXT("r.NGX.DLSS.Enable"),TEXT("r.Streamline.DLSSG.Enable"),TEXT("r.FidelityFX.FSR3.Enabled")})
            if (const auto* C=IConsoleManager::Get().FindConsoleVariable(Key))
                UE_LOG(LogTemp,Display,TEXT("GridSetting %s=%.6f"),Key,double(C->GetFloat()));
    }
    int32 Errors=0,Proxies=0,Left=0,Right=0,Both=0;
    if ((Players.Num()!=1 && Players.Num()!=2) || Players.Num()!=View.GetWorld()->GetNumPlayerControllers() ||
        (Players.Num()==2 && View.GetCurrentSplitscreenConfiguration()!=ESplitScreenType::TwoPlayer_Vertical))
        ++Errors;

    FSceneViewProjectionData Projection[2];
    FMatrix Matrix[2];
    const int32 Count=FMath::Min(2,Players.Num());
    for (int32 I=0;I<Count;++I)
    {
        if (!View.Viewport || !Players[I] || !Players[I]->GetProjectionData(View.Viewport,Projection[I]) ||
            !Projection[I].IsValidViewRectangle()) ++Errors;
        Matrix[I]=Projection[I].ComputeViewProjectionMatrix();
    }

    auto Query=RideQuery::FQuery::Current();
    Query.Speculative=true;
    for (const auto& Weak : Riders)
    {
        ARidgeBike* Bike=Weak.Get();
        if (!Bike || Bike->GetWorld()!=View.GetWorld()) { ++Errors; continue; }
        const auto& Id=Bike->GetSimulation().GetIdentity();
        const auto& State=Bike->GetBikeState();
        auto Part=[&](FName Name)
        {
            return Cast<UStaticMeshComponent>(Bike->GetDefaultSubobjectByName(Name));
        };
        auto Ready=[](const UStaticMeshComponent* P)
        {
            return P && P->IsVisible() && !P->bHiddenInGame && P->IsRegistered() &&
                P->GetSceneProxy() && P->Bounds.SphereRadius>0.;
        };
        const auto* Head=Part(TEXT("Helmet"));
        const auto* Gear=Part(State.SnowRig() ? TEXT("Snow0") : TEXT("RearWheel"));
        const auto* Stowed=Part(State.SnowRig() ? TEXT("RearWheel") : TEXT("Snow0"));
        const bool Proxy=!Bike->IsHidden() && Ready(Head) && Ready(Gear) && Stowed && !Stowed->IsVisible();
        Proxies+=int32(Proxy);
        // UE stores on-screen time per component across all views. Intersect
        // that evidence with each local rectangle and two world sight lines.
        // This measures readable proxies, not a per-pixel occlusion buffer.
        const double Last=Proxy ? FMath::Min(Head->GetLastRenderTimeOnScreen(),Gear->GetLastRenderTimeOnScreen()) : 0.;
        const bool Recent=Last>0. && View.GetWorld()->GetTimeSeconds()-Last<=.25;
        bool Seen[2]={};
        for (int32 I=0;I<Count;++I)
        {
            const auto& Rect=Projection[I].GetConstrainedViewRect();
            auto Project=[&](const FVector& Point,FVector2D& Pixel)
            {
                return FSceneView::ProjectWorldToScreen(Point,Rect,Matrix[I],Pixel) &&
                    Pixel.X>=Rect.Min.X && Pixel.X<Rect.Max.X && Pixel.Y>=Rect.Min.Y && Pixel.Y<Rect.Max.Y;
            };
            FVector2D A(-1.,-1.),B(-1.,-1.);
            const bool InView=Proxy && Project(Head->GetComponentLocation(),A) && Project(Gear->GetComponentLocation(),B);
            const double Height=InView ? FMath::Abs(A.Y-B.Y) : 0.;
            int32 Clear=-1;
            if (InView && Height>=12.)
            {
                const auto Top=Query.Occlusion(Projection[I].ViewOrigin,Head->GetComponentLocation());
                const auto Bottom=Query.Occlusion(Projection[I].ViewOrigin,Gear->GetComponentLocation());
                if (Top.Status==RideQuery::EStatus::Ready && Bottom.Status==RideQuery::EStatus::Ready)
                    Clear=int32(Top.Hits.IsEmpty() && Bottom.Hits.IsEmpty());
            }
            Seen[I]=Recent && Clear==1;
            Views.Appendf(TEXT("%llu,%llu,%llu,%d,%u,%llu,%u,%d,%llu,%d,%d,%d,%.9f,%d,%d,%.9f,%.9f,%.9f,%.9f,%d,%d,%d,%d\n"),
                Race,Step,Frame,I+1,Id.Seat,Id.Player,Id.Generation,int32(State.Rig),State.SwapStep,
                int32(Proxy),int32(Recent),int32(InView),Height,Clear,int32(Seen[I]),A.X,A.Y,B.X,B.Y,
                Rect.Min.X,Rect.Max.X,Rect.Min.Y,Rect.Max.Y);
        }
        Left+=int32(Seen[0]);
        Right+=int32(Seen[1]);
        Both+=int32(Seen[0] && Seen[1]);
    }

    // Recount current requests independently of the pool's own reference
    // counters. A shared root must resolve to the same UObject for every user.
    int32 Slots=0,Roots=0,Users=0,Shared=0,Reads=0,Loaded=0,Denied=0;
    int64 Cpu=0,Gpu=0;
    const auto* Pool=View.Assets.Get();
    if (!Pool || Pool->Epoch()!=World) ++Errors;
    else
    {
        Slots=Pool->Slots.Num();
        Roots=Pool->Count();
        Reads=Pool->Reads;
        TMap<FString,int32> Requested;
        for (const auto& Entry : Pool->Slots)
        {
            const auto& Slot=Entry.Value;
            const auto Ticket=Slot.Ticket;
            if (Ticket.Seat!=Entry.Key || Ticket.World!=World || !Ticket.Generation) ++Errors;
            if (Slot.Denied) { ++Denied; continue; }
            for (const auto& Need : Slot.Request.Needs)
            {
                ++Requested.FindOrAdd(Need.Path);
                const auto* Asset=Pool->Assets.Find(Need.Path);
                if (!Asset || (Asset->Loaded && Pool->Get(Ticket,Need.Path)!=Asset->Object.Get())) ++Errors;
            }
        }
        for (const auto& Entry : Pool->Assets)
        {
            const auto& Asset=Entry.Value;
            if (Asset.Failed || Asset.Users<1 || Asset.Users!=Requested.FindRef(Entry.Key) ||
                (Asset.Loaded && (!Asset.Object.IsValid() || Asset.Object->GetPathName()!=Entry.Key))) ++Errors;
            Loaded+=int32(Asset.Loaded);
            Users+=Asset.Users;
            Shared+=int32(Asset.Users>1);
            Cpu+=Asset.Cost.Cpu;
            Gpu+=Asset.Cost.Gpu;
        }
        if (Roots!=Requested.Num() || Pool->Free.Cpu<0 || Pool->Free.Gpu<0) ++Errors;
    }
    const auto Memory=FPlatformMemory::GetStats();
    uint64 Budget=0;
    const uint64 Video=RideVideoMemory(Budget);
    Resources.Appendf(TEXT("%llu,%llu,%llu,%.9f,%llu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%lld,%lld,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%d,%d\n"),
        Race,Step,Frame,Seconds,World,Players.Num(),Riders.Num(),Proxies,Left,Right,Both,Left+Right-Both,
        Slots,Roots,Users,Shared,Reads,Loaded,Denied,Errors,Cpu,Gpu,uint64(Memory.UsedPhysical),uint64(Memory.PeakUsedPhysical),
        uint64(Memory.UsedVirtual),uint64(Memory.PeakUsedVirtual),Video,Budget,
        uint64(FMath::Min(Memory.AvailablePhysical,Memory.AvailableVirtual)),Size.X,Size.Y);
}

bool FGridVisibility::Save(const FString& Directory) const
{
    constexpr auto Encoding=FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM;
    return FFileHelper::SaveStringToFile(Views,*(Directory/TEXT("views.csv")),Encoding) &&
        FFileHelper::SaveStringToFile(Resources,*(Directory/TEXT("resources.csv")),Encoding);
}
#endif
