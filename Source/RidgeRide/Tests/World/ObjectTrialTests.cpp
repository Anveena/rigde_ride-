#if WITH_DEV_AUTOMATION_TESTS && UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
#include "ObjectTrial.h"
#include "World/Protocol/ObjectAssembly.h"
#include "Debug/RideBaseline.h"
#include "World/Terrain/WorldDefinition.h"
#include "Dom/JsonObject.h"
#include "HAL/FileManager.h"
#include "Misc/AutomationTest.h"
#include "Misc/Crc.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#include <limits>

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/object_trial.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace ObjectTrial
{
    namespace Wire = ridge::trial;

    // B/C/D exist only in isolated Development test profiles, outside the map directory.
    using namespace ObjectAssembly;
    using FRows=TArray<TSharedPtr<FJsonValue>>;

    struct FAssemblyTrial : FAssembly
    {
        explicit FAssemblyTrial(FRideWorld& InWorld) : FAssembly(InWorld) { Remaining=MaxBytes*4; }

        bool Json(const FJsonObject& Root)
        {
            const FRows *Defs=nullptr,*Items=nullptr;
            FString Units;
            int32 Major,Count;
            if (!Root.TryGetNumberField(TEXT("major"),Major) || Major!=1 ||
                !Root.TryGetStringField(TEXT("units"),Units) || Units!=TEXT("cm_deg") ||
                !Root.TryGetArrayField(TEXT("definitions"),Defs) || Defs->Num()>1024 ||
                !Root.TryGetArrayField(TEXT("items"),Items) || Items->Num()>MaxInstances ||
                !Root.TryGetNumberField(TEXT("total"),Count) || Items->Num()!=Count) return false;
            for (const auto& Row : *Defs)
            {
                const TSharedPtr<FJsonObject>* Obj=nullptr;
                FString Key;
                const FRows* Views=nullptr;
                FContactScene Temp;
                Temp.Materials=World.Contacts.Materials;
                if (!Row->TryGetObject(Obj) || !(*Obj)->TryGetStringField(TEXT("id"),Key) ||
                    Key.IsEmpty() || Key.Len()>96 || Definitions.Contains(FName(*Key)) ||
                    !Temp.ReadBodies(**Obj) || !(*Obj)->TryGetArrayField(TEXT("visuals"),Views)) return false;
                auto& Def=Definitions.Add(FName(*Key));
                Def.Parts=MoveTemp(Temp.Bodies);
                for (const auto& View : *Views)
                {
                    const TSharedPtr<FJsonObject>* V=nullptr;
                    if (!View->TryGetObject(V) || !Def.Visuals.AddDefaulted_GetRef().Read(**V,World.Contacts)) return false;
                }
            }
            World.Contacts.Instances.Reset();
            World.Contacts.Labels.Reset();
            // Trial C/D also encode the empty control explicitly. Production omits its directory.
            if (Count==0) return Definitions.IsEmpty();
            if (!Reserve(Count)) return false;
            for (const auto& Row : *Items)
            {
                const TSharedPtr<FJsonObject>* Obj=nullptr;
                FString Id,Key;
                FVector P;
                double Yaw;
                const FRows* XYZ=nullptr;
                if (!Row->TryGetObject(Obj) || !(*Obj)->TryGetStringField(TEXT("id"),Id) ||
                    !(*Obj)->TryGetStringField(TEXT("object"),Key) || Id.Len()>96 || Key.Len()>96 ||
                    !(*Obj)->TryGetNumberField(TEXT("yaw"),Yaw) || !(*Obj)->TryGetArrayField(TEXT("cm"),XYZ) ||
                    XYZ->Num()!=3 || !(*XYZ)[0]->TryGetNumber(P.X) || !(*XYZ)[1]->TryGetNumber(P.Y) ||
                    !(*XYZ)[2]->TryGetNumber(P.Z) || !Place(TCHAR_TO_UTF8(*Id),FName(*Key),P,Yaw)) return false;
            }
            return true;
        }

        bool Shared(const Wire::Directory& D,TConstArrayView<uint8> Bytes)
        {
            if (D.major()!=1 || D.units()!="cm_deg" || !D.has_total() || D.total()>MaxInstances ||
                D.definitions_size()>1024 || D.blocks_size()>MaxInstances) return false;
            if (D.has_inline_block())
            {
                if (!Bytes.IsEmpty() || D.blocks_size()>1 || D.total()>256 ||
                    D.inline_block().size()>MaxBlock) return false;
                Bytes=TConstArrayView<uint8>(reinterpret_cast<const uint8*>(D.inline_block().data()),
                                             int32(D.inline_block().size()));
            }
            for (const auto& Entry : D.definitions())
            {
                if (!ValidId(Entry.id())) return false;
                const FName Key(UTF8_TO_TCHAR(Entry.id().c_str()));
                if (Key.IsNone() || Definitions.Contains(Key)) return false;
                auto& Def=Definitions.Add(Key);
                for (const auto& P : Entry.parts())
                    if (P.id()!=Entry.id() || !Body(P,World.Contacts,Def.Parts.AddDefaulted_GetRef())) return false;
                for (const auto& V : Entry.visuals())
                    if (V.id()!=Entry.id() || !Visual(V,Def.Visuals.AddDefaulted_GetRef(),World.Contacts)) return false;
            }
            World.Contacts.Instances.Reset();
            World.Contacts.Labels.Reset();
            if (!D.total()) return Definitions.IsEmpty() && !D.blocks_size() && Bytes.IsEmpty();
            if (!Reserve(int32(D.total()))) return false;
            uint64 Offset=0;
            for (int32 I=0;I<D.blocks_size();++I)
            {
                const auto& B=D.blocks(I);
                if (!B.has_offset() || B.offset()!=Offset || !B.length() || B.length()>MaxBlock ||
                    !B.count() || B.count()>4096 || Offset+B.length()>uint64(Bytes.Num())) return false;
                Wire::InstanceChunk Chunk;
                {
                    RIDGE_PHASE(Parse);
                    const uint8* Start=Bytes.GetData()+Offset;
                    if (FCrc::MemCrc32(Start,B.length())!=B.crc32() ||
                        !Chunk.ParseFromArray(Start,int32(B.length()))) return false;
                }
                if (Chunk.major()!=1 || !Chunk.has_ordinal() || Chunk.ordinal()!=uint32(I) ||
                    uint32(Chunk.items_size())!=B.count()) return false;
                for (const auto& Item : Chunk.items())
                {
                    FVector P;
                    if (!ValidId(Item.id()) || !ValidId(Item.definition_id()) || !Item.has_yaw_deg() ||
                        !Triple(Item.position_cm(),P) ||
                        !Place(Item.id(),FName(UTF8_TO_TCHAR(Item.definition_id().c_str())),
                               P,Item.yaw_deg())) return false;
                }
                Offset+=B.length();
            }
            return Offset==uint64(Bytes.Num()) && uint32(World.Contacts.Instances.Num())==D.total();
        }
    };

    bool ReadBytes(const FString& File,TArray<uint8>& Bytes)
    {
        RIDGE_PHASE(Read);
        const int64 Size=IFileManager::Get().FileSize(*File);
        return Size>=0 && Size<=MaxBytes && FFileHelper::LoadFileToArray(Bytes,*File) && Bytes.Num()==Size;
    }

    template<class T> bool ReadMessage(const FString& File,T& Message)
    {
        TArray<uint8> Bytes;
        if (!ReadBytes(File,Bytes) || !Bytes.Num()) return false;
        RIDGE_PHASE(Parse);
        return Message.ParseFromArray(Bytes.GetData(),Bytes.Num());
    }

    static TCHAR Variant='A';

    TOptional<bool> Load(FRideWorld& World)
    {
        const FString Root=FPaths::ProjectSavedDir()/TEXT("Temp/ObjectTrial");
        auto& Files=IFileManager::Get();
        if (!Files.DirectoryExists(*Root)) return {};
        const bool Expanded=Files.FileExists(*(Root/TEXT("expanded.pb")));
        const bool Legacy=Files.FileExists(*(Root/TEXT("expanded.json")));
        const bool Json=Files.FileExists(*(Root/TEXT("shared.json")));
        const bool Shared=Files.FileExists(*(Root/TEXT("directory.pb")));
        if (int32(Legacy)+int32(Expanded)+int32(Json)+int32(Shared)!=1) return false;
        if (Expanded)
        {
            Variant='B';
            Wire::Expanded Data;
            if (!ReadMessage(Root/TEXT("expanded.pb"),Data) || Data.major()!=1 ||
                Data.bodies_size()>MaxInstances*16 || Data.visuals_size()>MaxInstances*16) return false;
            World.Contacts.Bodies.Reserve(Data.bodies_size());
            World.Visuals.Reserve(Data.visuals_size());
            for (const auto& P : Data.bodies())
            {
                FContactBody V;
                if (!Body(P,World.Contacts,V) || !World.Contacts.AddBody(MoveTemp(V))) return false;
            }
            for (const auto& V : Data.visuals())
                if (!Visual(V,World.Visuals.AddDefaulted_GetRef(),World.Contacts)) return false;
            return true;
        }
        FAssemblyTrial Assembly(World);
        if (Json || Legacy)
        {
            Variant=Legacy?'A':'C';
            FString Text;
            {
                RIDGE_PHASE(Read);
                const FString File=Root/(Legacy?TEXT("expanded.json"):TEXT("shared.json"));
                if (Files.FileSize(*File)>MaxBytes || !FFileHelper::LoadFileToString(Text,*File)) return false;
            }
            TSharedPtr<FJsonObject> Data;
            {
                RIDGE_PHASE(Parse);
                if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Data)) return false;
            }
            if (!Legacy) return Assembly.Json(*Data);
            const TArray<TSharedPtr<FJsonValue>>* Views=nullptr;
            if (!World.Contacts.ReadBodies(*Data) || !Data->TryGetArrayField(TEXT("visuals"),Views)) return false;
            for (const auto& Row : *Views)
            {
                const TSharedPtr<FJsonObject>* V=nullptr;
                if (!Row->TryGetObject(V) || !World.Visuals.AddDefaulted_GetRef().Read(**V,World.Contacts)) return false;
            }
            return true;
        }
        Variant='D';
        Wire::Directory Index;
        TArray<uint8> Payload;
        if (!ReadMessage(Root/TEXT("directory.pb"),Index)) return false;
        const FString Stream=Root/TEXT("instances.pb");
        if (Index.has_inline_block())
        {
            if (Files.FileExists(*Stream)) return false;
        }
        else if (!ReadBytes(Stream,Payload)) return false;
        return Assembly.Shared(Index,Payload);
    }
}

// Emit the independent native values after the last memory sample. No protocol serialization here.
struct FObjectTrialAudit
{
    static void Write(const FRideWorld& World,const FString& Path)
    {
        const auto& Scene=World.Contacts;
        TArray<FString> Rows;
        auto Vector=[](const FVector& P)
        {
            return FString::Printf(TEXT(" %.17g %.17g %.17g"),P.X==0.?0.:P.X,P.Y==0.?0.:P.Y,P.Z==0.?0.:P.Z);
        };
        auto Geometry=[&](const FContactMesh& M)
        {
            FString Record;
            for (const FVector& V : M.Points) Record+=Vector(V);
            Record+=TEXT(" |");
            for (int32 I : M.Indices) Record+=FString::Printf(TEXT(" %d"),I);
            return Record;
        };
        for (const auto& V : World.Visuals)
            Rows.Add(FString::Printf(TEXT("%s V %s %.17g"),*Scene.Label(V.Id).ToLower(),*V.Mesh,V.Yaw)
                     +Vector(V.Origin)+Vector(V.Size)+Vector(V.Color)+Geometry(V.Panel));
        for (int32 I=0;I<Scene.Bodies.Num();++I)
        {
            const auto& B=Scene.Bodies[I];
            const auto& Material=Scene.Materials[B.Material];
            Rows.Add(FString::Printf(TEXT("%s B %d %d %s %.17g %.17g %.17g %.17g"),*Scene.Label(B.Id).ToLower(),
                I,int32(B.Role),*Material.Name.ToString().ToLower(),Material.Resistance,Material.Grip,
                Material.Hardness,Material.DragPerM)+Geometry(B));
            FVector P=B.Bounds.GetCenter();
            for (double Z : {B.Bounds.Min.Z-1., B.Bounds.Max.Z+1.})
            {
                P.Z=Z;
                double H=-4000001.;
                FVector2D G=FVector2D::ZeroVector;
                const int32 Found=Scene.Support(P,H,G);
                Rows.Add(FString::Printf(TEXT("%s S %d %d"),*Scene.Label(B.Id).ToLower(),I,Found)+Vector(P)+Vector({H,G.X,G.Y}));
            }
        }
        for (const auto& Cell : Scene.Cells)
        {
            FString Row=FString::Printf(TEXT("@ %d %d"),Cell.Key.X,Cell.Key.Y);
            // The audit retains the original complete five-metre cell membership.
            TArray<int32> Members=Cell.Value.Supports;
            Members.Append(Cell.Value.Solids);
            Members.Append(Cell.Value.Volumes);
            Members.Sort();
            for (int32 I : Members) Row+=FString::Printf(TEXT(" %d"),I);
            Rows.Add(MoveTemp(Row));
        }
        Rows.Sort();
        if (!FFileHelper::SaveStringToFile(FString::Printf(TEXT("%c\n"),ObjectTrial::Variant)+FString::Join(Rows,TEXT("\n")),
                *(Path/TEXT("native.txt")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
            UE_LOG(LogTemp,Error,TEXT("Cannot write native object audit"));
    }
};

void ObjectTrial::Audit(const FString& Path)
{
    // Above the legacy trial limit, avoid allocating a text copy of every expanded triangle.
    // Hash each native placement in order, after the memory sample, without the render proxy.
    const auto& W=FRideWorld::Get();
    if (W.Contacts.Bodies.Num()>ObjectAssembly::MaxInstances || W.Visuals.Num()>ObjectAssembly::MaxInstances)
    {
        uint32 Hash=0;
        auto Add=[&](const auto& Value) { Hash=FCrc::MemCrc32(&Value,sizeof(Value),Hash); };
        for (const auto& B : W.Contacts.Bodies)
        {
            Hash=FCrc::StrCrc32(*W.Contacts.Label(B.Id),Hash);
            Add(B.Role); Add(B.Material);
            Hash=FCrc::MemCrc32(B.Points.GetData(),B.Points.Num()*sizeof(FVector),Hash);
            Hash=FCrc::MemCrc32(B.Indices.GetData(),B.Indices.Num()*sizeof(int32),Hash);
        }
        for (const auto& V : W.Visuals)
        {
            Hash=FCrc::StrCrc32(*W.Contacts.Label(V.Id),Hash);
            Hash=FCrc::StrCrc32(*V.Mesh,Hash);
            Add(V.Origin); Add(V.Size); Add(V.Yaw);
        }
        const FString Summary=FString::Printf(TEXT("%d,%d,%08x\n"),W.Contacts.Bodies.Num(),W.Visuals.Num(),Hash);
        if (!FFileHelper::SaveStringToFile(Summary,*(Path/TEXT("scale-native.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
            UE_LOG(LogTemp,Error,TEXT("Cannot save scale audit"));
        return;
    }
    FObjectTrialAudit::Write(FRideWorld::Get(),Path);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FObjectBlocksTest,"RidgeRide.Protocol.ObjectBlocks",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)
bool FObjectBlocksTest::RunTest(const FString&)
{
    using namespace ObjectTrial;
    Wire::Directory Base;
    Base.set_major(1);
    Base.set_units("cm_deg");
    Base.set_total(2);
    Base.add_definitions()->set_id("test");
    auto Run=[](Wire::Directory D,bool Duplicate=false,bool Yaw=true)
    {
        TArray<uint8> Payload;
        for (int32 I=0;I<2;++I)
        {
            Wire::InstanceChunk C;
            C.set_major(1);
            C.set_ordinal(I);
            auto* Item=C.add_items();
            Item->set_id(I && !Duplicate ? "two" : "one");
            Item->set_definition_id("test");
            for (int32 J=0;J<3;++J) Item->add_position_cm(0.);
            if (Yaw) Item->set_yaw_deg(0.);
            const auto Bytes=C.SerializeAsString();
            auto* B=D.add_blocks();
            B->set_offset(Payload.Num());
            B->set_count(1);
            B->set_length(uint32(Bytes.size()));
            B->set_crc32(FCrc::MemCrc32(Bytes.data(),int32(Bytes.size())));
            Payload.Append(reinterpret_cast<const uint8*>(Bytes.data()),int32(Bytes.size()));
        }
        return TPair<Wire::Directory,TArray<uint8>>(MoveTemp(D),MoveTemp(Payload));
    };
    auto Valid=[](const auto& Pair)
    {
        FRideWorld W;
        return FAssemblyTrial(W).Shared(Pair.Key,Pair.Value);
    };
    Wire::Directory Empty;
    Empty.set_major(1);
    Empty.set_units("cm_deg");
    Empty.set_total(0);
    Empty.set_inline_block("");
    FRideWorld EmptyWorld;
    TestTrue(TEXT("Explicit empty D control"),FAssemblyTrial(EmptyWorld).Shared(Empty,{}));
    Empty.set_inline_block("x");
    TestFalse(TEXT("Empty control rejects trailing bytes"),FAssemblyTrial(EmptyWorld).Shared(Empty,{}));
    FJsonObject EmptyJson;
    EmptyJson.SetNumberField(TEXT("major"),1);
    EmptyJson.SetNumberField(TEXT("total"),0);
    EmptyJson.SetStringField(TEXT("units"),TEXT("cm_deg"));
    EmptyJson.SetArrayField(TEXT("definitions"),FRows{});
    EmptyJson.SetArrayField(TEXT("items"),FRows{});
    TestTrue(TEXT("Explicit empty C control"),FAssemblyTrial(EmptyWorld).Json(EmptyJson));
    const auto Good=Run(Base);
    TestTrue(TEXT("Two blocks and explicit zero"),Valid(Good));
    auto Compact=Good;
    Compact.Key.mutable_blocks()->RemoveLast();
    Compact.Key.set_total(1);
    Compact.Key.set_inline_block(Compact.Value.GetData(),Compact.Key.blocks(0).length());
    TestFalse(TEXT("Ambiguous external and inline payload"),Valid(Compact));
    Compact.Value.Reset();
    TestTrue(TEXT("Single inline chunk"),Valid(Compact));
    Compact.Key.mutable_inline_block()->pop_back();
    TestFalse(TEXT("Truncated inline chunk"),Valid(Compact));
    TestFalse(TEXT("Duplicate across blocks"),Valid(Run(Base,true)));
    TestFalse(TEXT("Missing mandatory rotation"),Valid(Run(Base,false,false)));
    auto Bad=Good;
    Bad.Key.set_major(2); TestFalse(TEXT("Major"),Valid(Bad));
    Bad=Good; Bad.Key.set_units("m"); TestFalse(TEXT("Units"),Valid(Bad));
    Bad=Good; Bad.Key.set_total(3); TestFalse(TEXT("Count"),Valid(Bad));
    Bad=Good; Bad.Key.clear_definitions(); TestFalse(TEXT("Unknown object"),Valid(Bad));
    Bad=Good; Bad.Key.mutable_blocks(1)->set_offset(0); TestFalse(TEXT("Overlap"),Valid(Bad));
    Bad=Good; Bad.Key.mutable_blocks(1)->set_length(MAX_uint32); TestFalse(TEXT("Overflow"),Valid(Bad));
    Bad=Good; Bad.Value.Pop(); TestFalse(TEXT("Truncated"),Valid(Bad));
    Bad=Good; Bad.Value.Add(0); TestFalse(TEXT("Trailing"),Valid(Bad));
    Bad=Good; Bad.Value.Last()^=1; TestFalse(TEXT("Checksum"),Valid(Bad));
    Bad=Good; Bad.Key.add_definitions()->set_id("test"); TestFalse(TEXT("Duplicate definition"),Valid(Bad));
    FRideWorld W;
    W.Contacts.Materials.Add(FContactMaterial{FName(TEXT("hard"))});
    W.Contacts.Materials.Add(FContactMaterial{FName(TEXT("soft"))});
    Wire::Body Part;
    Part.set_id("test");
    Part.set_role("support");
    Part.set_material_id("hard");
    auto* Mesh=Part.mutable_geometry();
    for (double X : {0.,0.,0.,1.,0.,0.,0.,1.,0.}) Mesh->add_xyz_cm(X);
    for (uint32 I : {0u,1u,2u}) Mesh->add_indices(I);
    FContactBody First,Second;
    TestTrue(TEXT("Resolve by material ID"),Body(Part,W.Contacts,First) && First.Material==0);
    W.Contacts.Materials.Swap(0,1);
    TestTrue(TEXT("Reordered table"),Body(Part,W.Contacts,Second) && Second.Material==1);
    auto Accepts=[&](){FContactBody Temp; return Body(Part,W.Contacts,Temp);};
    Part.set_material_id("missing"); TestFalse(TEXT("Unknown material"),Accepts());
    Part.set_material_id("hard"); Part.set_role("other"); TestFalse(TEXT("Unknown role"),Accepts());
    Part.set_role("solid"); Mesh->set_indices(2,3); TestFalse(TEXT("Bad index"),Accepts());
    Mesh->set_indices(2,2); Mesh->set_xyz_cm(1,std::numeric_limits<double>::infinity());
    TestFalse(TEXT("Nonfinite vertex"),Accepts());
    Wire::Visual View;
    View.set_id("model");
    View.set_mesh("/Game/RidgeRide/Environment/Test");
    View.set_yaw_deg(0.);
    for (int32 I=0;I<3;++I) {View.add_origin_cm(0.); View.add_size_cm(1.);}
    FWorldVisual Record;
    TestTrue(TEXT("Positive dimensions"),Visual(View,Record,W.Contacts));
    View.set_size_cm(2,0.); TestFalse(TEXT("Zero height"),Visual(View,Record,W.Contacts));
    return true;
}
#endif
