#include "RidgeGameMode.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "World/Terrain/RideSurface.h"
#include "Launch/RidgeLaunch.h"
#include "Engine/World.h"
#include "Vehicles/Bike/RidgeBike.h"

using RidePractice::ELayout;
using RidePractice::EGroup;

void ARidgeGameMode::CuePracticePartner(double Time)
{
    if (Partners.IsEmpty() || !Partners[0].IsValid()) return;
    const auto& Drill = RidePractice::Describe(PracticeMode);
    if (Drill.SideStrike())
    {
        const auto Side = Drill.StrikeRight(0) ? ERideAction::AttackLeft : ERideAction::AttackRight;
        Partners[0]->SubmitInput({Time, Side, 1.f});
    }
    else if (Drill.Group == EGroup::Range && GetGameInstance()->GetLocalPlayers().Num() == 1)
    {
        Partners[0]->SubmitInput({Time, ERideAction::Toss, 1.f});
    }
}

void ARidgeGameMode::CyclePractice(EGroup Group)
{
    if (Clock.Running() && !Riders.IsEmpty()) SetPractice(RidePractice::Next(PracticeMode, Group));
}

void ARidgeGameMode::CycleContactPractice(bool bRange)
{
    CyclePractice(bRange ? EGroup::Range : EGroup::Contact);
}

void ARidgeGameMode::CycleStylePractice() { CyclePractice(EGroup::Style); }
void ARidgeGameMode::CycleImpactPractice() { CyclePractice(EGroup::Impact); }
void ARidgeGameMode::CycleRecoveryPractice() { CyclePractice(EGroup::Recovery); }

void ARidgeGameMode::LabKey(const FKey& Key)
{
    if (!FRidgeLaunch::Get().LabTools() || (!Clock.Running() && Key!=EKeys::R) || Riders.IsEmpty()) return;
    const auto& Course=RideSurface::Course();
    if (Key == EKeys::F1)
    {
        if (Course.Straights.IsEmpty()) return;
        Lab.Jump = INDEX_NONE;
        Lab.Straight = (Lab.Straight + 1) % Course.Straights.Num();
    }
    else if (Key == EKeys::F2)
    {
        if (Course.Ramps.IsEmpty()) return;
        Lab.Straight = INDEX_NONE;
        Lab.Jump = (Lab.Jump + 1) % Course.Ramps.Num();
    }
    else if (Key == EKeys::F3)
        Lab.Level = (Lab.Level + 1) % 3;
    else if (Key == EKeys::LeftBracket)
        Lab.GravityIndex = (Lab.GravityIndex + 1) % UE_ARRAY_COUNT(RidePractice::Gravity);
    else if (Key == EKeys::RightBracket)
        Lab.DragIndex = (Lab.DragIndex + 1) % UE_ARRAY_COUNT(RidePractice::Drag);
    else if (Key == EKeys::BackSpace)
        Lab.GravityIndex = Lab.DragIndex = Lab.Level = 0;
    SetPractice(Key == EKeys::F1 || Key == EKeys::F2 ? ELayout::Free : PracticeMode);
}

void ARidgeGameMode::SetPractice(ELayout Layout)
{
    ClearPracticeActors();
    PracticeMode = Layout;
    const auto& Drill = RidePractice::Describe(Layout);
    if (FRidgeLaunch::Get().LabTools() && Layout != ELayout::Free) Lab.Jump = Lab.Straight = INDEX_NONE;
    if (TrainingLaneMaterial)
    {
        TrainingLaneMaterial->SetVectorParameterValue(TEXT("Color"),
            Drill.Group == EGroup::Style ? FLinearColor(.52f,.71f,.9f) : FLinearColor(.095f,.12f,.155f));
    }
    SpawnPracticePartners(Drill.RiderCount());
    PlacePracticeRiders(Drill);
    BeginRidePrototype();
    if (Layout == ELayout::Fall || Layout == ELayout::Helmet)
    {
        Riders[0]->SubmitInput({Clock.StartTime(), Layout == ELayout::Fall ? ERideAction::PreviewFall : ERideAction::PreviewHelmet, 1.f});
    }
}

void ARidgeGameMode::ClearPracticeActors()
{
    for (const auto& Partner : Partners)
    {
        Riders.Remove(Partner);
        if (Partner.IsValid())
        {
            Partner->Destroy();
        }
    }
    Partners.Reset();
    if (FirstPracticeBranch != INDEX_NONE)
    {
        for (auto& Part : PracticeTree)
        {
            if (Part.IsValid()) Part->Destroy();
        }
        PracticeTree.Reset();
        Branches.SetNum(FirstPracticeBranch);
        FirstPracticeBranch = INDEX_NONE;
    }
}

void ARidgeGameMode::SpawnPracticePartners(int32 Count)
{
    while (Riders.Num() < Count)
    {
        const FVector Origin(0, Riders.Num() == 1 ? 46 : -46, 0);
        ARidgeBike* Partner = GetWorld()->SpawnActor<ARidgeBike>(Origin, FRotator::ZeroRotator);
        if (!Partner)
        {
            break;
        }
        Partner->AddTickPrerequisiteActor(this);
        const bool Right=Origin.Y>0.;
        const uint64 Key=Right ? 201 : 202;
        Partner->GetSimulation().SetIdentity({Key,1000+Key,Right ? 2u : 3u,++PracticeGeneration});
        Partners.Add(Partner);
        Riders.Add(Partner);
    }
}

void ARidgeGameMode::PlacePracticeRiders(const RidePractice::FLayout& Drill)
{
    const auto& Config=FRidgeLaunch::Get();
    const FVector OriginPoint=RideSurface::Start(0.);
    const FRotator Heading(0.,RideSurface::StartYaw(),0.);
    auto Place=[&](FVector Point)
    {
        FVector P=OriginPoint+Heading.RotateVector(Point);
        P.Z=RideSurface::Sample(P.X,P.Y).Height;
        return P;
    };
    const double StartX = Config.LabTools() && Drill.Id == ELayout::Free ? Lab.StartX() : Drill.StartX(RideSurface::Course());
    if (Drill.TreeAhead > 0.)
    {
        const double X = StartX + Drill.TreeAhead;
        FirstPracticeBranch = Branches.Num();
        AddPracticeTree(Place(FVector(X, Drill.TreeY, 0.)));
    }
    for (int32 I = 0; I < Riders.Num(); ++I)
    {
        const double Sign = I == 0 ? -1. : 1.;
        FVector Start(StartX, Sign * 190, 0.);
        if (Drill.SideStrike())
        {
            Start.Y = Sign * (Drill.Id == ELayout::StrikeRight ? 46. : -46.);
        }
        else if (Drill.Id == ELayout::BikeContact)
        {
            Start = FVector(I == 0 ? 0 : 360, 0, 0);
        }
        else if (Drill.Group == EGroup::Range)
        {
            Start = I == 0 ? FVector::ZeroVector : (I == 1 ? FVector(620,180,0) : FVector(950,-480,0));
            if (Drill.Id == ELayout::LongRange && I != 0) Start.X += 700;
        }
        Riders[I]->SetActorLocationAndRotation(Place(Start), Heading);
    }
}
