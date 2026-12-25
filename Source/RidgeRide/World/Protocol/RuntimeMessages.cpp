#include "RuntimeMessages.h"
#include "ObjectAssembly.h"
#include "SpatialStore.h"
#include "World/Collision/ContactScene.h"
#include "Debug/RideBaseline.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/PackageName.h"
#include "Misc/Crc.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/runtime.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace WorldMessages
{
    namespace Wire = ridge::runtime;

    static bool Bytes(const FString& File, int32 Limit, TArray<uint8>& Out)
    {
        RIDGE_PHASE(Read);
        TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*File));
        if (!Reader || Reader->TotalSize()<=0 || Reader->TotalSize()>Limit) return false;
        Out.SetNumUninitialized(int32(Reader->TotalSize()));
        Reader->Serialize(Out.GetData(),Out.Num());
        return !Reader->IsError();
    }

    template<class T>
    static bool Parse(T& Message, const uint8* Buffer, int32 Size)
    {
        RIDGE_PHASE(Parse);
        return Message.ParseFromArray(Buffer,Size);
    }

    static bool Range(double Value, double Maximum)
    {
        return FMath::IsFinite(Value) && Value>=0. && Value<=Maximum;
    }

    static bool Matches(const FPayload& Expected,const TArray<uint8>& Data)
    {
        return Expected.Length==Data.Num() && Expected.Crc==FCrc::MemCrc32(Data.GetData(),Data.Num());
    }

    static bool Physics(const FString& Folder,const FPayload& Expected,FContactScene& Scene,FString& Error)
    {
        TArray<uint8> Data;
        Wire::Physics P;
        Error=TEXT("Physics.pb file/length/crc32/parse");
        if (!Bytes(Folder/TEXT("Physics.pb"),1024*1024,Data) || !Matches(Expected,Data) ||
            !Parse(P,Data.GetData(),Data.Num())) return false;
        Error=TEXT("Physics.pb major/count");
        if (P.major()!=1 || P.materials_size()<9 || P.materials_size()>4096 || P.features_size()!=11) return false;
        // Only these native slots are coupled to the legacy numeric terrain and trail files.
        static const char* const Ground[]={"Natural","Packed","Fast","Ripple","Trail","Gravel","Powder","Grass","Scree"};
        static const char* const Features[]={"Tape","Crate","Rock","Boulder","Log","Stump","RootBall","Root","Ice","IceFin","Fence"};
        TSet<FName> Seen;
        Scene.Materials.SetNum(UE_ARRAY_COUNT(Ground));
        for (const auto& M : P.materials())
        {
            Error=TEXT("Physics.pb materials.name/resistance/grip/hardness/drag_per_m");
            if (!ObjectAssembly::ValidId(M.name()) || !M.has_resistance() || !Range(M.resistance(),2000.) ||
                !M.has_grip() || !Range(M.grip(),3.) || !M.has_hardness() || !Range(M.hardness(),5.) ||
                !M.has_drag_per_m() || !Range(M.drag_per_m(),10.)) return false;
            const FName Name(M.name().c_str());
            if (Name.IsNone() || Seen.Contains(Name)) return false;
            Seen.Add(Name);
            int32 Slot=0;
            for (const char* Key : Ground) { if (M.name()==Key) break; ++Slot; }
            FContactMaterial V{Name,M.resistance(),M.grip(),M.hardness(),M.drag_per_m()};
            if (Slot==UE_ARRAY_COUNT(Ground)) Scene.Materials.Add(V);
            else Scene.Materials[Slot]=V;
        }
        if (Scene.Materials.Num()!=P.materials_size()) return false;
        Scene.Trails.SetNum(UE_ARRAY_COUNT(Features));
        for (const auto& F : P.features())
        {
            Error=TEXT("Physics.pb features.id/mode/radius_cm/height_scale/taper/retention/continuous/posts");
            int32 Slot=0;
            for (const char* Key : Features) { if (F.id()==Key) break; ++Slot; }
            if (!Scene.Trails.IsValidIndex(Slot) || Scene.Trails[Slot].Radius!=0. ||
                (F.mode()!="slow" && F.mode()!="post" && F.mode()!="strike") ||
                !F.has_radius_cm() || !Range(F.radius_cm(),500.) || F.radius_cm()<=0. ||
                !F.has_height_scale() || !Range(F.height_scale(),1.) || !F.has_taper() || !Range(F.taper(),1.) ||
                !F.has_retention() || !Range(F.retention(),1.) || !F.has_continuous() ||
                F.posts()<1 || F.posts()>16) return false;
            Scene.Trails[Slot]={F.mode()=="post",F.mode()=="strike",F.continuous(),F.radius_cm(),
                                F.height_scale(),F.taper(),F.retention(),int32(F.posts())};
        }
        Error.Reset();
        return true;
    }

    bool FCatalog::ReadWorld(const FString& Folder,FScene& Entry,FString& Error) const
    {
        using namespace ObjectAssembly;
        FRideWorld& World=Entry.World;
        if (!VerifyTerrain(Folder,Entry,Error) ||
            !Physics(Folder,Files.FindChecked(TEXT("Physics.pb")),World.Contacts,Error)) return false;
        const FString IndexName=Entry.Id+TEXT(".partition.pb");
        if (const auto* Index=Files.Find(IndexName))
        {
            World.Partition=FSpatialStore::Open(Folder,Entry.Id,*Index,Files.FindChecked(Entry.Id+TEXT(".pages.pb")),World.Contacts.Materials,Error);
            return World.Partition.IsValid();
        }
        if (!Entry.Objects) return true;
        const FString& Scene=Entry.Id;
        const bool External=Entry.External;
        const FString Prefix=Folder/Scene;
        Error=TEXT("objects.pb file/length/crc32/parse");
        // Leave headroom for the renderer, allocator slack and concurrent engine work.
        const auto Memory=FPlatformMemory::GetStats();
        const int64 Budget=int64(FMath::Min(Memory.AvailablePhysical,Memory.AvailableVirtual)/2);
        FAssembly Assembly(World);
        Assembly.Remaining=Budget;
        TArray<uint8> Data;
        auto Metadata=[&](const TCHAR* Suffix)
        {
            const auto& Expected=Files.FindChecked(Scene+Suffix);
            // Packed indices can expand from one byte to four. Allow a decoded
            // array with growth slack plus a native copy and the original buffer.
            constexpr int64 Expansion=1+3*sizeof(uint32);
            if (Expected.Length<=0 || Expected.Length>MAX_int32 ||
                Expected.Length>Assembly.Remaining/Expansion)
            {
                Error+=TEXT(" metadata length/budget");
                return false;
            }
            Assembly.Remaining-=Expansion*Expected.Length;
            return Bytes(Prefix+Suffix,int32(Expected.Length),Data) && Matches(Expected,Data);
        };
        Wire::ObjectDirectory D;
        if (!Metadata(TEXT(".objects.pb")) || !Parse(D,Data.GetData(),Data.Num())) return false;
        const bool Modern=D.has_identity_version();
        Error=TEXT("objects.pb major/identity_version/scene_id/units/total/blocks");
        if (D.major()!=1 || (Modern && D.identity_version()!=1) || !ValidId(D.scene_id()) ||
            !Scene.Equals(UTF8_TO_TCHAR(D.scene_id().c_str()),ESearchCase::CaseSensitive) ||
            D.units()!="cm_deg" || !D.has_total() || !D.total() || D.total()>MAX_int32 ||
            D.blocks_size()!=int32((uint64(D.total())+255)/256) || !D.definitions_size() ||
            D.has_inline_block()==External || D.has_inline_block()!=(D.total()<=256)) return false;
        [[maybe_unused]] int32 Bindings=0;
        for (const auto& Definition : D.definitions())
        {
            Error=TEXT("objects.pb definitions.id");
            if (!ObjectId(Definition.id())) return false;
            if (FName::GetNameEntryMemoryEstimatedAvailable()<int64(NAME_SIZE))
            {
                Error+=TEXT(" name pool budget");
                return false;
            }
            const FName Key(Definition.id().c_str());
            if (Key.IsNone() || Assembly.Definitions.Contains(Key)) return false;
            auto& Def=Assembly.Definitions.Add(Key);
            Def.KeyText=Definition.id();
            TSet<uint64> Local;
            for (const auto& P : Definition.parts())
            {
                auto& Part=Def.Parts.AddDefaulted_GetRef();
                if (!Body(P,World.Contacts,Part))
                {
                    Error=TEXT("objects.pb definitions.")+Key.ToString()+TEXT(".parts role/material_id/geometry.indices");
                    return false;
                }
                Error=TEXT("objects.pb definitions.")+Key.ToString()+TEXT(".part_id/stable_id");
                if (P.has_part_id()!=Modern || P.has_stable_id()!=Modern) return false;
                const auto Name=Modern ? P.part_id() : LegacyPart(P.role(),Part);
                if (!ObjectId(Name)) return false;
                Part.PartId=StableId(Name);
                if (!Part.PartId || (Modern && P.stable_id()!=Part.PartId) || Local.Contains(Part.PartId)) return false;
                Local.Add(Part.PartId);
                auto& Names=World.Contacts.PartNames;
                const FString Label(ANSI_TO_TCHAR(Name.c_str()));
                if (!Names.FindOrAdd(Part.PartId,Label).Equals(Label,ESearchCase::IgnoreCase)) return false;
            }
        }
        if (Entry.Visuals)
        {
            Error=TEXT("visuals.pb file/length/crc32/parse/major/scene_id");
            Wire::VisualBindings Views;
            if (!Metadata(TEXT(".visuals.pb")) || !Parse(Views,Data.GetData(),Data.Num()) ||
                Views.major()!=1 || Views.scene_id()!=D.scene_id() || !Views.bindings_size()) return false;
            Bindings=Views.bindings_size();
            for (const auto& Binding : Views.bindings())
            {
                Error=TEXT("visuals.pb bindings.definition_id");
                if (!ValidId(Binding.definition_id())) return false;
                const FName Key(Binding.definition_id().c_str(),FNAME_Find);
                auto* Def=Assembly.Definitions.Find(Key);
                if (!Def || Def->KeyText!=Binding.definition_id()) return false;
                auto& V=Def->Visuals.AddDefaulted_GetRef();
                Error=TEXT("visuals.pb bindings.")+Key.ToString()+TEXT(".panel/color");
                if (Binding.has_panel())
                {
                    if (!Binding.mesh().empty() || Binding.size_cm_size() || !Geometry(Binding.panel(),V.Panel) ||
                        !Triple(Binding.color(),V.Color) || V.Color.GetMin()<0.) return false;
                    continue;
                }
                Error=TEXT("visuals.pb bindings.")+Key.ToString()+TEXT(".mesh/size_cm");
                if (Binding.mesh().size()>512 || Binding.mesh().find('\0')!=std::string::npos ||
                    Binding.color_size() || !Triple(Binding.size_cm(),V.Size) || V.Size.GetMin()<=0.) return false;
                V.Mesh=UTF8_TO_TCHAR(Binding.mesh().c_str());
                FString Package,Asset;
                if (!V.Mesh.Split(TEXT("."),&Package,&Asset) || !Package.StartsWith(TEXT("/Game/RidgeRide/Environment/")) ||
                    !FPackageName::IsValidLongPackageName(Package) || FPackageName::GetShortName(Package)!=Asset ||
                    !FPackageName::DoesPackageExist(Package))
                {
                    Error+=TEXT(" missing Cook asset ")+V.Mesh;
                    return false;
                }
            }
        }
        TUniquePtr<FArchive> Reader;
        uint64 Size=D.inline_block().size();
        if (External)
        {
            Error=TEXT("instances.pb block 0 file/total");
            Reader.Reset(IFileManager::Get().CreateFileReader(*(Prefix+TEXT(".instances.pb"))));
            if (!Reader || Reader->TotalSize()<=0) return false;
            Size=uint64(Reader->TotalSize());
        }
        Error=TEXT("instances.pb block 0 file/total");
        if (Size<uint64(D.total())*24) return false;
        uint64 Offset=0;
        for (int32 I=0;I<D.blocks_size();++I)
        {
            const auto& B=D.blocks(I);
            Error=FString::Printf(TEXT("instances.pb block %d offset/length/count/crc32"),I);
            if (!B.has_offset() || Offset!=B.offset() || !B.length() || B.length()>MaxBlock ||
                B.count()!=FMath::Min(256u,D.total()-uint32(I)*256) || !B.has_crc32() ||
                B.length()>Size-Offset) return false;
            Offset+=B.length();
        }
        if (Offset!=Size) return false;
        Error=TEXT("objects.pb assembly budget/total");
        if (!Assembly.Reserve(int32(D.total()))) return false;
        FDefinitionCursor Cursor;
        uint32 StreamCrc=0;
#if WITH_DEV_AUTOMATION_TESTS
        const int32 NamesBefore=FName::GetNumAnsiNames()+FName::GetNumWideNames();
        const int64 BytesBefore=FName::GetNameTableMemorySize();
#endif
        for (int32 I=0;I<D.blocks_size();++I)
        {
#if WITH_DEV_AUTOMATION_TESTS
            const uint64 BeginBlock=FPlatformTime::Cycles64();
#endif
            const auto& B=D.blocks(I);
            Error=FString::Printf(TEXT("instances.pb block %d offset/length/count/crc32"),I);
            const uint8* Start=reinterpret_cast<const uint8*>(D.inline_block().data());
            if (Reader)
            {
                RIDGE_PHASE(Read);
                Data.SetNumUninitialized(int32(B.length()),EAllowShrinking::No);
                Reader->Serialize(Data.GetData(),B.length());
                if (Reader->IsError()) return false;
                Start=Data.GetData();
                StreamCrc=FCrc::MemCrc32(Start,B.length(),StreamCrc);
            }
            Wire::InstanceChunk Chunk;
            if (FCrc::MemCrc32(Start,B.length())!=B.crc32() || !Parse(Chunk,Start,int32(B.length()))) return false;
            Error=FString::Printf(TEXT("instances.pb block %d major/ordinal/items"),I);
            if (Chunk.major()!=1 || !Chunk.has_ordinal() || Chunk.ordinal()!=uint32(I) ||
                Chunk.items_size()!=int32(B.count())) return false;
            for (const auto& Item : Chunk.items())
            {
                FVector P;
                if (Item.has_stable_id()!=Modern || (Modern && !Item.stable_id()) ||
                    !ObjectId(Item.definition_id()) || !Item.has_yaw_deg() || !Triple(Item.position_cm(),P) ||
                    !Assembly.Place(Item.id(),Cursor.KeyFor(Item.definition_id()),P,Item.yaw_deg(),
                                    &Item.definition_id(),Item.stable_id(),&Cursor))
                {
                    Error+=TEXT(".id/stable_id/definition_id/position_cm/yaw_deg ");
                    Error+=Assembly.Failure;
                    return false;
                }
            }
#if WITH_DEV_AUTOMATION_TESTS
            RideBaseline::RecordBlock(I,Chunk.items_size(),FPlatformTime::Cycles64()-BeginBlock);
#endif
        }
        if (External)
        {
            Error=TEXT("instances.pb length/crc32");
            const auto& Expected=Files.FindChecked(Scene+TEXT(".instances.pb"));
            if (Size!=uint64(Expected.Length) || StreamCrc!=Expected.Crc) return false;
        }
        const auto& Contacts=World.Contacts;
        if (Contacts.Instances.Num()!=int32(D.total())) return false;
#if WITH_DEV_AUTOMATION_TESTS
        const int32 Names=FName::GetNumAnsiNames()+FName::GetNumWideNames()-NamesBefore;
        const int64 NameBytes=FName::GetNameTableMemorySize()-BytesBefore;
        int64 MapBytes=Contacts.Instances.GetAllocatedSize()+Contacts.Labels.GetAllocatedSize()+Contacts.PartNames.GetAllocatedSize();
        for (const auto& Pair : Contacts.PartNames) MapBytes+=Pair.Value.GetAllocatedSize();
        UE_LOG(LogTemp,Display,TEXT("WorldCapacity instances=%d definitions=%d bindings=%d bodies=%d names=%d nameBytes=%lld mapBytes=%lld peakBytes=%llu firstId=%llu lastId=%llu faces=%lld minX=%.9f maxX=%.9f budget=%lld remaining=%lld"),
            Contacts.Instances.Num(),D.definitions_size(),Bindings,Contacts.Bodies.Num(),Names,NameBytes,MapBytes,
            uint64(FPlatformMemory::GetStats().PeakUsedPhysical),Assembly.First,Assembly.Last,Assembly.Faces,
            Assembly.Bounds.IsValid ? Assembly.Bounds.Min.X : 0.,Assembly.Bounds.IsValid ? Assembly.Bounds.Max.X : 0.,
            Budget,Assembly.Remaining);
#endif
        Error.Reset();
        return true;
    }
}
