#include "SpatialStore.h"
#include "ObjectAssembly.h"
#include "RuntimeMessages.h"
#include "HAL/PlatformFileManager.h"
#include "Misc/Crc.h"
#include "Hash/Blake3.h"
#include "Misc/ScopeLock.h"
#include "Algo/Sort.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/runtime.pb.h"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace WorldMessages
{
    namespace Spatial = ridge::runtime;
    using ObjectAssembly::ObjectId;
    using ObjectAssembly::StableId;
    using ObjectAssembly::Triple;

    static bool ValidExtent(const FBox& Box)
    {
        return Box.IsValid && !Box.Min.ContainsNaN() && !Box.Max.ContainsNaN() &&
            Box.Min.GetAbsMax()<=4000000. && Box.Max.GetAbsMax()<=4000000. &&
            (Box.Max-Box.Min).GetMin()>=0.;
    }

    static bool ExtentOf(const Spatial::Extent& E,FBox& Box)
    {
        Box.IsValid=true;
        return Triple(E.lo(),Box.Min) && Triple(E.hi(),Box.Max) && ValidExtent(Box);
    }

    static int64 SpatialBudget()
    {
        const auto Memory=FPlatformMemory::GetStats();
        return int64(FMath::Min(Memory.AvailablePhysical,Memory.AvailableVirtual)/2);
    }

    struct FDecodedPage
    {
        google::protobuf::Arena Arena;
        Spatial::Page* const Message=google::protobuf::Arena::Create<Spatial::Page>(&Arena);
        int64 Bytes() const { return sizeof(FDecodedPage)+Arena.SpaceAllocated(); }
    };

    int64 FPageLease::OverlapBytes(const FPageLease& Other,const FPageLease* Exclude) const
    {
        int64 Total=0;
        for (const auto& Pair : Pages)
            if (const auto* Page=Other.Pages.Find(Pair.Key); Page && *Page==Pair.Value &&
                (!Exclude || Exclude->Pages.FindRef(Pair.Key)!=Pair.Value))
                Total+=Pair.Value->Bytes();
        return Total;
    }

    struct FSpatialStore::FDirectory
    {
        struct FNode { FBox Bounds; int32 Left,Right,Page; };
        struct FLeaf { FBox Bounds; int32 Page; };
        Spatial::PartitionIndex Index;
        FString Path;
        TSet<FName> Materials;
        TMap<FString,int32> Shapes;
        TArray<int32> Labels;
        TArray<FNode> Nodes;
        mutable FCriticalSection CacheMutex,PageMutex[32];
        mutable TMap<int32,TWeakPtr<const FDecodedPage>> Cache;

        void Prune() const
        {
            FScopeLock Guard(&CacheMutex);
            const int32 Before=Cache.Num();
            for (auto It=Cache.CreateIterator();It;++It)
                if (!It.Value().IsValid()) It.RemoveCurrent();
            if (Before/2>Cache.Num()+32)
            {
                Cache.Compact();
                Cache.Shrink();
            }
        }

        // Hierarchy over actual coverage, including overhang outside the owner's cell.
        int32 Build(TArrayView<FLeaf> Leaves)
        {
            if (Leaves.Num()==1) return Nodes.Add({Leaves[0].Bounds,-1,-1,Leaves[0].Page});
            FBox Box(ForceInit);
            for (const auto& Leaf : Leaves) Box+=Leaf.Bounds;
            const FVector Size=Box.GetSize();
            const int32 Axis=Size.X>=Size.Y ? 0 : 1;
            Algo::Sort(Leaves,[Axis](const FLeaf& A,const FLeaf& B)
            {
                return A.Bounds.GetCenter()[Axis]<B.Bounds.GetCenter()[Axis];
            });
            const int32 Mid=Leaves.Num()/2;
            const int32 Left=Build(Leaves.Left(Mid));
            const int32 Right=Build(Leaves.RightChop(Mid));
            return Nodes.Add({Box,Left,Right,-1});
        }

        void Locate(int32 N,const FBox& Box,int32 Layer,TSet<int32>& Result) const
        {
            const FNode& Node=Nodes[N];
            if (!Box.Intersect(Node.Bounds)) return;
            if (Node.Page>=0)
            {
                if (!Layer || Index.pages(Node.Page).layer()==Layer) Result.Add(Node.Page);
                return;
            }
            Locate(Node.Left,Box,Layer,Result);
            Locate(Node.Right,Box,Layer,Result);
        }

        bool Validate(const FString& Scene,const FPayload& Stream,FString& Error)
        {
            Error=Scene+TEXT(".partition.pb major/identity/stream length/crc32");
            if (Index.major()!=1 || Index.identity_version()!=1 || Index.scene_id()!=TCHAR_TO_UTF8(*Scene) ||
                !Index.has_stream_crc32() || Index.stream_crc32()!=Stream.Crc || Stream.Length<=0 ||
                Index.length()!=uint64(Stream.Length) || !Index.total() || Index.total()>MAX_int32 ||
                Index.pages_size()>MAX_int32/2 ||
                IPlatformFile::GetPlatformPhysical().FileSize(*Path)!=Stream.Length) return false;
            uint64 Offset=0,Total=0,Last=0;
            TArray<FLeaf> Leaves;
            for (int32 I=0;I<Index.pages_size();++I)
            {
                const auto& Ref=Index.pages(I);
                const auto& B=Ref.block();
                Error=FString::Printf(TEXT("%s.partition.pb page %d offset/length/count/type"),*Scene,I);
                if (!B.has_offset() || B.offset()!=Offset || !B.length() || B.length()>MAX_int32 ||
                    B.length()>Index.length()-Offset || !B.has_crc32()) return false;
                Offset+=B.length();
                if (!Ref.shape_id().empty())
                {
                    if (Ref.layer() || Ref.first_id() || Ref.last_id() || B.count()!=1 || !ObjectId(Ref.shape_id())) return false;
                    const FString Key=UTF8_TO_TCHAR(Ref.shape_id().c_str());
                    if (Shapes.Contains(Key)) return false;
                    Shapes.Add(Key,I);
                }
                else
                {
                    if (B.count()>256 || B.length()>ObjectAssembly::MaxBlock) return false;
                    if (Ref.first_id())
                    {
                        if (Ref.layer() || Ref.first_id()<=Last || Ref.last_id()<Ref.first_id() || !B.count()) return false;
                        Last=Ref.last_id();
                        Labels.Add(I);
                    }
                    else
                    {
                        FVector Origin;
                        FBox Box;
                        if (Ref.layer()<Spatial::HEIGHT || Ref.layer()>Spatial::DISTANT || !Ref.cell_cm() || Ref.cell_cm()>32000000 ||
                            Ref.last_id() || !Triple(Ref.origin_cm(),Origin) || Origin.Z!=0. || !ExtentOf(Ref.bounds(),Box) ||
                            uint32(Ref.dependencies_size())>B.count() || (B.count() && !Ref.dependencies_size())) return false;
                        Total+=B.count();
                        Leaves.Add({Box,I});
                        continue;
                    }
                }
                if (Ref.has_bounds() || Ref.origin_cm_size() || Ref.cell_cm() || Ref.dependencies_size()) return false;
            }
            Error=Scene+TEXT(".partition.pb totals/dependencies");
            if (Total!=Index.total() || Offset!=Index.length() || Labels.IsEmpty()) return false;
            for (const auto& Leaf : Leaves)
                for (const auto& Key : Index.pages(Leaf.Page).dependencies())
                    if (!ObjectId(Key) || !Shapes.Contains(UTF8_TO_TCHAR(Key.c_str()))) return false;
            Build(Leaves);
            return true;
        }

        bool Fetch(IFileHandle& File,int32 I,Spatial::Page& Page,TArray<FPageRead>& Reads,
                   int64& Budget,FString& Error) const
        {
            const auto& B=Index.pages(I).block();
            Error=FString::Printf(TEXT("%s page %d offset %llu length %u budget/read/crc32"),*Path,I,uint64(B.offset()),B.length());
            Budget-=int64(B.length())*32+int64(B.count())*512;
            if (Budget<0 || File.Size()!=int64(Index.length()) || !File.Seek(int64(B.offset()))) return false;
            TArray<uint8> Raw;
            Raw.SetNumUninitialized(int32(B.length()));
            Reads.Add({I,File.Tell(),B.length()});
            if (!File.Read(Raw.GetData(),B.length()) || File.Tell()!=int64(B.offset()+B.length()) ||
                FCrc::MemCrc32(Raw.GetData(),Raw.Num())!=B.crc32()) return false;
            Error=FString::Printf(TEXT("%s page %d major/ordinal/body"),*Path,I);
            return Page.ParseFromArray(Raw.GetData(),Raw.Num()) && Page.major()==1 &&
                Page.has_ordinal() && Page.ordinal()==uint32(I);
        }

        // One physical read per live page even when two workers overlap.
        // The cache is per immutable world directory, never shared by filename.
        TSharedPtr<const FDecodedPage> Acquire(IFileHandle& File,int32 I,TArray<FPageRead>& Reads,
                                               int64& Budget,FString& Error,FPageLease* Lease) const
        {
            auto ReadPage=[&]() -> TSharedPtr<const FDecodedPage>
            {
                auto Buffer=MakeShared<FDecodedPage>();
                if (!Fetch(File,I,*Buffer->Message,Reads,Budget,Error)) return {};
                return Buffer;
            };
            if (!Lease) return ReadPage();
            // Keep unrelated reads concurrent, including a high-priority load
            // overtaking decoration. Hold a stripe across the check and fetch.
            FScopeLock PageGuard(&PageMutex[I%UE_ARRAY_COUNT(PageMutex)]);
            if (Lease->Stopped()) { Error=TEXT("cancelled before page read"); return {}; }
            if (const auto* Existing=Lease->Pages.Find(I)) return *Existing;
            TSharedPtr<const FDecodedPage> Page;
            {
                FScopeLock Guard(&CacheMutex);
                if (const auto* Slot=Cache.Find(I)) Page=Slot->Pin();
            }
            if (Page)
            {
                ++Lease->SharedHits;
                // The temporary placement arrays still need a limit on hits
                // even if every page was already resident.
                const auto& Block=Index.pages(I).block();
                Budget-=int64(Block.count())*512;
                if (Budget<0) { Error=TEXT("partition cached item budget"); return {}; }
            }
            else
            {
                Page=ReadPage();
                if (!Page) return {};
                FScopeLock Guard(&CacheMutex);
                Cache.Add(I,Page);
            }
            const int64 Bytes=Page->Bytes();
            if (Bytes>Lease->Remaining)
            {
                Error=FString::Printf(TEXT("%s page %d resident budget"),*Path,I);
                return {};
            }
            Lease->Remaining-=Bytes;
            Lease->SharedBytes+=Bytes;
            Lease->Pages.Add(I,Page);
            return Page;
        }
    };

    TSharedPtr<const FSpatialStore> FSpatialStore::Open(const FString& Folder,const FString& Scene,
        const FPayload& Directory,const FPayload& Stream,TConstArrayView<FContactMaterial> Materials,FString& Error)
    {
        const double Begin=FPlatformTime::Seconds();
        const FString Name=Folder/(Scene+TEXT(".partition.pb"));
        Error=Name+TEXT(" budget/length/crc32/parse");
        if (Directory.Length<=0 || Directory.Length>MAX_int32 || Directory.Length>SpatialBudget()/32) return {};
        TUniquePtr<IFileHandle> File(IPlatformFile::GetPlatformPhysical().OpenReadNoBuffering(*Name));
        if (!File || File->Size()!=Directory.Length) return {};
        TArray<uint8> Raw;
        Raw.SetNumUninitialized(int32(Directory.Length));
        auto Dir=MakeShared<FDirectory>();
        for (const auto& Material : Materials) Dir->Materials.Add(Material.Name);
        Dir->Path=Folder/(Scene+TEXT(".pages.pb"));
        if (!File->Read(Raw.GetData(),Raw.Num()) || FCrc::MemCrc32(Raw.GetData(),Raw.Num())!=Directory.Crc ||
            !Dir->Index.ParseFromArray(Raw.GetData(),Raw.Num()) || !Dir->Validate(Scene,Stream,Error)) return {};
        auto Result=MakeShared<FSpatialStore>();
        Result->Data=Dir;
        // The verified directory includes every page extent, identity and checksum.
        Result->Fingerprint=LexToString(FBlake3::HashBuffer(Raw.GetData(),Raw.Num()));
#if WITH_DEV_AUTOMATION_TESTS
        UE_LOG(LogTemp,Display,TEXT("SpatialDirectory scene=%s bytes=%lld pages=%d stream=%lld open_ms=%.6f"),
            *Scene,Directory.Length,Dir->Index.pages_size(),Stream.Length,(FPlatformTime::Seconds()-Begin)*1000.);
#else
        (void)Begin;
#endif
        Error.Reset();
        return Result;
    }

    static bool ValidateShape(const Spatial::Shape& Shape)
    {
        const auto& P=Shape.part();
        const auto& G=P.geometry();
        if (!ObjectId(P.part_id()) || !P.stable_id() || P.stable_id()!=StableId(P.part_id()) ||
            !ObjectId(P.material_id()) || !ObjectId(P.role()) || !G.xyz_cm_size() || G.xyz_cm_size()%3) return false;
        for (double X : G.xyz_cm()) if (!FMath::IsFinite(X) || FMath::Abs(X)>4000000.) return false;
        for (const auto& Asset : Shape.assets()) if (!ObjectId(Asset)) return false;
        if (Shape.layer()==Spatial::HEIGHT || Shape.layer()==Spatial::ROUTE)
            return !G.indices_size() && !Shape.groups_size() && (Shape.layer()!=Spatial::ROUTE || G.xyz_cm_size()>=6);
        if (!G.indices_size() || G.indices_size()%3) return false;
        TBitArray<> Seen(false,G.indices_size()/3);
        int32 Count=0;
        for (const auto& Group : Shape.groups())
        {
            FBox Box;
            if (!ExtentOf(Group.bounds(),Box) || Group.triangles_size()<1 || Group.triangles_size()>8) return false;
            for (uint32 Face : Group.triangles())
            {
                if (Face>=uint32(Seen.Num()) || Seen[Face]) return false;
                Seen[Face]=true;
                ++Count;
                for (int32 K=0;K<3;++K)
                {
                    const uint32 V=G.indices(3*Face+K);
                    if (V>=uint32(G.xyz_cm_size()/3) ||
                        !Box.IsInsideOrOn(FVector(G.xyz_cm(3*V),G.xyz_cm(3*V+1),G.xyz_cm(3*V+2)))) return false;
                }
            }
        }
        return Count==Seen.Num();
    }

    static bool Touches(TConstArrayView<FBox> Boxes,const FBox& Bounds)
    {
        for (const auto& Box : Boxes) if (Box.Intersect(Bounds)) return true;
        return false;
    }

    // Transform the small group boxes, not the full mesh. Expand for G15 rounding.
    static bool Candidates(FSpatialHit& Hit,TConstArrayView<FBox> Boxes,int64& Budget)
    {
        const FTransform ToWorld(FRotator(0.,Hit.Yaw,0.),Hit.Position);
        for (const auto& Group : Hit.Definition->groups())
        {
            FBox Bounds;
            ExtentOf(Group.bounds(),Bounds);
            if (!Touches(Boxes,Bounds.TransformBy(ToWorld).ExpandBy(1.e-6))) continue;
            Budget-=Group.triangles_size()*8;
            if (Budget<0) return false;
            for (uint32 Face : Group.triangles()) Hit.CandidateTriangles.Add(int32(Face));
        }
        return true;
    }

    bool FSpatialStore::Read(TConstArrayView<FBox> Boxes,FRegion& Out,FString& Error,int32 Layer,FPageLease* Lease) const
    {
        Out=FRegion{};
        if (Lease) Data->Prune();
        Error=TEXT("partition query bounds/layer");
        if (Layer<0 || Layer>Spatial::AUDIO) return false;
        TSet<int32> Requested;
        for (const auto& Box : Boxes)
        {
            if (!ValidExtent(Box)) return false;
            Data->Locate(Data->Nodes.Num()-1,Box,Layer,Requested);
        }
        if (Requested.IsEmpty()) { Out.Ready=true; Error.Reset(); return true; }
        // Loose map files only. The default Windows game reader eagerly fetches
        // offset zero and reads ahead. Use exact file requests through the physical layer.
        // Private handle per query, no shared seek position. Publish only after all
        // pages and dependencies passed. Keep the I/O trace on failed queries.
        TUniquePtr<IFileHandle> File(IPlatformFile::GetPlatformPhysical().OpenReadNoBuffering(*Data->Path));
        Error=Data->Path+TEXT(" open");
        if (!File) return false;
        TMap<FString,TSharedPtr<const Spatial::Shape>> Loaded;
        TArray<FSpatialHit> Hits;
        int64 Budget=Lease ? FMath::Min(SpatialBudget(),Lease->Remaining) : SpatialBudget();
        // The test driver can force the reverse physical completion order,
        // including shared pages. Canonical hit order is still mandatory.
#if WITH_DEV_AUTOMATION_TESTS
        if (Lease)
        {
            const bool Reverse=Lease->ReverseReads;
            Requested.Sort([Reverse](int32 X,int32 Y){return Reverse ? X>Y : X<Y;});
        }
#endif
        for (int32 I : Requested)
        {
            const auto& Ref=Data->Index.pages(I);
            const auto Buffer=Data->Acquire(*File,I,Out.Reads,Budget,Error,Lease);
            if (!Buffer) return false;
            const auto& Page=*Buffer->Message;
            if (Page.labels_size() || Page.has_shape() || Page.items_size()!=int32(Ref.block().count())) return false;
            FVector Origin;
            FBox Coverage;
            Triple(Ref.origin_cm(),Origin);
            ExtentOf(Ref.bounds(),Coverage);
            for (const auto& Item : Page.items())
            {
                Error=FString::Printf(TEXT("%s page %d identity/position/bounds/dependency"),*Data->Path,I);
                FBox Box;
                if (!Item.stable_id() || !ObjectId(Item.definition_id()) || !Item.has_yaw_deg() ||
                    !FMath::IsFinite(Item.yaw_deg()) || FMath::Abs(Item.yaw_deg())>360. || Item.local_cm_size()!=3 ||
                    !ExtentOf(Item.bounds(),Box) || !Coverage.IsInsideOrOn(Box.Min) || !Coverage.IsInsideOrOn(Box.Max)) return false;
                const FVector Local(Item.local_cm(0),Item.local_cm(1),Item.local_cm(2));
                FVector Position=Origin+Local;
                if (Item.residual_cm_size())
                {
                    FVector Residual;
                    if (!Triple(Item.residual_cm(),Residual) || Residual.GetAbsMax()>1.e-8) return false;
                    Position+=Residual;
                }
                if (Local.ContainsNaN() || Local.X<0. || Local.Y<0. || Local.X>=Ref.cell_cm() ||
                    Local.Y>=Ref.cell_cm() || Position.GetAbsMax()>4000000.) return false;
                bool Declared=false;
                for (const auto& Key : Ref.dependencies()) if (Key==Item.definition_id()) { Declared=true; break; }
                if (!Declared) return false;
                if (!Touches(Boxes,Box)) continue;
                const FString Name=UTF8_TO_TCHAR(Item.definition_id().c_str());
                auto& Shape=Loaded.FindOrAdd(Name);
                if (!Shape)
                {
                    const int32 J=Data->Shapes.FindChecked(Name);
                    const auto Definition=Data->Acquire(*File,J,Out.Reads,Budget,Error,Lease);
                    if (!Definition) return false;
                    const auto& Shared=*Definition->Message;
                    if (Shared.labels_size() || Shared.items_size() ||
                        Shared.shape().id()!=Item.definition_id() || !ValidateShape(Shared.shape())) return false;
                    if (!Data->Materials.Contains(FName(Shared.shape().part().material_id().c_str(),FNAME_Find)))
                    {
                        Error+=TEXT(" material_id");
                        return false;
                    }
                    Shape=TSharedPtr<const Spatial::Shape>(Definition,&Shared.shape());
                }
                if (Shape->layer()!=Ref.layer()) return false;
                auto& Hit=Hits.Add_GetRef({Item.stable_id(),Shape->part().stable_id(),Position,Item.yaw_deg(),Shape,{},Box});
                Error=FString::Printf(TEXT("%s page %d candidate budget"),*Data->Path,I);
                if (!Candidates(Hit,Boxes,Budget)) return false;
            }
        }
        Hits.Sort([](const FSpatialHit& A,const FSpatialHit& B)
        {
            return A.Id==B.Id ? A.Part<B.Part : A.Id<B.Id;
        });
        for (int32 I=1;I<Hits.Num();++I)
        {
            const auto& A=Hits[I-1];
            const auto& B=Hits[I];
            if (A.Id==B.Id && (A.Part==B.Part || A.Yaw!=B.Yaw || A.Position!=B.Position))
            {
                Error=FString::Printf(TEXT("%s conflicting instance %llu part %llu"),*Data->Path,B.Id,B.Part);
                return false;
            }
        }
        Out.Hits=MoveTemp(Hits);
        Out.Ready=true;
        Error.Reset();
        return true;
    }

    bool FSpatialStore::Names(TConstArrayView<uint64> Ids,TMap<uint64,FString>& Out,
                              TArray<FPageRead>& Reads,FString& Error,FPageLease* Lease) const
    {
        Out.Reset();
        if (Ids.IsEmpty()) { Error.Reset(); return true; }
        TSet<int32> Requested;
        Error=Data->Path+TEXT(" unknown stable_id");
        for (uint64 Id : Ids)
        {
            int32 Lo=0,Hi=Data->Labels.Num();
            while (Lo<Hi)
            {
                const int32 M=Lo+(Hi-Lo)/2;
                if (Data->Index.pages(Data->Labels[M]).last_id()<Id) Lo=M+1;
                else Hi=M;
            }
            if (Lo==Data->Labels.Num() || Data->Index.pages(Data->Labels[Lo]).first_id()>Id) return false;
            Requested.Add(Data->Labels[Lo]);
        }
        TUniquePtr<IFileHandle> File(IPlatformFile::GetPlatformPhysical().OpenReadNoBuffering(*Data->Path));
        if (!File) return false;
        int64 Budget=Lease ? FMath::Min(SpatialBudget(),Lease->Remaining) : SpatialBudget();
        TMap<uint64,FString> Cache;
        for (int32 I : Requested)
        {
            const auto& Ref=Data->Index.pages(I);
            const auto Buffer=Data->Acquire(*File,I,Reads,Budget,Error,Lease);
            if (!Buffer) return false;
            const auto& Page=*Buffer->Message;
            if (Page.items_size() || Page.has_shape() ||
                Page.labels_size()!=int32(Ref.block().count()) || Page.labels(0).stable_id()!=Ref.first_id()) return false;
            uint64 Last=0;
            for (const auto& Label : Page.labels())
            {
                if (!ObjectId(Label.name()) || Label.stable_id()<=Last || StableId(Label.name())!=Label.stable_id()) return false;
                Last=Label.stable_id();
                Cache.Add(Last,UTF8_TO_TCHAR(Label.name().c_str()));
            }
            if (Last!=Ref.last_id()) return false;
        }
        for (uint64 Id : Ids) if (!Cache.Contains(Id)) { Error=Data->Path+TEXT(" missing stable_id"); return false; }
        for (uint64 Id : Ids) Out.Add(Id,Cache.FindChecked(Id));
        Error.Reset();
        return true;
    }
}
