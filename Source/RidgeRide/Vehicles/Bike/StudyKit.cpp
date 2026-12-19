#include "RidgeBike.h"
#include "Launch/RidgeLaunch.h"

#if WITH_EDITOR
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

void ARidgeBike::FitStudyKit()
{
    const FString& Folder=FRidgeLaunch::Get().StudyKit;
    if (!Folder.StartsWith(TEXT("/Game/Developers/")) || Folder.Contains(TEXT(".."))) return;

    // A partial set must leave the fully animated proxy intact.
    const TCHAR* Names[] = { TEXT("Front"), TEXT("Rear"), TEXT("Crank"), TEXT("Chassis"),
        TEXT("Shell"), TEXT("Jersey"), TEXT("Shorts"), TEXT("Thigh"), TEXT("Shin"),
        TEXT("Boot"), TEXT("Sleeve"), TEXT("Cuff"), TEXT("Glove"), TEXT("Pedal") };
    TMap<FString, UStaticMesh*> Meshes;
    for (const TCHAR* Name : Names)
    {
        const FString Path = FString::Printf(TEXT("%s/SM_%s.SM_%s"), *Folder, Name, Name);
        auto* Mesh = LoadObject<UStaticMesh>(nullptr, *Path);
        if (!Mesh)
        {
            UE_LOG(LogTemp, Warning, TEXT("Study kit incomplete at %s"), *Path);
            return;
        }
        Meshes.Add(Name, Mesh);
    }
    auto Fit = [&](const TCHAR* Name, USceneComponent* Anchor, FVector Location = FVector::ZeroVector)
    {
        auto* Part = NewObject<UStaticMeshComponent>(this);
        Part->SetupAttachment(Anchor);
        Part->SetAbsolute(false, false, true);
        Part->SetRelativeLocation(Location);
        Part->SetStaticMesh(Meshes.FindChecked(Name));
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Part->SetCanEverAffectNavigation(false);
        Part->RegisterComponent();
        if (Anchor != BikeVisual) Anchor->SetHiddenInGame(true, false);
        return Part;
    };
    for (auto& Part : BikeParts) Part->SetHiddenInGame(true, false);
    for (int32 Side : {1, -1})
        StudyDrive.Add(Fit(Side > 0 ? TEXT("Front") : TEXT("Rear"), BikeVisual,
            FVector(Side * BikeContact::HalfBase, 0., BikeContact::Radius)));
    StudyDrive.Add(Fit(TEXT("Crank"), BikeVisual, FVector(-6., 0., 31.)));
    Fit(TEXT("Chassis"), BikeVisual);
    Fit(TEXT("Shell"), Helmet);
    Fit(TEXT("Jersey"), Torso);
    Fit(TEXT("Shorts"), Hips);
    for (int32 I = 0; I < 2; ++I)
    {
        Fit(TEXT("Thigh"), FootParts[I*3]);
        Fit(TEXT("Shin"), FootParts[I*3+1]);
        Fit(TEXT("Boot"), FootParts[I*3+2]);
        Fit(TEXT("Sleeve"), ArmParts[I*3]);
        Fit(TEXT("Cuff"), ArmParts[I*3+1]);
        Fit(TEXT("Glove"), ArmParts[I*3+2]);
        Fit(TEXT("Pedal"), Pedals[I]);
    }
    LookDistance = DesiredDistance = 550.;
    UE_LOG(LogTemp, Display, TEXT("Study kit fitted from %s"), *Folder);
}
#endif
