#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "EngineUtils.h"
#include "ProceduralMeshComponent.h"
#include "Framework/RidgeGameMode.h"
#include "World/Terrain/WorldDefinition.h"
#include "World/Environment/ObjectDisplay.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPlainProfileTest,"RidgeRide.Profile.Geometry",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FPlainProfileTest::RunTest(const FString&)
{
    const auto& W=FRideWorld::Get();
    TestFalse(TEXT("No training facilities"),W.HasDrills() || !W.Stations.IsEmpty() || W.TimedLength!=0.);
    if (!TestEqual(TEXT("One grade"),W.Profile.Num(),2) ||
        !TestTrue(TEXT("Explicit spawn"),W.StartXY.IsSet())) return false;
    UWorld* World=GEngine->GameViewport->GetWorld();
    auto* Mode=World->GetAuthGameMode<ARidgeGameMode>();
    if (!TestNotNull(TEXT("Session"),Mode)) return false;
    TestEqual(TEXT("Live visual instances"),ObjectDisplay::Count(Mode->ObjectActors),W.Visuals.Num());
    for (const auto& Actor : Mode->ObjectActors)
        TestTrue(TEXT("Live visual"),Actor.IsValid() && !Actor->IsHidden());
    int32 Found=0;
    for (TActorIterator<AActor> It(World); It; ++It)
    {
        auto* Mesh=Cast<UProceduralMeshComponent>(It->GetRootComponent());
        if (!Mesh || Mesh->GetFName()!=FName(TEXT("OpenSlope"))) continue;
        ++Found;
        TestTrue(TEXT("No engine collision"),Mesh->GetCollisionEnabled()==ECollisionEnabled::NoCollision);
        TestEqual(TEXT("Only one strip"),Mesh->GetNumSections(),1);
        const auto* Section=Mesh->GetProcMeshSection(0);
        if (!TestNotNull(TEXT("Terrain strip"),Section)) return false;
        TestEqual(TEXT("Two triangles"),Section->ProcIndexBuffer.Num(),6);
        TestEqual(TEXT("Four corners"),Section->ProcVertexBuffer.Num(),4);
        for (const auto& Vertex : Section->ProcVertexBuffer)
        {
            const FVector P=Mesh->GetComponentTransform().TransformPosition(Vertex.Position);
            TestTrue(TEXT("Limits"),(P.X==W.MinX || P.X==W.EndX) && FMath::Abs(P.Y)==W.HalfWidth);
            TestTrue(TEXT("Support at corner"),FMath::Abs(P.Z-RideSurface::Support(P).Height)<.001);
        }
    }
    TestEqual(TEXT("Terrain count"),Found,1);
    const FVector P=RideSurface::Start(0.);
    const auto S=RideSurface::Support(P);
    TestTrue(TEXT("Start on grade"),FMath::Abs(P.Z-S.Height)<.001);
    AddInfo(FString::Printf(TEXT("Plane x=%.3f y=%.3f z=%.3f yaw=%.3f grade=%.6f surface=%s bodies=%d visuals=%d"),
        P.X,P.Y,P.Z,RideSurface::StartYaw(),S.Gradient.X,*RideSurface::Properties(P).Name.ToString(),
        W.Contacts.Bodies.Num(),W.Visuals.Num()));
    return true;
}
#endif
