#if WITH_DEV_AUTOMATION_TESTS && UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "World/Protocol/ObjectAssembly.h"
#include "World/Protocol/RuntimeMessages.h"
#include "World/Protocol/SpatialStore.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/partition_probe.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialReadTest,"RidgeRide.Protocol.Partition",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FSpatialReadTest::RunTest(const FString&)
{
    using namespace WorldMessages;
    const FString Root=FPaths::ProjectSavedDir()/TEXT("Temp/Partition");
    TArray<uint8> Bytes;
    ridge::probe::SpatialSuite Suite;
    if (!FFileHelper::LoadFileToArray(Bytes,*(Root/TEXT("suite.pb"))) ||
        !Suite.ParseFromArray(Bytes.GetData(),Bytes.Num()) || !Suite.cases_size()) return false;
    for (const auto& Case : Suite.cases())
    {
        if (!ObjectAssembly::ObjectId(Case.folder())) return false;
        const FString Folder=Root/UTF8_TO_TCHAR(Case.folder().c_str());
        FString Error;
        const double Start=FPlatformTime::Seconds();
        TSharedPtr<const FSpatialStore> Store;
        if (Case.folder()=="Active") Store=FRideWorld::Get().Partition;
        else
        {
            FCatalog Catalog;
            if (!Catalog.Load(Folder,false,Error)) { AddError(Error); return false; }
            auto* Entry=Catalog.Scenes.FindByPredicate([](const WorldMessages::FScene& S){return S.Id==TEXT("CollisionLab");});
            if (!Entry) return false;
            if (Catalog.ReadWorld(Folder,*Entry,Error)) Store=Entry->World.Partition;
        }
        const double OpenMs=(FPlatformTime::Seconds()-Start)*1000.;
        UE_LOG(LogTemp,Display,TEXT("SpatialOpen case=%s ms=%.6f error=%s"),UTF8_TO_TCHAR(Case.folder().c_str()),OpenMs,*Error);
        if (!Case.rejection().empty())
        {
            if (Store || !Error.Contains(UTF8_TO_TCHAR(Case.rejection().c_str()))) return false;
            continue;
        }
        if (!Store || !Case.queries_size()) { AddError(TEXT("Missing partition ")+Error); return false; }
        for (const auto& Query : Case.queries())
        {
            if (!ObjectAssembly::ObjectId(Query.id())) return false;
            TArray<FBox> Boxes;
            for (const auto& B : Query.boxes())
            {
                FVector Lo,Hi;
                if (!ObjectAssembly::Triple(B.lo(),Lo) || !ObjectAssembly::Triple(B.hi(),Hi)) return false;
                Boxes.Emplace(Lo,Hi);
            }
            ridge::probe::RegionResult Result;
            FRegion Region;
            const double Begin=FPlatformTime::Seconds();
            bool Ok=Store->Read(Boxes,Region,Error,Query.layer());
            Result.set_read_ms((FPlatformTime::Seconds()-Begin)*1000.);
            if (Ok!=Region.Ready || (!Ok && Region.Hits.Num())) return false;
            Result.set_before_names(Region.Reads.Num());
            TMap<uint64,FString> Names;
            if (Ok && Query.names())
            {
                TArray<uint64> Ids;
                for (const auto& Hit : Region.Hits) Ids.Add(Hit.Id);
                Ok=Store->Names(Ids,Names,Region.Reads,Error);
                if (!Ok && Names.Num()) return false;
            }
            if (Ok!=Query.rejection().empty() || (!Ok && !Error.Contains(UTF8_TO_TCHAR(Query.rejection().c_str()))))
            {
                AddError(Folder+TEXT(" ")+UTF8_TO_TCHAR(Query.id().c_str())+TEXT(" ")+Error);
                return false;
            }
            Result.set_error(TCHAR_TO_UTF8(*Error));
            for (const auto& R : Region.Reads)
            {
                auto* Row=Result.add_reads();
                Row->set_page(R.Page);
                Row->set_offset(R.Offset);
                Row->set_length(R.Length);
            }
            TSet<const ridge::runtime::Shape*> Seen;
            if (Ok) for (const auto& Hit : Region.Hits)
            {
                const auto* Shape=Hit.Definition.Get();
                if (Hit.Part!=Shape->part().stable_id()) return false;
                if (!Seen.Contains(Shape))
                {
                    Seen.Add(Shape);
                    *Result.add_shapes()=*Shape;
                }
                auto* Item=Result.add_items();
                Item->set_definition_id(Shape->id());
                Item->set_stable_id(Hit.Id);
                if (Query.names()) Item->set_id(TCHAR_TO_UTF8(*Names.FindChecked(Hit.Id)));
                Item->set_yaw_deg(Hit.Yaw);
                for (double V : {Hit.Position.X,Hit.Position.Y,Hit.Position.Z}) Item->add_position_cm(V);
                Result.set_candidates(Result.candidates()+Hit.CandidateTriangles.Num());
                if (Region.Hits.Num()==1)
                    for (int32 Face : Hit.CandidateTriangles) Result.add_single_candidates(Face);
            }
            Bytes.SetNumUninitialized(int32(Result.ByteSizeLong()));
            const FString Output=Folder/(FString(UTF8_TO_TCHAR(Query.id().c_str()))+TEXT(".result.pb"));
            if (!Result.SerializeToArray(Bytes.GetData(),Bytes.Num()) || !FFileHelper::SaveArrayToFile(Bytes,*Output)) return false;
        }
    }
    return true;
}
#endif
