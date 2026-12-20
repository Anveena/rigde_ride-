#include "RidgeModelPreview.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "PreviewScene.h"
#include "ProceduralMeshComponent.h"
#include "Loadout/RidgeCatalog.h"

namespace
{
    // Winding faces into the room. When dollying outside, the near wall is back-facing.
    void Panel(FPreviewScene& Scene, UMaterialInterface* Material, FVector A, FVector U, FVector V, FVector2D UV)
    {
        auto* Mesh = NewObject<UProceduralMeshComponent>(GetTransientPackage());
        Mesh->SetMobility(EComponentMobility::Movable);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Mesh->SetCastShadow(false);
        Mesh->SetMaterial(0, Material);
        const FVector N = FVector::CrossProduct(U, V).GetSafeNormal();
        const FProcMeshTangent T(U.GetSafeNormal(), false);
        const FVector2D S(U.Length() * .01, 0), H(0, V.Length() * .01);
        Mesh->CreateMeshSection_LinearColor(0, {A, A + U, A + U + V, A + V}, {0, 2, 1, 0, 3, 2}, {N, N, N, N},
                                            {UV, UV + S, UV + S + H, UV + H}, {}, {}, {}, {}, {T, T, T, T}, false,
                                            false);
        Scene.AddComponent(Mesh, FTransform::Identity);
    }
} // namespace

bool FRidgeModelPreview::BuildRoom(const FRidgeItem& Item)
{
    auto* Floor = LoadObject<UMaterialInterface>(
        nullptr, TEXT("/Game/RidgeRide/UI/Selection/Turntables/M_ShowroomSlate.M_ShowroomSlate"));
    auto* Wall = LoadObject<UMaterialInterface>(
        nullptr, TEXT("/Game/RidgeRide/UI/Selection/Turntables/M_ShowroomWall.M_ShowroomWall"));
    if (!Floor || !Wall) return false;

    // Anchor the set to the default view once. Pitch, orbit and dolly move only the camera.
    const FVector Eye = Target + FRotator(3, BaseYaw, 0).Vector() * Distance;
    const FVector Facing = (Eye - Target - FramingOffset).GetSafeNormal2D();
    const FVector Center = FVector(FramingOffset.X, FramingOffset.Y, 0) + Facing * 90;
    // Bind the floor occlusion to the placed mesh. The frameset has no ground contact.
    if (Static && !Item.bDisplayOnly)
    {
        auto* Surface = UMaterialInstanceDynamic::Create(Floor, GetTransientPackage());
        const FBox Bounds = Static->GetStaticMesh()->GetBoundingBox();
        auto Contact = [Surface](FName Parameter, FVector P) {
            Surface->SetVectorParameterValue(Parameter, FLinearColor(P.X * .01, P.Y * .01, 0));
        };
        const FTransform& Pose = Static->GetComponentTransform();
        if (Item.Kind == ERidgeKind::Bike)
        {
            // The tyre contact is one wheel radius in from the longitudinal mesh bounds.
            Contact(TEXT("ContactA"), Pose.TransformPosition(FVector(0, Bounds.Min.Y + 36., 0)));
            Contact(TEXT("ContactB"), Pose.TransformPosition(FVector(0, Bounds.Max.Y - 36., 0)));
        }
        else if (Item.Kind == ERidgeKind::Board)
        {
            Contact(TEXT("ContactA"), Pose.TransformPosition(FVector(0, Bounds.Min.Y, 0)));
        }
        Floor = Surface;
    }
    Panel(*Scene, Floor, {-1700, -1700, 0}, {3400, 0, 0}, {0, 3400, 0}, {-17, -17});
    for (int32 Side = 0; Side < 4; ++Side)
    {
        const FVector Inward = Facing.RotateAngleAxis(90. * Side, FVector::UpVector);
        const FVector Right = FVector::CrossProduct(Inward, FVector::UpVector);
        // Right x Down gives the inward normal. The UV height runs down from the ceiling.
        Panel(*Scene, Wall, Center - Inward * 325 - Right * 325 + FVector(0, 0, 600), Right * 650, FVector(0, 0, -601),
              {-3.25 + 8. * Side, 0});
    }
    auto Sun = [this](FRotator Rotation, float Strength, FColor Tint, bool Shadows) {
        auto* Light = NewObject<UDirectionalLightComponent>(GetTransientPackage());
        Light->SetMobility(EComponentMobility::Movable);
        Light->SetLightColor(FLinearColor(Tint));
        Light->SetIntensity(Strength);
        Light->SetCastShadows(Shadows);
        Light->SetShadowBias(.26f);
        Light->SetLightSourceAngle(6.f);
        Scene->AddComponent(Light, FTransform(Rotation));
    };
    // Warm softbox above the rider, a cool fill for dark jackets and a low sunset rim.
    Sun(FRotator(-42, 177, 0), 3.9f, FColor(255, 229, 205), true);
    Sun(FRotator(-21, -79, 0), 1.53f, FColor(218, 229, 255), false);
    Sun(FRotator(-19, 122, 0), 2.55f, FColor(255, 208, 167), false);
    Sun(FRotator(26, 4, 0), .45f, FColor(222, 229, 255), false);
    auto* Fill = NewObject<UPointLightComponent>(GetTransientPackage());
    Fill->SetMobility(EComponentMobility::Movable);
    Fill->SetCastShadows(false);
    Fill->SetIntensity(485.f);
    Fill->SetSourceRadius(70.f);
    Fill->SetAttenuationRadius(410.f);
    Scene->AddComponent(Fill, FTransform(FVector(-35, 155, 185)));
    return true;
}
