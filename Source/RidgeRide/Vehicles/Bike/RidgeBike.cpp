#include "RidgeBike.h"
#include "World/Terrain/RideSurface.h"
#include "Launch/RidgeLaunch.h"
#include "Player/Camera/RideCamera.h"
#include "BikeMount.h"

#include "Camera/CameraComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Framework/RidgeGameMode.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "DrawDebugHelpers.h"
#include "HAL/IConsoleManager.h"
#include "UObject/ConstructorHelpers.h"

static TAutoConsoleVariable<int32> CVarBikeDebug(TEXT("ridge.BikeDebug"), 0,
    TEXT("1: show wheel support and telemetry, 2: also use the side camera"));

ARidgeBike::ARidgeBike()
{
    PrimaryActorTick.bCanEverTick = true;
    RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
    BikeVisual = CreateDefaultSubobject<USceneComponent>(TEXT("BikeVisual"));
    BikeVisual->SetupAttachment(RootComponent);

    static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
    static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
    static ConstructorHelpers::FObjectFinder<UStaticMesh> Sphere(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
    static ConstructorHelpers::FObjectFinder<UMaterialInterface> Shape(TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    ShapeMaterial = Shape.Object;

    auto AddPart = [this](FName Name, UStaticMesh* Mesh, FVector Location, FVector Scale, FRotator Rotation = FRotator::ZeroRotator)
    {
        UStaticMeshComponent* Part = CreateDefaultSubobject<UStaticMeshComponent>(Name);
        Part->SetupAttachment(BikeVisual);
        Part->SetStaticMesh(Mesh);
        Part->SetRelativeLocationAndRotation(Location, Rotation);
        Part->SetRelativeScale3D(Scale);
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        return Part;
    };

    const FVector TireScale(BikeContact::Radius / 50, BikeContact::Radius / 50, BikeContact::HalfWidth / 50);
    AddPart(TEXT("FrontWheel"), Cylinder.Object, FVector(BikeContact::HalfBase, 0, BikeContact::Radius), TireScale, FRotator(0, 0, 90));
    AddPart(TEXT("RearWheel"), Cylinder.Object, FVector(-BikeContact::HalfBase, 0, BikeContact::Radius), TireScale, FRotator(0, 0, 90));
    AddPart(TEXT("Fork"), Cube.Object, FVector(48.75, 0, 65), FVector(.065, .12, .625), FRotator(16.26, 0, 0));
    AddPart(TEXT("Handlebar"), Cube.Object, FVector(40, 0, 95), FVector(.08, .68, .08));
    JerseyParts.Add(AddPart(TEXT("Frame"), Cube.Object, FVector(-8, 0, 53), FVector(.98, .12, .16), FRotator(15, 0, 0)));
    Torso = AddPart(TEXT("Torso"), Cube.Object, FVector(4, 0, 110), FVector(.29, .43, .46), FRotator(-29, 0, 0));
    JerseyParts.Add(Torso);
    Hips = AddPart(TEXT("Hips"), Cube.Object, FVector(-23, 0, 86), FVector(.26, .36, .23));
    AddPart(TEXT("Saddle"), Cube.Object, BikeMount::Seat(), FVector(.29,.16,.05));
    AddPart(TEXT("Seatpost"), Cylinder.Object, FVector(-22,0,61), FVector(.05,.05,.25));
    Helmet = AddPart(TEXT("Helmet"), Sphere.Object, FVector(26, 0, 141), FVector(.26));

    for (int32 Side : {-1, 1})
    {
        const FString Prefix = Side < 0 ? TEXT("Left") : TEXT("Right");
        Pedals.Add(AddPart(FName(*(Prefix + TEXT("Pedal"))), Cube.Object, BikeMount::Pedal(Side) - FVector(0,0,6), FVector(.12,.15,.025)));
        for (const TCHAR* Name : {TEXT("Thigh"), TEXT("Shin"), TEXT("Boot")})
        {
            auto* Part = AddPart(FName(*(Prefix + Name)), Cube.Object, FVector::ZeroVector,
                FCString::Strcmp(Name, TEXT("Boot")) == 0 ? FVector(.26,.13,.1) : FVector(.135,.135,.43));
            if (FCString::Strcmp(Name,TEXT("Boot")) == 0) JerseyParts.Add(Part);
            FootParts.Add(Part);
        }
        for (const TCHAR* Name : {TEXT("UpperArm"), TEXT("Forearm"), TEXT("Glove")})
        {
            const bool bHand = FCString::Strcmp(Name, TEXT("Glove")) == 0;
            auto* Part = AddPart(FName(*(Prefix + Name)), bHand ? Sphere.Object : Cylinder.Object,
                FVector::ZeroVector, bHand ? FVector(.15) : FVector(.105, .105, .32));
            ArmParts.Add(Part);
            JerseyParts.Add(Part);
        }
    }

    // Drive indices: 0..1 cranks, 2..5 wheel stripes, 6..7 sprockets,
    // 8..9 chain spans, 10..11 ring markers, 12..23 moving links.
    for (int32 I=0; I<24; ++I)
    {
        const bool Round = I == 6 || I == 7;
        Drive.Add(AddPart(FName(*FString::Printf(TEXT("Drive%d"),I)),Round ? Cylinder.Object : Cube.Object,
            FVector::ZeroVector,FVector(.025,.025,.025)));
    }
    for (int32 I=0; I<10; ++I)
    {
        auto* Part = AddPart(FName(*FString::Printf(TEXT("Snow%d"),I)),Cube.Object,FVector::ZeroVector,FVector(.01));
        Part->SetVisibility(false);
        SnowParts.Add(Part);
    }
    for (const TCHAR* Name : {TEXT("TokenBody"), TEXT("TokenNeck"), TEXT("TokenLabel")})
    {
        auto* Part = AddPart(FName(Name), Cylinder.Object, FVector::ZeroVector, FVector(.14, .14, .23));
        Part->SetVisibility(false);
        BottleParts.Add(Part);
    }
    BottleParts[1]->SetRelativeScale3D(FVector(.065,.065,.11));
    BottleParts[2]->SetRelativeScale3D(FVector(.146,.146,.10));

    Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("FollowCamera"));
    Camera->SetupAttachment(RootComponent);
    Camera->SetRelativeLocationAndRotation(FVector(-490, 0, 225), FRotator(-13, 0, 0));
    Camera->SetFieldOfView(95.0f);
}

void ARidgeBike::BeginPlay()
{
    Super::BeginPlay();
    const auto& Launch = FRidgeLaunch::Get();
    bLabCamera = Launch.LabTools();
    bReview = Launch.Review();
    if (RideSurface::HasGuide()) LookDistance = DesiredDistance = 700.;
    Simulation.Start(FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()), GetActorLocation());
    for (UActorComponent* Component : GetComponents())
    {
        if (UStaticMeshComponent* Mesh = Cast<UStaticMeshComponent>(Component); Mesh && !JerseyParts.Contains(Mesh))
        {
            UMaterialInstanceDynamic* Material = Mesh->CreateDynamicMaterialInstance(0, ShapeMaterial);
            Material->SetVectorParameterValue(TEXT("Color"), FLinearColor(.033f, .043f, .048f));
        }
    }
    for (UActorComponent* Component : GetComponents())
    {
        auto* Part = Cast<UStaticMeshComponent>(Component);
        if (Part && Part != Hips && Part != Torso && Part != Helmet &&
            !SnowParts.Contains(Part) && !FootParts.Contains(Part) && !ArmParts.Contains(Part) && !BottleParts.Contains(Part))
            BikeParts.Add(Part);
    }
    for (int32 I=0; I<Drive.Num(); ++I)
        Drive[I]->CreateDynamicMaterialInstance(0,ShapeMaterial)->SetVectorParameterValue(TEXT("Color"),
            I >= 10 ? FLinearColor(.98f,.61f,.08f) : FLinearColor(.33f,.42f,.49f));
    for (int32 I=0; I<SnowParts.Num(); ++I)
        SnowParts[I]->CreateDynamicMaterialInstance(0,ShapeMaterial)->SetVectorParameterValue(TEXT("Color"),
            I < 6 ? (I%3 == 0 ? FLinearColor(.12f,.18f,.5f) : FLinearColor(.92f,.18f,.045f)) :
            (I < 8 ? FLinearColor(.95f,.52f,.03f) : FLinearColor(.18f,.23f,.27f)));
    for (int32 I : {0,3})
    {
        FootParts[I]->CreateDynamicMaterialInstance(0, ShapeMaterial)->SetVectorParameterValue(
            TEXT("Color"), FLinearColor(.12f,.17f,.23f));
        FootParts[I+1]->CreateDynamicMaterialInstance(0, ShapeMaterial)->SetVectorParameterValue(
            TEXT("Color"), FLinearColor(.24f,.31f,.39f));
    }
    for (int32 Index = 0; Index < BottleParts.Num(); ++Index)
    {
        BottleParts[Index]->CreateDynamicMaterialInstance(0, ShapeMaterial)->SetVectorParameterValue(
            TEXT("Color"), Index == 2 ? FLinearColor(1.f, .95f, .32f) : FLinearColor(.1f, .95f, .65f));
    }
    SetRiderColor(GetActorLocation().Y < 0 ? FLinearColor(.03f, .65f, .56f) : FLinearColor(.85f, .28f, .07f));
#if WITH_EDITOR
    if (!Launch.StudyKit.IsEmpty()) FitStudyKit();
#endif
}

void ARidgeBike::SetRiderColor(const FLinearColor& Color)
{
    for (UStaticMeshComponent* Part : JerseyParts)
    {
        UMaterialInstanceDynamic* Material = Part->CreateDynamicMaterialInstance(0, ShapeMaterial);
        Material->SetVectorParameterValue(TEXT("Color"), Color);
    }
}

void ARidgeBike::SubmitInput(FRideInputEvent Event)
{
    if (Event.Action == ERideAction::Clear)
    {
        bHoldLook = false;
        LookInput = FVector2D::ZeroVector;
        CenterLook();
    }
    if (Event.Action == ERideAction::Reset && Event.Value > 0) CenterLook();
    if (Review.Playing) return;
    Event.Capture=Event.Time;
    if (const auto* Mode=GetWorld()->GetAuthGameMode<ARidgeGameMode>()) Event.Time=Mode->InputTime(Event.Time);
    Event.Time=FMath::Max(0.,Event.Time-Review.Skipped*FBikeSimulation::Step);
    Simulation.Enqueue(Event);
}

void ARidgeBike::AdvanceSimulation(double Time,bool DeferReview)
{
    if (Review.Playing) { if (!DeferReview) ++Review.Skipped; return; }
    const uint64 Before=Simulation.GetStepIndex();
    Simulation.AdvanceTo(Time-Review.Skipped*FBikeSimulation::Step, Tuning);
    if (!DeferReview && bReview && Simulation.GetStepIndex()!=Before) Review.Record(Simulation);
}

void ARidgeBike::RestartSimulation(double Time, const FRideStart& Options)
{
    Review={};
    AirViewPitch = 0.;
    const FVector Start = Options.UseStations ? Simulation.GetSpawnPosition() : GetActorLocation();
    const ERideRig Reserve = Options.UseLoadout ? SelectedSnowRig : ERideRig::Bike;
    Simulation.Start(Time, Start, Options.Rig, Options.Mixed, Reserve, Options.UseStations);
    LookInput = FVector2D::ZeroVector;
    CenterLook();
}

void ARidgeBike::SetLoadoutNames(FString Rider, FString Bike, FString Snow, ERideRig SnowRig)
{
    SelectedRiderName = MoveTemp(Rider);
    SelectedBikeName = MoveTemp(Bike);
    SelectedSnowName = MoveTemp(Snow);
    SelectedSnowRig = SnowRig;
}

void ARidgeBike::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    UpdateLook(DeltaSeconds);

    Review.Advance(DeltaSeconds);
    const FRideState& From = Review.Playing ? Review.At() : Simulation.GetPreviousState();
    const FRideState& To = Review.Playing ? Review.At(Review.Paused ? 0 : 1) : Simulation.GetState();
    const ARidgeGameMode* Mode = GetWorld()->GetAuthGameMode<ARidgeGameMode>();
    const double Blend = Review.Playing ? FMath::Frac(Review.Cursor) : Mode ? Mode->GetPresentationAlpha() : 1.0;
    const FVector Position = FMath::Lerp(From.Position, To.Position, Blend);
    const double Yaw = From.Yaw + FMath::FindDeltaAngleDegrees(From.Yaw, To.Yaw) * Blend;
    SetActorLocationAndRotation(Position, FRotator(0, Yaw, 0));
    if (RideSurface::HasGuide() && IsLocallyControlled())
        TrailView = RideCamera::TrailView(RideSurface::Guide(), FVector2D(Position), To.Speed);
    // Ease the chase view down as the gap grows, keeping the runout visible.
    const double Clearance = To.bGrounded ? 0. : FMath::Max(0., Position.Z - To.Support.Height);
    const double AimDown = FMath::Min(23., FMath::RadiansToDegrees(FMath::Atan2(Clearance, 1700.)));
    AirViewPitch = FMath::FInterpTo(AirViewPitch, AimDown, double(DeltaSeconds), 5.);
    for (auto& Part : BikeParts) Part->SetVisibility(!To.SnowRig());
    if (To.SnowRig())
    {
        for (auto& Part : BottleParts) Part->SetVisibility(false);
        AnimateSnow(From,To,Blend,DeltaSeconds);
        bShowingRecovery = true;
        return;
    }
    for (auto& Part : SnowParts) Part->SetVisibility(false);
    const double Crank = FMath::Lerp(From.CrankAngle,To.CrankAngle,Blend);
    AnimateDrive(FMath::Lerp(From.WheelAngle,To.WheelAngle,Blend), Crank);
    const double Pitch = FMath::Lerp(From.Support.Pitch, To.Support.Pitch, Blend);
    const double Turn = From.Turn + FMath::FindDeltaAngleDegrees(From.Turn,To.Turn) * Blend;
    const double Flip = From.Flip + FMath::FindDeltaAngleDegrees(From.Flip,To.Flip) * Blend;
    const double Roll = FMath::Lerp(From.Support.Roll, To.Support.Roll, Blend)
        + From.TrickPose + FMath::FindDeltaAngleDegrees(From.TrickPose, To.TrickPose) * Blend;
    const FRotator Pose(Pitch + Flip, Turn, Roll);
    // The proxy was authored from the ground up. Recenter rotations on the axle
    // midpoint and guard against interpolation cutting through convex seams.
    const FVector Pivot(0, 0, BikeContact::Radius);
    const auto Support = BikeContact::Measure(Position, Yaw+Turn, Pitch+Flip, Roll);
    const double Correction = FMath::Max(0.0, Support.Height - Position.Z);
    BikeVisual->SetRelativeLocationAndRotation(Pivot - Pose.RotateVector(Pivot) + FVector(0, 0, Correction), Pose);

    if (To.IsDown())
    {
        for (auto& Part : BottleParts) Part->SetVisibility(false);
        bShowingRecovery = true;
        AnimateRecovery(From, To, Blend);
        return;
    }
    if (bShowingRecovery)
    {
        bShowingRecovery = false;
        for (int32 I = 0; I < ArmParts.Num(); ++I)
        {
            if (I % 3 != 2) ArmParts[I]->SetRelativeScale3D(FVector(.105,.105,.32));
        }
        Hips->SetRelativeRotation(FRotator::ZeroRotator);
    }
    const double Shift = FMath::Lerp(From.WeightShift, To.WeightShift, Blend);
    const FRiderPose Rider(Shift, FMath::Lerp(From.JumpCharge + From.Impact.Compression, To.JumpCharge + To.Impact.Compression, Blend),
        FMath::Lerp(From.Reaction, To.Reaction, Blend),FMath::Lerp(From.Stand,To.Stand,Blend),Crank,
        To.Move().Id,FMath::Lerp(From.Style,To.Style,Blend),FMath::Lerp(From.MovePhase(),To.MovePhase(),Blend));
    const FVector Hip = Rider.Hip;
    const FRotator Spine = Rider.Spine;
    const FVector Up = Rider.Up;
    const double Strike = FMath::Lerp(From.Strike, To.Strike, Blend);
    const double ThrowPose = FMath::Lerp(From.Toss.HandPose, To.Toss.HandPose, Blend);
    for (int32 Side : {-1, 1})
    {
        const int32 Index = Side < 0 ? 0 : 3;
        const FVector Shoulder = Rider.Shoulder(Side);
        const FVector Hand = Rider.Hand(Side, Strike, ThrowPose);
        const FVector Axis = (Hand - Shoulder).GetSafeNormal();
        const FVector Bend = FVector::VectorPlaneProject(FVector(-.6, Side * .65, -1), Axis).GetSafeNormal();
        const double Offset = FMath::Sqrt(FMath::Max(0., 32. * 32. - .25 * FVector::DistSquared(Hand, Shoulder)));
        const FVector Elbow = (Shoulder + Hand) * .5 + Bend * Offset;
        auto Place = [](UStaticMeshComponent* Part, FVector A, FVector B)
        {
            Part->SetRelativeLocationAndRotation((A + B) * .5, FQuat::FindBetweenNormals(FVector::UpVector, (B - A).GetSafeNormal()));
        };
        Place(ArmParts[Index], Shoulder, Elbow);
        Place(ArmParts[Index + 1], Elbow, Hand);
        ArmParts[Index + 2]->SetRelativeLocation(Hand);
    }
    Hips->SetRelativeLocation(Hip);
    Torso->SetRelativeLocationAndRotation(Hip + Up * 30, Spine);
    Helmet->SetRelativeLocation(Rider.Helmet());
    for (int32 Side : {-1,1})
    {
        const FTransform& BikeFrame = BikeVisual->GetComponentTransform();
        FVector Boot = BikeFrame.TransformPosition(Rider.Boot(Side,Crank));
        FQuat BootRotation = BikeFrame.GetRotation();
        if (Side == -1)
            BikeMount::BalanceFoot(Position,Yaw,FMath::Lerp(From.FootPlant,To.FootPlant,Blend),Boot,BootRotation);
        PlaceLeg(Side, BikeFrame.TransformPosition(Hip + FVector(0,11 * Side,0)), Boot,
            BikeFrame.TransformVector(FVector(1,Side*.32,.45)), BootRotation);
    }

    const auto& Toss = To.Toss;
    const bool bFlying = Toss.Phase == ETossPhase::Flying;
    for (int32 I = 0; I < BottleParts.Num(); ++I)
    {
        auto* Part = BottleParts[I].Get();
        Part->SetVisibility(Toss.Active());
        if (Toss.Active())
        {
            const FVector Center = bFlying
                ? (From.Toss.Phase == ETossPhase::Flying ? FMath::Lerp(From.Toss.Location, Toss.Location, Blend) : Toss.Start)
                : BikeVisual->GetComponentTransform().TransformPosition(Rider.Hand(1, Strike, ThrowPose));
            const double Spin = bFlying ? (Simulation.GetStepIndex() - Toss.ReleaseStep + Blend) * 9. : 0.;
            const FRotator Angle(Spin, Yaw, 0);
            Part->SetWorldLocationAndRotation(Center + Angle.RotateVector(FVector(0,0,I == 1 ? 16. : 0.)), Angle);
        }
    }

    const int32 DebugMode = CVarBikeDebug.GetValueOnGameThread();
    if (DebugMode > 0)
    {
        for (const FVector& Point : {Support.Front, Support.Rear})
        {
            const FVector2D Grade = RideSurface::Sample(Point.X, Point.Y).Gradient;
            const FVector Normal = FVector(-Grade.X, -Grade.Y, 1).GetSafeNormal();
            DrawDebugPoint(GetWorld(), Point, 10, FColor::Yellow, false, -1, 1);
            DrawDebugLine(GetWorld(), Point, Point + 25 * Normal, FColor::Green, false, -1, 1, 1);
        }
        // The cyan points are the grip and foot targets, even during release.
        const FTransform Frame = BikeVisual->GetComponentTransform();
        auto Mark = [&](const FVector& Local, const FColor& Color)
        {
            const FVector World = Frame.TransformPosition(Local);
            DrawDebugPoint(GetWorld(), World, 8, Color, false, -1, 1);
            return World;
        };
        const FVector Pelvis = Mark(Hip, FColor::Orange);
        const FVector Shoulder = Mark(Hip + Up * 46, FColor::Orange);
        DrawDebugLine(GetWorld(), Pelvis, Shoulder, FColor::Orange, false, -1, 1, 1);
        for (int32 Side : {-1, 1})
        {
            Mark(FVector(Side * BikeContact::HalfBase, 0, BikeContact::Radius), FColor::Cyan);
            Mark(Rider.Grip(Side), FColor::Cyan);
            const FVector Elbow = ArmParts[Side < 0 ? 0 : 3]->GetRelativeLocation() * 2 - Rider.Shoulder(Side);
            Mark(Elbow, FColor::Orange);
            Mark(Rider.Hand(Side, Strike, ThrowPose), FColor::White);
        }
        for (int32 Side : {-1,1}) Mark(BikeMount::Pedal(Side,Crank), FColor::Cyan);
        const FRideBounds Bounds(To);
        DrawDebugSphere(GetWorld(), Bounds.Helmet(), 13, 12, FColor::Cyan, false, -1, 1, .5f);
        if (bFlying)
        {
            DrawDebugSphere(GetWorld(), Toss.Location, 7, 8, FColor::Orange, false, -1, 1, 1);
        }
        auto Outline = [&](const FRideCapsule& Shape, FColor Color)
        {
            const FVector Axis = Shape.End - Shape.Start;
            DrawDebugCapsule(GetWorld(), (Shape.Start + Shape.End) * .5, .5 * Axis.Size() + Shape.Radius,
                Shape.Radius, FQuat::FindBetweenNormals(FVector::UpVector, Axis.GetSafeNormal()),
                Color, false, -1, 1, .45f);
        };
        const FColor Hull = To.ContactTime > 0 ? FColor::Yellow : FColor(70, 155, 230);
        Outline(Bounds.Wheels, Hull);
        Outline(Bounds.Bar, Hull);
        Outline(Bounds.Body, To.Reaction != 0 && FMath::Abs(To.Reaction) > .1 ? FColor::Red : Hull);
        if (To.AttackSide || FMath::Abs(To.Strike) > .1)
        {
            Outline(Bounds.Reach(To.AttackSide ? To.AttackSide : (To.Strike > 0 ? 1 : -1)), FColor::Orange);
        }
        if (DebugMode == 2)
        {
            PlaceCamera(FVector(0,0,72), FVector(0, 290, 72), FRotator(0, -90, 0));
            return;
        }
    }

    FollowTerrain(Position, DeltaSeconds, 0., Pitch, Flip);
}
