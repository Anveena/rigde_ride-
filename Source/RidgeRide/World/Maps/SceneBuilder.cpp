#include "Framework/RidgeGameMode.h"
#include "World/Environment/BakedField.h"
#include "World/Environment/ObjectDisplay.h"
#include "Engine/StaticMesh.h"
#include "World/Terrain/WorldDefinition.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Components/SkyLightComponent.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/GameInstance.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "KismetProceduralMeshLibrary.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ProceduralMeshComponent.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "World/Terrain/RideSurface.h"
#include "World/Terrain/GradeProfile.h"
#include "World/Terrain/OpenMountain.h"
#include "World/Trails/MountainTrails.h"
#include "Engine/PostProcessVolume.h"

static void SetMountainDaylight(UWorld& World,UDirectionalLightComponent& Sun,
    UDirectionalLightComponent& Fill,USkyAtmosphereComponent& Air)
{
    Air.SetMobility(EComponentMobility::Movable);
    Air.TransformMode=ESkyAtmosphereTransformMode::PlanetTopAtComponentTransform;
    Air.SetWorldLocation(FVector(0.,0.,-100.*FRideWorld::Get().AltitudeBase.Get(0.)));
    Air.SetSkyLuminanceFactor(FLinearColor(.12f,.31f,.78f));
    Air.SetMieScatteringScale(.00095f);
    Air.SetAerialPespectiveViewDistanceScale(.28f);
    Air.MarkRenderStateDirty();
    Sun.SetLightColor(FLinearColor(1.f,.945f,.84f));
    Sun.SetIntensity(5.6f);
    Sun.SetDynamicShadowCascades(4);
    Sun.SetWorldRotation(FRotator(-34.,-11.,0.));
    Sun.SetDynamicShadowDistanceMovableLight(20700.f);
    Sun.SetLightSourceAngle(.60f);
    Fill.SetIntensity(.97f);
    Fill.SetWorldRotation(FRotator(-57.,154.,0.));
    auto* Sky=World.SpawnActor<ASkyLight>(FVector(0,0,230000),FRotator::ZeroRotator)->GetLightComponent();
    Sky->SetMobility(EComponentMobility::Movable);
    Sky->SetIntensity(1.16f);
    Sky->SetLowerHemisphereColor(FLinearColor(.06f,.064f,.068f));
    Sky->RecaptureSky();
    auto* Volume=World.SpawnActor<APostProcessVolume>();
    Volume->bUnbound=true;
    auto& Grade=Volume->Settings;
    Grade.bOverride_ColorContrast=true;
    Grade.ColorContrast=FVector4(1.,1.,1.,1.045);
    Grade.bOverride_ColorGammaShadows=true;
    Grade.ColorGammaShadows=FVector4(1.,1.,1.,1.13);
    Grade.bOverride_ColorSaturation=true;
    Grade.ColorSaturation=FVector4(1.,1.,1.,.91);
    Grade.bOverride_AmbientOcclusionIntensity=true;
    Grade.AmbientOcclusionIntensity=1.15f;
    Grade.bOverride_AmbientOcclusionRadius=true;
    Grade.AmbientOcclusionRadius=125.f;
}

// Runtime scenery and lighting. The fixed-step loop only consumes the resulting data.
void ARidgeGameMode::BuildScene(UWorld& World)
{
    if (MountainMap::MeshRide())
    {
        // Dynamic lighting for imported terrain without baked lightmaps.
        for (TActorIterator<ADirectionalLight> It(&World); It; ++It)
        {
            auto* Light=CastChecked<UDirectionalLightComponent>(It->GetLightComponent());
            Light->SetMobility(EComponentMobility::Movable);
            Light->SetIntensity(3.6f);
        }
        for (TActorIterator<ASkyLight> It(&World); It; ++It)
        {
            auto* Light=It->GetLightComponent();
            Light->SetMobility(EComponentMobility::Movable);
            Light->SetIntensity(.55f);
        }
        return;
    }
    ADirectionalLight* Sun = World.SpawnActor<ADirectionalLight>(FVector::ZeroVector, FRotator(-48, -25, 0));
    UDirectionalLightComponent* Sunlight = CastChecked<UDirectionalLightComponent>(Sun->GetLightComponent());
    Sunlight->SetMobility(EComponentMobility::Movable);
    Sunlight->SetIntensity(4.0f);
    Sunlight->SetAtmosphereSunLight(true);
    auto* Atmosphere=World.SpawnActor<ASkyAtmosphere>();
    // Keep the limb silhouettes legible against dark tires under the canopy.
    auto* Fill = World.SpawnActor<ADirectionalLight>(FVector::ZeroVector, FRotator(-34,-131,0));
    auto* Bounce = CastChecked<UDirectionalLightComponent>(Fill->GetLightComponent());
    Bounce->SetMobility(EComponentMobility::Movable);
    Bounce->SetAtmosphereSunLight(false);
    Bounce->SetCastShadows(false);
    Bounce->SetIntensity(1.45f);
    Bounce->SetLightColor(FLinearColor(.76f,.86f,1.f));

    auto AddBlock = [this, &World](FVector Center, FRotator Angle, FVector Size, const FLinearColor& Color)
    {
        AStaticMeshActor* Block = World.SpawnActor<AStaticMeshActor>(Center, Angle);
        UStaticMeshComponent* Mesh = Block->GetStaticMeshComponent();
        Mesh->SetMobility(EComponentMobility::Movable);
        Mesh->SetStaticMesh(BlockMesh);
        Mesh->SetWorldScale3D(Size / 100.0);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        UMaterialInstanceDynamic* Material = Mesh->CreateDynamicMaterialInstance(0, BlockMaterial);
        Material->SetVectorParameterValue(TEXT("Color"), Color);
    };

    // AGameModeBase is an AInfo and is hidden. Give the slope its own visible actor.
    AActor* Slope = World.SpawnActor<AActor>();
    UProceduralMeshComponent* Terrain = NewObject<UProceduralMeshComponent>(Slope, TEXT("OpenSlope"));
    Slope->SetRootComponent(Terrain);
    Slope->AddInstanceComponent(Terrain);
    Terrain->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Terrain->RegisterComponent();
    const auto& Data=FRideWorld::Get();
    if (RideSurface::Mountain())
    {
        if (!MountainMap::DrawField(Data.Field,*Slope,BlockMaterial))
        {
            UE_LOG(LogTemp,Error,TEXT("Invalid field geometry %s"),*Data.Field);
            FPlatformMisc::RequestExitWithStatus(false,3);
            return;
        }
        if (!Data.Stations.IsEmpty())
        {
            // Stripes count the lips. Keep the actual lines free of scenery.
            for (int32 I=0; I<Data.Stations.Num(); ++I)
            for (double Side : {-1.,1.})
            {
                const double X=Data.Stations[I].Y, Y=Side*1350.;
                const FVector Foot(X,Y,RideSurface::Sample(X,Y).Height);
                const FLinearColor Dark(.018f,.042f,.064f), Mark=Side<0 ?
                    FLinearColor(1.f,.39f,.028f) : FLinearColor(.01f,.71f,.78f);
                AddBlock(Foot+FVector(0,0,165),FRotator::ZeroRotator,FVector(42,90,350),Dark);
                AddBlock(Foot+FVector(0,0,352),FRotator::ZeroRotator,FVector(46,98,24),Mark);
                AddBlock(Foot+FVector(-23,0,84),FRotator::ZeroRotator,FVector(6,72,155),Mark);
                for (int32 J=0; J<=I; ++J)
                    AddBlock(Foot+FVector(-24,0,297-J*41),FRotator(0,0,18*Side),FVector(8,70,18),FLinearColor::White);
                for (double Ahead : {700.,1400.,2100.,2800.,3500.})
                {
                    const FVector P(X+Ahead,Y,RideSurface::Sample(X+Ahead,Y).Height);
                    AddBlock(P+FVector(0,0,37),FRotator::ZeroRotator,FVector(16,18,86),Dark);
                    AddBlock(P+FVector(0,0,86),FRotator::ZeroRotator,FVector(18,22,22),Mark);
                }
            }
        }
    }
    else
        TrainingLaneMaterial = GradeProfile::Build(*Terrain,BlockMaterial);

    ObjectDisplay::Build(World,BlockMaterial,ObjectActors);
    auto* Fog=World.SpawnActor<AExponentialHeightFog>()->GetComponent();
    Fog->SetMobility(EComponentMobility::Movable);
    Fog->SetStartDistance(Data.FogStart);
    Fog->SetFogDensity(Data.FogDensity);
    Fog->SetFogHeightFalloff(.001f);
    Fog->SetFogInscatteringColor(Data.FogColor);
    if (Data.Daylight)
        SetMountainDaylight(World,*Sunlight,*Bounce,*Atmosphere->GetComponent());
}

void ARidgeGameMode::AddPracticeTree(const FVector& Base)
{
    const FRotator Orientation(0.,RideSurface::StartYaw(),0.);
    auto Part = [&](FVector Offset, FVector Size, FLinearColor Color)
    {
        auto* Actor = GetWorld()->SpawnActor<AStaticMeshActor>(Base + Orientation.RotateVector(Offset), Orientation);
        auto* Mesh = Actor->GetStaticMeshComponent();
        Mesh->SetMobility(EComponentMobility::Movable);
        Mesh->SetStaticMesh(BlockMesh);
        Mesh->SetWorldScale3D(Size / 100.);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Mesh->CreateDynamicMaterialInstance(0, BlockMaterial)->SetVectorParameterValue(TEXT("Color"), Color);
        PracticeTree.Add(Actor);
    };
    const FLinearColor Bark(.34f, .13f, .045f);
    Part(FVector(0,0,165), FVector(30,30,350), Bark);
    Part(FVector(0,-195,233), FVector(22,412,22), Bark);
    Part(FVector(0,0,362), FVector(186,218,124), FLinearColor(.08f,.31f,.12f));
    Part(FVector(0,-305,262), FVector(70,154,38), FLinearColor(.17f,.43f,.14f));
    Branches.Add({Base + Orientation.RotateVector(FVector(0,-390,233)), Base + FVector(0,0,233), 11});
    Branches.Add({Base, Base + FVector(0,0,340), 15, true});
}
