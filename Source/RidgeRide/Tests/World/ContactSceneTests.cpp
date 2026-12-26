#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Misc/AutomationTest.h"
#include "World/Terrain/WorldDefinition.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Framework/RidgeGameMode.h"
#include "Engine/Engine.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "World/Environment/ObjectDisplay.h"
#include "World/Environment/ModelPlacement.h"
#include "Materials/MaterialInterface.h"
#include "Engine/StaticMesh.h"
#include "PrimitiveSceneProxy.h"
#include "UnrealClient.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FObjectQueryTest,"RidgeRide.Objects.Queries",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FObjectQueryTest::RunTest(const FString&)
{
    const auto& Scene=FRideWorld::Get().Contacts;
    TestEqual(TEXT("Independent bodies"),Scene.Bodies.Num(),30);
    const FVector Lower(17400.,0.,0.), Upper(17400.,0.,360.);
    TestEqual(TEXT("Clear beneath"),RideSurface::Support(Lower).Height,0.);
    TestEqual(TEXT("Deck"),RideSurface::Support(Upper).Height,360.);
    TestEqual(TEXT("No snap when jumping beneath"),RideSurface::Support(Lower+FVector(0,0,190)).Height,0.);
    TestEqual(TEXT("First landing layer"),RideSurface::Support(Upper+FVector(0,0,500)).Height,360.);
    TestEqual(TEXT("Bridge material"),RideSurface::Properties(Upper).Name,FName(TEXT("Wood")));
    TestEqual(TEXT("Underpass material"),RideSurface::Properties(Lower).Name,FName(TEXT("Natural")));
    const auto Hit=Scene.Sweep({1100.,1100.,50.},{3400.,1100.,50.},12.);
    TestTrue(TEXT("Thin barrier crossed in one step"),Hit.Body!=INDEX_NONE && Hit.Normal.X<-.99 &&
        FMath::Abs(Hit.Point.X-2184.5)<.01);
    TestEqual(TEXT("Jump over barrier"),Scene.Sweep({1100.,1100.,180.},{3400.,1100.,180.},12.).Body,INDEX_NONE);
    TestTrue(TEXT("Trunk blocks"),Scene.Sweep({1900.,-1100.,70.},{2500.,-1100.,70.},20.).Body!=INDEX_NONE);
    TestTrue(TEXT("Clear beside trunk"),Scene.Sweep({1900.,-1000.,70.},{2500.,-1000.,70.},20.).Body==INDEX_NONE);
    TestTrue(TEXT("Unequal shoulders"),RideSurface::Support({2200.,2200.,44.}).Height>
        RideSurface::Support({2200.,-2200.,0.}).Height+30.);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FObjectSimTest,"RidgeRide.Objects.Motion",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FObjectSimTest::RunTest(const FString&)
{
    auto Ride=[&](FVector At,double Yaw,double Speed,int32 Steps,ERideRig Rig=ERideRig::Bike)
    {
        FBikeSimulation Sim;
        Sim.Start(0.,At,Rig);
        Sim.ApplyStart(Rig,At,Yaw,Speed,0.);
        const FRideTuning Tuning;
        for (int32 I=1;I<=Steps;++I)
        {
            Sim.AdvanceTo(I*FBikeSimulation::Step,Tuning);
            if (Sim.GetState().IsDown() || Sim.GetState().SnowRecovery>0.) break;
        }
        const auto S=Sim.GetState();
        AddInfo(FString::Printf(TEXT("Motion from %s at %.1f -> %s speed %.1f contact %s crash %llu"),
            *At.ToString(),Speed,*S.Position.ToString(),S.Speed,*S.WorldHit.Part.ToString(),S.CrashStep));
        return S;
    };
    const auto Grass=Ride({1500,0,0},0.,1500.,100);
    const auto Clear=Ride({1500,550,0},0.,1500.,100);
    const double Ratio=Grass.Speed/Clear.Speed;
    TestTrue(TEXT("Grass union 7.65m, independent of overlapping patches"),Ratio>.75 && Ratio<.81 && !Grass.IsDown());
    const auto Brush=Ride({7200,0,0},0.,1500.,65);
    TestTrue(TEXT("Dense brush stronger"),Brush.Speed<Grass.Speed && Brush.Speed>0.);
    const auto Stone=Ride({4350,0,0},0.,900.,110);
    TestTrue(TEXT("Small rock is traversable"),Stone.Position.X>4850. && !Stone.IsDown());
    const auto Crash=Ride({9800,0,0},0.,1450.,90);
    TestTrue(TEXT("Hard frontal impact"),Crash.IsDown() && Crash.WorldHit.Part==FName(TEXT("front")));
    const auto Tap=Ride({10150,0,0},0.,240.,90);
    TestTrue(TEXT("Same rock slow stop"),!Tap.IsDown() && Tap.Position.X<10327. && Tap.Speed<1.);
    const auto Side=Ride({1700,-1100,0},0.,1500.,60);
    TestTrue(TEXT("Trunk impact"),Side.IsDown());
    const auto Below=Ride({17400,-1600,0},90.,1300.,210);
    TestTrue(TEXT("Under bridge stays low"),Below.Position.Y>300. && FMath::Abs(Below.Position.Z)<1.);
    const auto Above=Ride({14400,0,0},0.,1650.,200);
    TestTrue(TEXT("Ramp climbs to upper layer"),Above.Position.X>16300. && Above.Position.Z>350. && !Above.IsDown());
    for (const auto Rig : {ERideRig::Board, ERideRig::Skis})
    {
        const auto Snow=Ride({1850,1100,0},0.,1600.,60,Rig);
        TestTrue(TEXT("Snow rig swept stop"),Snow.SnowRecovery>0. && Snow.Position.X<2185.);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FObjectDisplayTest,"RidgeRide.Objects.Display",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FObjectDisplayTest::RunTest(const FString&)
{
    auto* Mode=GEngine->GameViewport->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    if (!TestNotNull(TEXT("Active session"),Mode)) return false;
    // Compare reused poses and eviction against the original per-instance
    // expression, including non-centred meshes and nearly equal keys.
    const FBoxSphereBounds TestBounds(FVector(3.5,-21.,17.),FVector(20.,15.,8.),30.);
    ObjectDisplay::FModelPlacement Placement(TestBounds);
    const double Angles[]={0.,90.,-32.125,180.,90.,-32.125,90.,90.,-0.,360.,0.,-32.125};
    for (int32 I=0;I<UE_ARRAY_COUNT(Angles);++I)
    {
        const FVector Origin(41.*I,-33.*I,7.-I);
        const FVector Size(I==6 ? 50.00000001 : 50.,36.,9.);
        const double Yaw=I==7 ? Angles[I]+1.e-9 : Angles[I];
        const FVector Pivot=TestBounds.Origin-FVector(0.,0.,TestBounds.BoxExtent.Z);
        const FVector Scale=Size/(TestBounds.BoxExtent*2.);
        const FRotator Rotation(0.,Yaw,0.);
        const FTransform Direct(Rotation,Origin-Rotation.RotateVector(Pivot*Scale),Scale);
        const FTransform Placed=Placement.At(Origin,Size,Yaw);
        const FMatrix A=Direct.ToMatrixWithScale(),B=Placed.ToMatrixWithScale();
        if (!TestTrue(TEXT("Exact model placement"),FMemory::Memcmp(&A,&B,sizeof(A))==0)) return false;
    }
    TestEqual(TEXT("Every visual loaded"),ObjectDisplay::Count(Mode->ObjectActors),FRideWorld::Get().Visuals.Num());
    TMap<FString,TArray<const FWorldVisual*>> Expected;
    int32 Panels=0;
    for (const auto& V : FRideWorld::Get().Visuals)
    {
        if (V.Mesh.IsEmpty()) ++Panels;
        else Expected.FindOrAdd(V.Mesh).Add(&V);
    }
    TestEqual(TEXT("One batch per mesh plus panels"),Mode->ObjectActors.Num(),Expected.Num()+Panels);
    TSet<FName> Geometry;
    for (auto& Actor : Mode->ObjectActors)
    {
        if (!Actor.IsValid()) continue;
        const auto* Mapping=Cast<ARidgeObjectBatch>(Actor.Get());
        if (!TestNotNull(TEXT("Numeric instance mapping"),Mapping)) return false;
        auto* Component=Actor->FindComponentByClass<UStaticMeshComponent>();
        if (!Component || !Component->GetStaticMesh()) continue;
        const UStaticMesh* Mesh=Component->GetStaticMesh();
        TestTrue(TEXT("Render mesh has no native collision"),Component->GetCollisionEnabled()==ECollisionEnabled::NoCollision);
        const auto* Batch=Cast<UInstancedStaticMeshComponent>(Component);
        const auto* Items=Expected.Find(Mesh->GetPathName());
        if (!TestNotNull(TEXT("Instanced mesh"),Batch) || !TestNotNull(TEXT("Binding"),Items) ||
            !TestEqual(TEXT("Complete batch"),Batch->GetInstanceCount(),Items->Num()) ||
            !TestEqual(TEXT("Stable ID count"),Mapping->InstanceIds.Num(),Items->Num())) return false;
        TestFalse(TEXT("No actor tick"),Actor->IsActorTickEnabled());
        TestFalse(TEXT("No component tick"),Batch->IsComponentTickEnabled());
        for (int32 I=0;I<Items->Num();++I)
        {
            const auto& V=*(*Items)[I];
            FTransform T;
            TestTrue(TEXT("Live instance"),Batch->GetInstanceTransform(I,T,true));
            TestEqual(TEXT("Instance ID"),Mapping->InstanceIds[I],V.Id);
            const auto Bounds=Mesh->GetBounds();
            const FVector Pivot=Bounds.Origin-FVector(0.,0.,Bounds.BoxExtent.Z);
            TestTrue(TEXT("Anchor"),T.TransformPosition(Pivot).Equals(V.Origin,.05));
            TestTrue(TEXT("Extents"),(T.GetScale3D()*Bounds.BoxExtent*2.).Equals(V.Size,.05));
            TestTrue(TEXT("Yaw"),T.GetRotation().Equals(FRotator(0.,V.Yaw,0.).Quaternion(),.0001));
        }
        if (Geometry.Contains(Mesh->GetFName())) continue;
        Geometry.Add(Mesh->GetFName());
        if (!FApp::CanEverRender()) continue;
        for (int32 I=0;I<Component->GetNumMaterials();++I)
        {
            auto* Material=Component->GetMaterial(I);
            TestTrue(TEXT("Cooked mesh material"),Material && Material==Mesh->GetMaterial(I) &&
                Material->CheckMaterialUsage_Concurrent(MATUSAGE_InstancedStaticMeshes));
        }
        const auto* Proxy=Component->GetSceneProxy();
        TestNotNull(TEXT("Visible mesh proxy"),Proxy);
        const bool Nanite=Proxy && Proxy->IsNaniteMesh();
        AddInfo(FString::Printf(TEXT("Object %s nanite=%d cooked=%d"),*Mesh->GetName(),Nanite,Mesh->HasValidNaniteData()));
        if (Mesh->HasValidNaniteData()) TestTrue(TEXT("No Nanite fallback"),Nanite);
    }
    TestEqual(TEXT("Six library models"),Geometry.Num(),6);
    Mode->InspectObjects(EKeys::Insert);
    Mode->InspectObjects(EKeys::Insert);
    for (auto& Actor : Mode->ObjectActors) TestTrue(TEXT("Geometry only"),Actor.IsValid() && Actor->IsHidden());
    Mode->InspectObjects(EKeys::Insert);
    for (auto& Actor : Mode->ObjectActors) TestTrue(TEXT("Restore visual"),Actor.IsValid() && !Actor->IsHidden());
    Mode->InspectObjects(EKeys::Home);
    const int32 First=Mode->InspectionIndex;
    Mode->InspectObjects(EKeys::RightBracket);
    TestTrue(TEXT("Next station"),Mode->InspectionIndex!=First);
    Mode->InspectObjects(EKeys::LeftBracket);
    TestEqual(TEXT("Previous station"),Mode->InspectionIndex,First);
    if (FApp::CanEverRender())
    {
        Mode->InspectObjects(EKeys::Insert);
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([]
        {
            FScreenshotRequest::RequestScreenshot(RidgeTestOutput::Directory()/TEXT("Contacts.png"),true,false);
        }),.3f));
        ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand(([Mode]{ Mode->InspectObjects(EKeys::Insert);
            Mode->InspectObjects(EKeys::Insert); }),.25f));
    }
    return true;
}
#endif
