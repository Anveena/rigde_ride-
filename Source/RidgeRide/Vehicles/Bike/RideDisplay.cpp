#include "RideDisplay.h"
#include "RidgeBike.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Loadout/RidgeCatalog.h"
#include "Materials/MaterialInterface.h"
#include "Simulation/Common/SnowContact.h"

namespace RideDisplay
{
#if WITH_DEV_AUTOMATION_TESTS
    TFunction<bool(const ARidgeBike&)> Hold;
    TFunction<void(const ARidgeBike&,const FRidgeItem&,UObject*)> Observe;
#endif

    bool NeedsDetail(const FVector& Origin,TConstArrayView<FVector> Viewers,bool Held)
    {
        // Match the 12 m base view corridor, retain for 10% beyond it.
        for (const FVector& View : Viewers)
            if (FVector::DistSquared(Origin,View)<=FMath::Square(Held ? 1320. : 1200.)) return true;
        return false;
    }

    bool HasProxy(const ARidgeBike& Bike)
    {
        // Include inactive wheels, decks and bindings before either rig can
        // be selected. Compare with the class template, not a component count.
        TArray<UObject*> Templates;
        ARidgeBike::StaticClass()->GetDefaultObject()->GetDefaultSubobjects(Templates);
        TInlineComponentArray<UStaticMeshComponent*> Parts(&Bike);
        bool Found=false;
        for (auto* Object : Templates)
        {
            const auto* Shape=Cast<UStaticMeshComponent>(Object);
            if (!Shape) continue;
            const auto* Match=Parts.FindByPredicate([Shape](const UStaticMeshComponent* Part)
            {
                return IsValid(Part) && Part->GetFName()==Shape->GetFName();
            });
            if (!Match || !(*Match)->IsRegistered() || !IsValid(Shape->GetStaticMesh()) ||
                (*Match)->GetStaticMesh()!=Shape->GetStaticMesh() || !IsValid((*Match)->GetMaterial(0)) ||
                (*Match)->GetCollisionEnabled()!=ECollisionEnabled::NoCollision) return false;
            Found=true;
        }
        return Found;
    }

    bool Apply(ARidgeBike& Bike,const FRidgeItem& Item,UObject* Mesh)
    {
        const auto& S=Bike.GetBikeState();
        const auto Active=!S.SnowRig() ? ERidgeKind::Bike :
            S.Rig==ERideRig::Board ? ERidgeKind::Board : ERidgeKind::Skis;
        const bool Rider=Item.Kind==ERidgeKind::Rider;
        if (Item.bDisplayOnly || (!Rider && Item.Kind!=Active)) return false;
        // Both rigs are preassembled. Prioritize their render state even
        // when the optional mesh is pending or its request was cancelled.
        for (UActorComponent* Component : Bike.GetComponents())
            if (auto* Part=Cast<UStaticMeshComponent>(Component))
                Part->CheckPSOPrecachingAndBoostPriority();

        const bool Available=IsValid(Mesh);
        if (Available && (!Mesh->GetPathName().Equals(Item.Mesh,ESearchCase::CaseSensitive) ||
            (Rider ? !Mesh->IsA<USkeletalMesh>() : !Mesh->IsA<UStaticMesh>()))) return false;
#if WITH_DEV_AUTOMATION_TESTS
        if (Observe) Observe(Bike,Item,Mesh);
#endif
        // The v1 contract has presentation meshes only. A saddle/wheelbase
        // or a matching board length is insufficient to bind a rigid mesh
        // to moving pedals, separate ski frames or reversible bindings.
        if (Available && !Rider)
        {
            const FVector Size=CastChecked<UStaticMesh>(Mesh)->GetBoundingBox().GetSize();
            const bool Cycle=Item.Kind==ERidgeKind::Bike;
            const double Contact=Cycle ? 2.*BikeContact::HalfBase : 2.*SnowContact::HalfLength(S.Rig);
            const double Nominal=.1*(Cycle ? Item.WheelbaseMm : Item.LengthMm);
            UE_LOG(LogTemp,Display,TEXT("RideDisplay seat=%u step=%llu id=%s proxy=%s display_cm=%.3f,%.3f,%.3f contact_cm=%.3f nominal_cm=%.3f delta_cm=%.3f binding=preview-only"),
                Bike.GetSimulation().GetIdentity().Seat,Bike.DisplayStep(),*Item.Id,*Item.Anchors,
                Size.X,Size.Y,Size.Z,Contact,Nominal,Nominal-Contact);
        }
        return Available;
    }
}
