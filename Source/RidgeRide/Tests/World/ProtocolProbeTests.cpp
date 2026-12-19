#if WITH_DEV_AUTOMATION_TESTS && PLATFORM_WINDOWS && UE_BUILD_DEVELOPMENT
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

// UBT compiles the generated unit only here, outside the shipping and gameplay paths.
THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/tree_probe.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace RidgeProtocolProbe
{
    using ridge::probe::TreeProbe;
    enum class EResult { Valid, Wire, Major, Definition, Count, Duplicate, Coordinate };

    EResult Decode(const TArray<uint8>& Bytes, TreeProbe& Value)
    {
        if (Bytes.IsEmpty() || Bytes.Num()>65536 || !Value.ParseFromArray(Bytes.GetData(),Bytes.Num()))
            return EResult::Wire;
        if (Value.schema_major()!=1) return EResult::Major;
        if (Value.definition_id().empty()) return EResult::Definition;
        if (Value.placements_size()!=2) return EResult::Count;
        for (const auto& P : Value.placements())
        {
            if (P.instance_id().empty() || P.definition_id()!=Value.definition_id()) return EResult::Definition;
            if (!FMath::IsFinite(P.x_m()) || !FMath::IsFinite(P.y_m()) ||
                !FMath::IsFinite(P.z_m()) || !FMath::IsFinite(P.yaw_deg())) return EResult::Coordinate;
        }
        if (Value.placements(0).instance_id()==Value.placements(1).instance_id()) return EResult::Duplicate;
        return EResult::Valid;
    }

    bool Write(const FString& Path,const TreeProbe& Value)
    {
        TArray<uint8> Bytes;
        Bytes.SetNumUninitialized(int32(Value.ByteSizeLong()));
        return Value.SerializeToArray(Bytes.GetData(),Bytes.Num()) && FFileHelper::SaveArrayToFile(Bytes,*Path);
    }
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRidgeProtocolTest,"RidgeRide.Protocol.TreeProbe",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FRidgeProtocolTest::RunTest(const FString&)
{
    using namespace RidgeProtocolProbe;
    const FString Folder=FPaths::ProjectSavedDir()/TEXT("Temp/Protocol");
    const auto Read=[&](const TCHAR* Name,EResult Expected,TreeProbe& Value)
    {
        const FString Path=Folder/(FString(Name)+TEXT(".pb"));
        TArray<uint8> Bytes;
        if (!TestTrue(*Path,FFileHelper::LoadFileToArray(Bytes,*Path))) return false;
        const auto Result=Decode(Bytes,Value);
        AddInfo(FString::Printf(TEXT("Probe %s bytes=%d result=%d"),Name,Bytes.Num(),int32(Result)));
        return TestEqual(Name,int32(Result),int32(Expected));
    };
    for (const TCHAR* Name : {TEXT("python"),TEXT("future")})
    {
        TreeProbe Value;
        if (!Read(Name,EResult::Valid,Value)) return false;
        const auto& A=Value.placements(0);
        const auto& B=Value.placements(1);
        TestTrue(TEXT("Tree definition and instance references"),Value.definition_id()=="spruce" &&
            A.instance_id()=="tree-A" && B.instance_id()=="tree-B");
        TestTrue(TEXT("Default and absent"),A.x_m()==0. && A.y_m()==-1.25 && A.z_m()==0. &&
            !A.has_yaw_deg() && A.yaw_deg()==0.);
        TestTrue(TEXT("Explicit zero and coordinates"),B.x_m()==123.5 && B.y_m()==0. && B.z_m()==3.75 &&
            B.has_yaw_deg() && B.yaw_deg()==0.);
        TestTrue(TEXT("Reserialize including unknown fields"),Write(Folder/(FString(Name)+TEXT("-echo.pb")),Value));
    }

    struct FCase { const TCHAR* Name; EResult Expected; };
    const FCase Cases[]={
        {TEXT("duplicate"),EResult::Duplicate}, {TEXT("wrong-major"),EResult::Major},
        {TEXT("missing-major"),EResult::Major}, {TEXT("reference"),EResult::Definition},
        {TEXT("nonfinite"),EResult::Coordinate}, {TEXT("count"),EResult::Count},
        {TEXT("corrupt"),EResult::Wire}, {TEXT("truncated"),EResult::Wire}
    };
    for (const FCase& Case : Cases)
    {
        TreeProbe Value;
        if (!Read(Case.Name,Case.Expected,Value)) return false;
    }

    // Author a distinct message. Echoing Python input alone would not verify the reverse path.
    TreeProbe Output;
    Output.set_schema_major(1);
    Output.set_definition_id("spruce");
    auto* First=Output.add_placements();
    First->set_definition_id(Output.definition_id());
    First->set_instance_id("cpp-A");
    First->set_x_m(-12.125);
    First->set_yaw_deg(0.);
    auto* Second=Output.add_placements();
    Second->set_definition_id(Output.definition_id());
    Second->set_instance_id("cpp-B");
    Second->set_y_m(9.25);
    Second->set_z_m(-2.5);
    return TestTrue(TEXT("C++ to Python"),Write(Folder/TEXT("cpp.pb"),Output));
}
#endif
