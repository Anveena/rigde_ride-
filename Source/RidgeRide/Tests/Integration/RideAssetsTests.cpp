#if WITH_DEV_AUTOMATION_TESTS
#include "RidgeClientInput.h"
#include "Engine/Engine.h"
#include "Loadout/RidgeCatalog.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "UI/Selection/RidgeModelPreview.h"
#include "UObject/UObjectIterator.h"
#include "Engine/StaticMesh.h"
#include "Engine/SkeletalMesh.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGearAssetsTest, "RidgeGear.Requests",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

class FGearCycle final : public IAutomationLatentCommand
{
    FAutomationTestBase& Test;
    FInputDeviceId Pad = INPUTDEVICEID_NONE;
    int32 Stage = 0, Round = 0;
    double Deadline = 0.;
    RideAssets::FTicket Old;
    TWeakObjectPtr<UObject> Released;
    FString Rows = TEXT("round,stage,world,roots,reads,meshes,rss,video\n");

    bool Fail(const TCHAR* Reason)
    {
        Test.AddError(FString::Printf(TEXT("Gear cycle %d phase %d: %s"), Round, Stage, Reason));
        return true;
    }

    void Record(const URidgeViewport& View)
    {
        uint64 Budget;
        const uint64 Video = RideVideoMemory(Budget);
        int32 Meshes = 0;
        for (ERidgeKind Kind : {ERidgeKind::Rider,ERidgeKind::Bike,ERidgeKind::Board,ERidgeKind::Skis})
            for (int32 I = 0; I < RidgeCatalog::Count(Kind); ++I)
                Meshes += FSoftObjectPath(RidgeCatalog::At(Kind,I).Mesh).ResolveObject() != nullptr;
        Rows += FString::Printf(TEXT("%d,%d,%llu,%d,%d,%d,%llu,%llu\n"), Round, Stage, FRideTravel::WorldId(),
            View.Assets->Count(), View.Assets->Reads, Meshes, uint64(FPlatformMemory::GetStats().UsedPhysical), Video);
        if (Stage == 0 || Stage == 6) Test.TestEqual(TEXT("Only the cover after collection"), Meshes, 0);
        if (Stage == 3) Test.TestEqual(TEXT("No unselected mesh after collection"), Meshes, 3);
    }

public:
    explicit FGearCycle(FAutomationTestBase& InTest) : Test(InTest) {}

    virtual bool Update() override
    {
        using namespace RideAssets;
        auto* V = Cast<URidgeViewport>(GEngine->GameViewport.Get());
        if (!V || !V->IsFrontEndActive() || !V->Assets) return Fail(TEXT("menu required"));
        auto& Pool = *V->Assets;
        if (Deadline && FPlatformTime::Seconds() > Deadline) return Fail(TEXT("request timeout"));
        auto Ready = [&](int32 Seat){ return V->PreviewReady[Seat] && Pool.Status(V->Tickets[Seat]) == EStatus::Ready; };
        auto& Mapper = IPlatformInputDeviceMapper::Get();
        auto Key = [&](FKey K){ RidgeClientInput::Press(*V, Mapper.GetDefaultInputDevice(), K); };
        auto Second = [&](FKey K){ RidgeClientInput::Press(*V, Pad, K); };
        const auto& Rider = RidgeCatalog::At(ERidgeKind::Rider, 0);
        if (Stage == 0)
        {
            if (!Deadline) Deadline = FPlatformTime::Seconds()+15.;
            if (!Ready(0)) return false;
            Record(*V);
            if (Pool.Count()!=1 || Pool.Reads!=1) return Fail(TEXT("cold menu read more than cover"));
            Pad = Mapper.AllocateNewInputDeviceId();
            Mapper.Internal_MapInputDeviceToUser(Pad, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
            for (FKey K : {EKeys::Enter,EKeys::Down,EKeys::Enter}) Key(K);
        }
        else if (Stage == 1)
        {
            Key(EKeys::Enter);
            Second(EKeys::Gamepad_Special_Right);
            if (Pool.Users(Rider.Mesh)!=2) return Fail(TEXT("shared rider count"));
            Old = V->Tickets[0];
            const int32 Reads = Pool.Reads;
            for (int32 I = 0; I < 40; ++I) Key(EKeys::Right);
            if (Pool.Reads != Reads || Pool.Status(Old)!=EStatus::Expired || Pool.Users(Rider.Mesh)!=2)
                return Fail(TEXT("rapid changes were not coalesced"));
        }
        else if (Stage == 2)
        {
            if (!Ready(0) || !Ready(1)) return false;
            if (!V->GetLivePreview(0,true) || V->GetLivePreview(0,true)==V->GetLivePreview(1,true) ||
                Pool.Get(Old,Rider.Mesh) || !Pool.Get(V->Tickets[1],Rider.Mesh)) return Fail(TEXT("stale or shared view"));
            Record(*V);
            Key(EKeys::Enter);
            Second(EKeys::Gamepad_FaceButton_Bottom);
            Old = V->Tickets[0];
            Pool.Pump();
            for (int32 I = 0; I < 9; ++I) Key(EKeys::Right);
            if (Pool.Status(Old)!=EStatus::Expired || V->GetLivePreview(0,false)) return Fail(TEXT("obsolete preview"));
        }
        else if (Stage == 3)
        {
            if (!Ready(0) || !Ready(1)) return false;
            const auto& First = V->Selections[0].EquipmentItem();
            const auto& Other = V->Selections[1].EquipmentItem();
            Released = Pool.Get(V->Tickets[0], First.Mesh);
            if (!Released.IsValid() || First.Id==Other.Id || Pool.Get(V->Tickets[1],First.Mesh) ||
                !Pool.Get(V->Tickets[1],Other.Mesh)) return Fail(TEXT("cross seat delivery"));
            CollectGarbage(RF_NoFlags);
            Record(*V);
            Key(EKeys::Enter);
            Key(EKeys::Enter);
            if (V->Selections[0].Stage!=ERidgeSelectionStage::Ready) return Fail(TEXT("confirm"));
            Key(EKeys::Escape);
            if (V->Selections[0].Stage!=ERidgeSelectionStage::Snow) return Fail(TEXT("cancel ready"));
            Key(EKeys::Up);
            Key(EKeys::X);
        }
        else if (Stage == 4)
        {
            if (!Ready(0) || !Ready(1)) return false;
            if (!V->CardSheet(0) || V->CardSheet(1)) return Fail(TEXT("isolated cards"));
            Record(*V);
            Key(EKeys::Escape);
            Key(EKeys::Escape);
            for (int32 I = 0; I < 9; ++I) Key(EKeys::Left);
            Key(EKeys::Escape);
            Key(EKeys::Escape);
            if (Pool.Count()!=1 || Pool.Users(Rider.Mesh)) return Fail(TEXT("returned with roots"));
        }
        else if (Stage == 5)
        {
            if (!Ready(0) || IsAsyncLoading()) return false;
            Record(*V);
            CollectGarbage(RF_NoFlags);
        }
        else
        {
            if (IsAsyncLoading()) return false;
            CollectGarbage(RF_NoFlags);
            Record(*V);
            if (Released.IsValid()) return Fail(TEXT("retained after GC"));
            if (++Round==5)
            {
                if (!FFileHelper::SaveStringToFile(Rows, *(RidgeTestOutput::Directory()/TEXT("gear-cycle.csv")),
                    FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)) return Fail(TEXT("report"));
                return true;
            }
            Stage=0;
        }
        ++Stage;
        Deadline = FPlatformTime::Seconds()+15.;
        return false;
    }
};

bool FGearAssetsTest::RunTest(const FString&)
{
    using namespace RideAssets;
    FPool Low(1,{0,0});
    const FRequest Cover{TEXT("fault"),{{Cards,EKind::Texture}}};
    TestTrue(TEXT("Cannot start an over-budget read"), Low.Status(Low.Select(0,Cover))==EStatus::Failed &&
        !Low.Reads && !Low.Count());
    FPool Other(2,{128ll<<20,128ll<<20});
    const FRequest Wrong{TEXT("wrong-class"),{{Cards,EKind::Equipment}}};
    const auto Ticket = Other.Select(0,Wrong);
    TestTrue(TEXT("Duplicate request"), Ticket==Other.Select(0,Wrong) && Other.Users(Cards)==1);
    TestTrue(TEXT("Wrong world"), Other.Status({1,Ticket.Generation,0})==EStatus::Expired);
    Other.Pump();
    Other.Drop(0);
    TestTrue(TEXT("Cancelled ticket"), Other.Status(Ticket)==EStatus::Expired && !Other.Count());
    auto Bad = MakeShared<FPool>(3,FRideMemoryBudget{128ll<<20,128ll<<20});
    const auto Invalid = Bad->Select(1,Wrong);
    ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(([=,this]
    {
        Bad->Pump();
        if (Bad->Status(Invalid)==EStatus::Pending) return false;
        TestTrue(TEXT("Unexpected class never published"), Bad->Status(Invalid)==EStatus::Failed && !Bad->Get(Invalid,Cards));
        return true;
    })));
    ADD_LATENT_AUTOMATION_COMMAND(FGearCycle(*this));
    return true;
}
#endif
