#include "RidgeModelPreview.h"

#include "Animation/AnimSequence.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "PrimitiveSceneProxy.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Materials/MaterialInterface.h"
#include "Misc/PackageName.h"
#include "PreviewScene.h"

FRidgeModelPreview::FRidgeModelPreview() = default;
FRidgeModelPreview::~FRidgeModelPreview() = default;

namespace
{
    // GLB SaddleContact and BootSole_L in UE centimetres (forward Y, height Z).
    // The combined static meshes lose the original empty nodes on import.
    const FVector2D Saddles[] = {
        {-31,92.5}, {-28.7,92.9}, {-29,89.2}, {-28.6,97.3}, {-26.6,86.4},
        {-29.9,91.9}, {-25.9,86.3}, {-26.5,89.2}, {-28.6,88.1}, {-31.2,96.8},
        {-32.1,93}, {-30.9,99.5}, {-26.8,90.4}, {0,0}, {-25.4,88.3},
        {-34.2,109.8}, {-29.6,87.4}, {-29.9,90.6}, {-32,101.7}, {-32.4,99.4},
        {-32.9,108.1}, {-32.3,107.2}, {-33.7,105.9}, {-30,105.1}, {-31.5,104.8},
        {-32.4,104.8}, {-33.8,108.8}, {-28.9,103.1}, {-30.4,108.2}, {-36,101.1},
        {-35.9,102}, {-32.6,100.5}, {-32.8,102.8}, {-30.8,103.2}, {-33.2,105},
        {-34,106.1}, {-33.5,108.2}, {-34.4,108.7}, {-33,105.3}, {-30.7,104}
    };
    constexpr double BootCenters[] = {-10.4,-9.3,-12.3,-12.1,-11.8,-10.5,-7.2,-8.4,-9.7,-6.8,-4,-12.2,-1.4};

    // Solve in component space. Keep the wrist/ankle orientation independent from the elbow/knee.
    void Reach(UPoseableMeshComponent& Body, FName Root, FName Joint, FName Tip,
        const FTransform& End, const FVector& Bend)
    {
        constexpr auto Space = EBoneSpaces::ComponentSpace;
        FTransform A = Body.GetBoneTransformByName(Root, Space);
        FTransform B = Body.GetBoneTransformByName(Joint, Space);
        const FVector Upper = B.GetLocation() - A.GetLocation();
        const FVector Lower = Body.GetBoneLocationByName(Tip, Space) - B.GetLocation();
        const FVector ToEnd = End.GetLocation() - A.GetLocation();
        const FVector Axis = ToEnd.GetSafeNormal();
        const double Along = (Upper.SizeSquared() - Lower.SizeSquared() + ToEnd.SizeSquared()) / (2. * ToEnd.Size());
        const FVector Offset = FVector::VectorPlaneProject(Bend, Axis).GetSafeNormal()
            * FMath::Sqrt(FMath::Max(0., Upper.SizeSquared() - Along * Along));
        const FVector Mid = A.GetLocation() + Along * Axis + Offset;
        A.SetRotation(FQuat::FindBetweenNormals(Upper.GetSafeNormal(), (Mid - A.GetLocation()).GetSafeNormal()) * A.GetRotation());
        B.SetRotation(FQuat::FindBetweenNormals(Lower.GetSafeNormal(), (End.GetLocation() - Mid).GetSafeNormal()) * B.GetRotation());
        B.SetLocation(Mid);
        Body.SetBoneTransformByName(Root, A, Space);
        Body.SetBoneTransformByName(Joint, B, Space);
        Body.SetBoneTransformByName(Tip, End, Space);
    }

    void PoseLoadout(UPoseableMeshComponent& Body, UStaticMeshComponent& Equipment, const FString& Id)
    {
        constexpr auto Space = EBoneSpaces::ComponentSpace;
        const bool bBoard = Id.StartsWith(TEXT("Snowboard"));
        const bool bSkis = Id.StartsWith(TEXT("Ski"));
        const int32 Index = FCString::Atoi(*Id.Right(2)) - 1;
        const bool bShortArm = Body.GetBoneIndex(TEXT("forearm_l")) != INDEX_NONE;
        const FBox Bounds = Equipment.GetStaticMesh()->GetBoundingBox();
        const double Ground = bShortArm ? -1.2 : 0.;
        Body.SetWorldLocation(FVector(0, 0, Ground));
        FTransform Left = Body.GetBoneTransformByName(TEXT("foot_l"), Space);
        FTransform Right = Body.GetBoneTransformByName(TEXT("foot_r"), Space);
        double Drop = 0.;
        if (bSkis && Index >= 0 && Index < UE_ARRAY_COUNT(BootCenters))
        {
            const double Sole = Index < 5 ? 5.3 : 4.;
            const double BootOffset = bShortArm ? 5. : 7.3;
            Equipment.SetWorldLocation(FVector(0, BootOffset - BootCenters[Index], -Bounds.Min.Z));
            Body.AddWorldOffset(FVector(0, 0, Sole - Bounds.Min.Z));
            Left.SetLocation(FVector(19, 0, Left.GetLocation().Z));
            Right.SetLocation(FVector(-19, 0, Right.GetLocation().Z));
            Drop = 2.;
        }
        else if (bBoard || (Index >= 0 && Index < UE_ARRAY_COUNT(Saddles) && Saddles[Index].Y > 0))
        {
            FVector Palm;
            if (bBoard)
            {
                // Stand on the tail, with bindings facing the camera and the inside edge at the palm.
                Equipment.SetWorldLocationAndRotation(FVector(54, 23, -Bounds.Min.Y), FRotator(0, 180, -90));
                Palm = FVector(41, 24, bShortArm ? 110 : 91);
            }
            else
            {
                const FVector2D Contact = Saddles[Index];
                const FRotator Turn(0, -113, 0);
                Palm = FVector(30, 29, Contact.Y - Bounds.Min.Z);
                Equipment.SetWorldLocationAndRotation(Palm - Turn.RotateVector(FVector(0, Contact.X, Contact.Y)), Turn);
            }
            FTransform Wrist = Body.GetBoneTransformByName(TEXT("hand_l"), Space);
            const FQuat Tilt(FVector::ForwardVector, FMath::DegreesToRadians(bBoard ? 83. : 39.));
            Wrist.SetRotation(Tilt * Wrist.GetRotation());
            Wrist.SetLocation(Palm - FVector(0, 0, Ground) + (bBoard ? FVector(-2,-6,1) : FVector(0,-7,8)));
            // Lean toward low saddles before bending the knees. Keep the gaze level.
            if (bShortArm && !bBoard)
            {
                const double Lean = FMath::Clamp((112. - Palm.Z) * .8, 0., 20.);
                FTransform Spine = Body.GetBoneTransformByName(TEXT("spine"), Space);
                const FRotator Head = Body.GetBoneRotationByName(TEXT("head"), Space);
                const FQuat LeanRotation(FVector::ForwardVector, -FMath::DegreesToRadians(Lean));
                Spine.SetRotation(LeanRotation * Spine.GetRotation());
                Body.SetBoneTransformByName(TEXT("spine"), Spine, Space);
                Body.SetBoneRotationByName(TEXT("head"), Head, Space);
            }
            const FVector Shoulder = Body.GetBoneLocationByName(TEXT("upperarm_l"), Space);
            const double Span = bShortArm ? 43. : 56.;
            const double Rise = FMath::Sqrt(FMath::Max(0., Span * Span - FVector::DistSquaredXY(Shoulder, Wrist.GetLocation())));
            Drop = FMath::Max(0., Shoulder.Z - Wrist.GetLocation().Z - Rise);
            FTransform Pelvis = Body.GetBoneTransformByName(TEXT("pelvis"), Space);
            Pelvis.AddToTranslation(FVector(0, -Drop * .22, -Drop));
            Body.SetBoneTransformByName(TEXT("pelvis"), Pelvis, Space);
            Reach(Body, TEXT("upperarm_l"), bShortArm ? TEXT("forearm_l") : TEXT("lowerarm_l"),
                TEXT("hand_l"), Wrist, FVector(.2, -1, 0));
        }
        else
        {
            // The M1 frameset has neither wheels nor saddle.
            Equipment.SetWorldLocationAndRotation(FVector(60, 0, 85) - FRotator(0,-90,0).RotateVector(Bounds.GetCenter()),
                FRotator(0,-90,0));
        }
        if (Drop > 0.)
        {
            if (bSkis)
            {
                Body.SetBoneLocationByName(TEXT("pelvis"), Body.GetBoneLocationByName(TEXT("pelvis"), Space)
                    - FVector(0, 0, Drop), Space);
            }
            Reach(Body, TEXT("thigh_l"), TEXT("calf_l"), TEXT("foot_l"), Left, FVector(.2, 1, 0));
            Reach(Body, TEXT("thigh_r"), TEXT("calf_r"), TEXT("foot_r"), Right, FVector(-.2, 1, 0));
        }
        Body.RefreshBoneTransforms();
    }

    template <typename T>
    T* FindPreviewAsset(const FString& Folder, const FString& Name)
    {
        const FString Package = Folder / Name;
        return FPackageName::DoesPackageExist(Package) ? LoadObject<T>(nullptr, *(Package + TEXT(".") + Name)) : nullptr;
    }

    UAnimSequence* FindPreviewClip(const FString& Folder, const FString& Model, const TCHAR* Action)
    {
        const FString Name = Model + Action;
        UAnimSequence* Clip = FindPreviewAsset<UAnimSequence>(Folder, Model + TEXT("Display") + Name);
        return Clip ? Clip : FindPreviewAsset<UAnimSequence>(Folder, Name);
    }
}

bool FRidgeModelPreview::SetModel(const FString& ModelId, bool bRider)
{
    return CreateScene(ModelId, bRider, false);
}

bool FRidgeModelPreview::CreateScene(const FString& ModelId, bool bRider, bool bRoom)
{
    if (ModelId == CurrentModel && Capture && !bRoom)
    {
        return true;
    }

    const bool bBoard = ModelId.StartsWith(TEXT("Snowboard"));
    const bool bSkis = ModelId.StartsWith(TEXT("Ski"));
    const bool bSnow = bBoard || bSkis;
    const FString Folder = (bRider ? TEXT("/Game/RidgeRide/Characters/")
        : bBoard ? TEXT("/Game/RidgeRide/Vehicles/Snowboards/")
        : bSkis ? TEXT("/Game/RidgeRide/Vehicles/Skis/") : TEXT("/Game/RidgeRide/Vehicles/Bikes/")) + ModelId;
    const FString Display = Folder / TEXT("Display");
    USkeletalMesh* Rig = bRider ? FindPreviewAsset<USkeletalMesh>(Display, ModelId + TEXT("Display")) : nullptr;
    UStaticMesh* Mesh = Rig ? nullptr : FindPreviewAsset<UStaticMesh>(Folder, bSnow ? TEXT("SM_") + ModelId : ModelId);
    if (!Rig && !Mesh)
    {
        return false;
    }

    Scene = MakeUnique<FPreviewScene>(FPreviewScene::ConstructionValues().SetEditor(false)
        .SetCreatePhysicsScene(false).SetCreateDefaultLighting(false).SetTransactional(false));
    CurrentModel = ModelId;
    BaseYaw = 0.f;
    FramingOffset = FVector::ZeroVector;
    Skeletal = nullptr;
    Static = nullptr;
    bCheckedProxy = false;
    PendingCaptures = 0;
    bWaitingForMesh = !bRider && !bSnow;
    Idle.Reset();
    IdleAccent.Reset();
    AnimationTime = 0.f;
    TimeToAccent = 9.f;
    bPlayingAccent = false;

    FBox Bounds(ForceInit);
    if (Rig)
    {
        Skeletal = NewObject<USkeletalMeshComponent>(GetTransientPackage());
        Skeletal->SetSkeletalMeshAsset(Rig);
        Skeletal->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
        Skeletal->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Scene->AddComponent(Skeletal, FTransform::Identity);
        Idle.Reset(FindPreviewClip(Display, ModelId, TEXT("Idle")));
        IdleAccent.Reset(FindPreviewClip(Display, ModelId, TEXT("IdleAccent")));
        if (Idle)
        {
            Skeletal->PlayAnimation(Idle.Get(), true);
        }
        UE_LOG(LogTemp, Display, TEXT("Ridge preview %s: rigged mesh, idle %s, accent %s"), *ModelId,
            *GetNameSafe(Idle.Get()), *GetNameSafe(IdleAccent.Get()));
        Bounds = Rig->GetBounds().GetBox();
    }
    else
    {
        Static = NewObject<UStaticMeshComponent>(GetTransientPackage());
        PendingCaptures = bSnow ? 18 : 3;
        Static->SetStaticMesh(Mesh);
        Static->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        const FTransform DisplayPose = FTransform::Identity;
        Scene->AddComponent(Static, DisplayPose);
        if (bWaitingForMesh)
        {
            Static->CheckPSOPrecachingAndBoostPriority();
        }
        if (!bRider)
        {
            // Request full-size graphics while the display mesh becomes visible.
            Static->PrestreamTextures(2.f, false);
        }
        Bounds = Mesh->GetBoundingBox().TransformBy(DisplayPose);
    }

    Target = Bounds.GetCenter();
    const FVector Extent = Bounds.GetExtent();
    Distance = static_cast<float>(FMath::Max3(Extent.X, Extent.Y, Extent.Z) * (bRider ? 3.7 : 3.6));

    const auto AddLight = [this](const FRotator& Rotation, float Intensity, const FColor& Color)
    {
        UDirectionalLightComponent* Light = NewObject<UDirectionalLightComponent>(GetTransientPackage());
        Light->SetMobility(EComponentMobility::Movable);
        Light->SetIntensity(Intensity);
        Light->SetLightColor(FLinearColor(Color));
        Light->SetCastShadows(Intensity >= 3.f);
        Scene->AddComponent(Light, FTransform(Rotation));
    };
    if (!bRoom)
    {
        AddLight(FRotator(-52,-48,0), 3.0f, FColor(255,242,222));
        AddLight(FRotator(-22,140,0), 2.1f, FColor(210,225,255));
        AddLight(FRotator(16,68,0), 1.4f, FColor(218,234,255));
        AddLight(FRotator(16,-110,0), 1.25f, FColor::White);
    }

    Capture = NewObject<USceneCaptureComponent2D>(GetTransientPackage());
    Capture->bCaptureEveryFrame = false;
    Capture->bCaptureOnMovement = false;
    Capture->FOVAngle = bRider ? 35.f : 38.f;
    Capture->CaptureSource = ESceneCaptureSource::SCS_SceneColorHDR;
    Capture->ShowFlags.SetFog(false);
    Capture->ShowFlags.SetAtmosphere(false);
    Capture->ShowFlags.SetBloom(false);
    Capture->ShowFlags.SetMotionBlur(false);
    Capture->ShowFlags.SetEyeAdaptation(false);
    UTextureRenderTarget2D* Texture = NewObject<UTextureRenderTarget2D>(Capture);
    Texture->ClearColor = FLinearColor(0, 0, 0, 1);
    Texture->RenderTargetFormat = RTF_RGBA16f;
    Texture->InitAutoFormat(bRoom ? 2160 : bRider ? 1248 : 1920, bRoom ? 1620 : bSnow ? 900 : 1440);
    Capture->TextureTarget = Texture;
    Scene->AddComponent(Capture, FTransform::Identity);
    return true;
}

bool FRidgeModelPreview::SetLoadout(const FString& RiderId, const FString& EquipmentId, bool bSplit)
{
    const FString Key = RiderId + (bSplit ? TEXT("/split/") : TEXT("/")) + EquipmentId;
    if (CurrentModel == Key && Capture)
    {
        return true;
    }
    const bool bSolo = EquipmentId.IsEmpty();
    if (!CreateScene(bSolo ? RiderId : EquipmentId, bSolo, true))
    {
        return false;
    }
    const bool bBike = EquipmentId.StartsWith(TEXT("Bike"));
    if (bSolo && Skeletal && Skeletal->GetBoneIndex(TEXT("forearm_l")) != INDEX_NONE)
    {
        // Use the same sole height as the posed version when the rider is alone.
        Skeletal->SetWorldLocation(FVector(0, 0, -1.2));
    }
    if (!bSolo)
    {
        const FString Folder = FString(TEXT("/Game/RidgeRide/Characters")) / RiderId / TEXT("Display");
        USkeletalMesh* Mesh = FindPreviewAsset<USkeletalMesh>(Folder, RiderId + TEXT("Display"));
        if (!Mesh)
        {
            return false;
        }
        auto* Body = NewObject<UPoseableMeshComponent>(GetTransientPackage());
        Body->SetSkinnedAssetAndUpdate(Mesh);
        Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Scene->AddComponent(Body, FTransform::Identity);
        PoseLoadout(*Body, *Static, EquipmentId);
        Body->PrestreamTextures(2.f, false);
        PendingCaptures = 20;
    }

    CurrentModel = Key;
    Target = FVector(0, 0, 90);
    FramingOffset = bBike ? FVector(36, 0, -1) : EquipmentId.StartsWith(TEXT("Snowboard")) ? FVector(14, 0, 0) : FVector::ZeroVector;
    BaseYaw = bBike ? 78.f : EquipmentId.StartsWith(TEXT("Ski")) ? 53.f : 87.f;
    Distance = bBike ? 473.f : EquipmentId.StartsWith(TEXT("Ski")) ? 535.f : 464.f;
    if (bSplit)
    {
        // Allow room for the outside stats column and the other player's model.
        Distance = bBike ? 939.f : EquipmentId.StartsWith(TEXT("Ski")) ? 648.f : 552.f;
    }
    Capture->FOVAngle = 36.f;
    return BuildRoom();
}

UTextureRenderTarget2D* FRidgeModelPreview::GetTexture() const
{
    return Capture ? Capture->TextureTarget.Get() : nullptr;
}

void FRidgeModelPreview::Render(float Yaw, float Pitch, float Zoom, float DeltaSeconds)
{
    if (!Capture)
    {
        return;
    }
    if (Skeletal && Idle)
    {
        AnimationTime += DeltaSeconds;
        if (IdleAccent && !bPlayingAccent && AnimationTime >= TimeToAccent)
        {
            AnimationTime = 0.f;
            bPlayingAccent = true;
            Skeletal->PlayAnimation(IdleAccent.Get(), false);
        }
        else if (bPlayingAccent && AnimationTime >= IdleAccent->GetPlayLength())
        {
            AnimationTime = 0.f;
            TimeToAccent = FMath::FRandRange(9.f, 16.f);
            bPlayingAccent = false;
            Skeletal->PlayAnimation(Idle.Get(), true);
        }
        Skeletal->TickAnimation(DeltaSeconds, false);
        Skeletal->RefreshBoneTransforms();
    }
    const FRotator Orbit(Pitch, BaseYaw + Yaw, 0);
    const FVector Position = Target + Orbit.Vector() * (Distance / Zoom);
    // The camera path stays centered on the rider. Allow space for the front wheel at normal zoom.
    const FVector Aim = Target + FramingOffset * FMath::Clamp(2.f - Zoom, 0.f, 1.f);
    const FRotator Look = (Aim - Position).Rotation();
    Capture->SetWorldLocationAndRotation(Position, Look);
    Capture->CaptureScene();
    // The first scene capture can precede proxy creation on a cold PSO cache.
    // Keep drawing until a few complete frames have reached the render target.
    if (PendingCaptures > 0 && Static && Static->GetSceneProxy())
    {
#if WITH_EDITOR
        for (const FStaticMaterial& Slot : Static->GetStaticMesh()->GetStaticMaterials())
        {
            if (Slot.MaterialInterface && !Slot.MaterialInterface->IsComplete())
            {
                return;
            }
        }
#endif
        if (!bCheckedProxy)
        {
#if WITH_EDITORONLY_DATA
            const bool Nanite = Static->GetStaticMesh()->IsNaniteEnabled();
#else
            const bool Nanite = Static->GetStaticMesh()->HasValidNaniteData();
#endif
            UE_LOG(LogTemp, Display, TEXT("Ridge preview %s: Nanite enabled=%d, Nanite proxy=%d"), *CurrentModel,
                int32(Nanite), int32(Static->GetSceneProxy()->IsNaniteMesh()));
            bCheckedProxy = true;
        }
        bWaitingForMesh = false;
        --PendingCaptures;
    }
}
