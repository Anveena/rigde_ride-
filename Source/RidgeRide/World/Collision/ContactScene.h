#pragma once
#include "CoreMinimal.h"

class FJsonObject;

struct FContactMaterial
{
    FName Name;
    double Resistance=0., Grip=1., Hardness=1., DragPerM=0.;
};

// Adapter for the numeric feature records in existing trail files.
struct FTrailProfile
{
    bool Solid=false, Strike=false, Continuous=false;
    double Radius=0., HeightScale=0., Taper=0., Retention=1.;
    int32 Posts=1;
};

struct FContactMesh
{
    TArray<FVector> Points;
    TArray<int32> Indices;
    FBox Bounds{ForceInit};
#if WITH_DEV_AUTOMATION_TESTS && UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
    bool Read(const FJsonObject& Data);
#endif
};

enum class EContactRole : uint8 { Support, Solid, Volume };
struct FSupportFace
{
    FVector A, U, V, Normal;
    FVector2D Min, Max;
    static bool HeightAt(FVector P,FVector A,FVector U,FVector V,FVector N,double& Z)
    {
        if (N.Z<=1.e-8) return false;
        const double S=((P-A)^V).Z/N.Z, T=(U^(P-A)).Z/N.Z;
        if (S< -1.e-7 || T< -1.e-7 || S+T>1.0000001) return false;
        Z=A.Z+U.Z*S+V.Z*T;
        return Z<=P.Z;
    }
};
struct FContactBody : FContactMesh
{
    uint64 Id=0, PartId=0; // Stable contact key is the pair, never the body array index.
    EContactRole Role{};
    uint8 Layer=5; // Object for legacy eager assembly.
    int32 Material=0;
    bool Before(const FContactBody& Other) const
    {
        return Id!=Other.Id ? Id<Other.Id : PartId<Other.PartId;
    }
private:
    friend struct FContactScene;
    // Relative to the owning scene. AddBody rebuilds the span from geometry.
    int32 FacePage=INDEX_NONE, FirstFace=0, FaceCount=0;
};

struct FWorldHit
{
    int32 Body=INDEX_NONE;
    double Time=1.;
    FVector Normal=FVector::ZeroVector;
    FVector Point=FVector::ZeroVector;
};

struct FVolumeSpan
{
    int32 Body;
    double Start, End;
};

struct FVolumeQuery
{
    TArray<int32,TInlineAllocator<16>> List;
    TArray<FVolumeSpan,TInlineAllocator<8>> Spans;
};

// Instance labels are inserted once during assembly and never removed individually.
// Keep insertion order for enumeration. A zero bucket is empty, others hold index + 1.
class FInstanceLabelIndex
{
    TArray<TPair<uint64,int64>> Entries;
    TArray64<uint32> Buckets;

    uint32 Slot(uint64 Id) const
    {
        const uint32 Mask=uint32(Buckets.Num()-1);
        uint32 I=GetTypeHash(Id)&Mask;
        while (Buckets[I] && Entries[Buckets[I]-1].Key!=Id) I=(I+1)&Mask;
        return I;
    }

public:
    void Reserve(int32 Count)
    {
        if (int64(Count)*2<=Buckets.Num()) return;
        Entries.Reserve(Count);
        // At most four buckets per key, within the assembly's existing table allowance.
        Buckets.Reset();
        Buckets.AddZeroed(FMath::RoundUpToPowerOfTwo64(uint64(Count)*2));
        for (int32 I=0;I<Entries.Num();++I) Buckets[Slot(Entries[I].Key)]=I+1;
    }

    int64 FindOrAdd(uint64 Id,int64 Offset)
    {
        if (int64(Entries.Num())*2>=Buckets.Num() && Entries.Num()<MAX_int32)
            Reserve(Entries.Num()+1);
        uint32& Index=Buckets[Slot(Id)];
        if (Index) return Entries[Index-1].Value;
        if (Entries.Num()==MAX_int32) return INDEX_NONE;
        Index=Entries.Emplace(Id,Offset)+1;
        return Offset;
    }

    const int64* Find(uint64 Id) const
    {
        if (Entries.IsEmpty()) return nullptr;
        const uint32 Index=Buckets[Slot(Id)];
        return Index ? &Entries[Index-1].Value : nullptr;
    }

    void Reset() { Entries.Reset(); Buckets.Reset(); }
    bool Contains(uint64 Id) const { return Find(Id)!=nullptr; }
    int32 Num() const { return Entries.Num(); }
    bool IsEmpty() const { return Entries.IsEmpty(); }
    int64 GetAllocatedSize() const { return Entries.GetAllocatedSize()+Buckets.GetAllocatedSize(); }
    auto begin() const { return Entries.begin(); }
    auto end() const { return Entries.end(); }
};

// Immutable after loading. No renderer, asset paths or player state.
struct FContactScene
{
    TArray<FContactMaterial> Materials;
    TArray<FTrailProfile> Trails;
    TArray<FContactBody> Bodies;
    // History-only references have no geometry. Their local tokens (-2-index)
    // cannot resolve as bodies and expire with this publication.
    using FObjectKey=TPair<uint64,uint64>;
    TArray<FObjectKey> HistoryKeys;
    static int32 HistoryToken(int32 Index) { return -2-Index; }
    const FObjectKey* Historical(int32 Token) const
    {
        if (Token>=INDEX_NONE) return nullptr;
        const int32 Index=-2-Token;
        return HistoryKeys.IsValidIndex(Index) ? &HistoryKeys[Index] : nullptr;
    }
    // Per-world ASCII storage. Offsets survive array growth, world copies and moves.
    FInstanceLabelIndex Instances;
    TArray64<ANSICHAR> Labels;
    TMap<uint64,FString> PartNames;
    FString Label(uint64 Id) const
    {
        const int64* Offset=Instances.Find(Id);
        return Offset ? FString(ANSI_TO_TCHAR(Labels.GetData()+*Offset)) : FString();
    }

#if WITH_DEV_AUTOMATION_TESTS && UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
    bool ReadBodies(const FJsonObject& Data);
#endif
    // The production loader shares one byte allowance with templates and expanded geometry.
    bool AddBody(FContactBody&& Body,int64* Remaining=nullptr);
    // Borrow only while the scene is immutable. Copies own their own pages.
    TConstArrayView<FSupportFace> SupportFaces(int32 Index) const
    {
        const auto& Body=Bodies[Index];
        if (!Body.FaceCount) return {};
        return {FacePages[Body.FacePage].GetData()+Body.FirstFace,Body.FaceCount};
    }
    const TCHAR* IndexError=TEXT("");
    int64 AllocatedBytes() const
    {
        int64 Total=HistoryKeys.GetAllocatedSize()+Materials.GetAllocatedSize()+Trails.GetAllocatedSize()+Bodies.GetAllocatedSize()+
            Instances.GetAllocatedSize()+Labels.GetAllocatedSize()+PartNames.GetAllocatedSize()+Cells.GetAllocatedSize();
        for (const auto& Name : PartNames) Total+=Name.Value.GetAllocatedSize();
        Total+=FacePages.GetAllocatedSize();
        for (const auto& Page : FacePages) Total+=Page.GetAllocatedSize();
        for (const auto& Body : Bodies)
            Total+=Body.Points.GetAllocatedSize()+Body.Indices.GetAllocatedSize();
        for (const auto& Pair : Cells)
        {
            const auto& Cell=Pair.Value;
            Total+=Cell.Supports.GetAllocatedSize()+Cell.Solids.GetAllocatedSize()+
                Cell.Volumes.GetAllocatedSize()+Cell.Tiles.GetAllocatedSize();
            for (const auto& Tile : Cell.Tiles) Total+=Tile.GetAllocatedSize();
        }
        return Total;
    }
    int32 VolumeCapacity() const { return FMath::Min(MaxVolumesPerCell,512); }
    // Local handles never cross a save boundary. Republish the immutable scene
    // by assignment, even if the next world occupies exactly the same address.
    struct FHandle { uint64 Generation=0; int32 Slot=INDEX_NONE; };
    uint64 Generation() const { return Residency.Value; }
    FHandle Handle(int32 Slot) const { return {Generation(),Slot}; }
    const FContactBody* Resolve(FHandle H) const
    {
        return H.Generation==Generation() && Bodies.IsValidIndex(H.Slot) ? &Bodies[H.Slot] : nullptr;
    }

#if WITH_DEV_AUTOMATION_TESTS
    // Scoped synchronous solver fixture. Does not change the installed world.
    static inline thread_local const FContactScene* Probe=nullptr;
#endif
    // Game-thread binding only. Workers receive the immutable material tables.
    mutable TSharedPtr<const FContactScene> Published;
    const FContactScene& ForQuery() const
    {
#if WITH_DEV_AUTOMATION_TESTS
        if (Probe) return *Probe;
#endif
        if (Published) return *Published;
        return *this;
    }
    struct FSupportCursor
    {
        uint64 Generation=0;
        FIntPoint Key=FIntPoint::ZeroValue;
        TConstArrayView<int32> List;
    };
    bool ContactBefore(const FContactBody& X,const FContactBody& Y) const;
    bool InstanceBefore(uint64 X,uint64 Y) const;
    int32 Support(const FVector& P, double& Height, FVector2D& Gradient,FSupportCursor* Cursor=nullptr) const;
    FWorldHit Sweep(const FVector& Start, const FVector& End, double Radius) const;
    void Volumes(const FVector& A, const FVector& B, FVolumeQuery& Work) const;
    void Candidates(const FBox& Region,EContactRole Role,TArray<int32,TInlineAllocator<16>>& Out) const;

private:
    struct FResidency
    {
        static uint64 Next();
        uint64 Value=Next();
        FResidency()=default;
        FResidency(const FResidency&) {}
        FResidency(FResidency&& Other) { Other.Value=Next(); }
        FResidency& operator=(const FResidency&) { Value=Next(); return *this; }
        FResidency& operator=(FResidency&& Other) { Value=Next(); Other.Value=Next(); return *this; }
    } Residency;
    friend struct FObjectTrialAudit;
    friend class FContactIndexTest;
    friend class FSpatialCapacityTest;
    struct FCell
    {
        TArray<int32> Supports,Solids,Volumes;
        TArray<TArray<int32>> Tiles;
    };
    struct FCellKeys : TDefaultMapKeyFuncs<FIntPoint,FCell,false>
    {
        // Mix both grid axes into the low bits used by TMap, including negative cells.
        static uint32 GetKeyHash(FIntPoint Key)
        {
            const uint32 Hash=uint32(Key.X)*0x9e3779b9u+uint32(Key.Y)*0x85ebca6bu;
            return Hash^(Hash>>16);
        }
    };
    TMap<FIntPoint,FCell,FDefaultSetAllocator,FCellKeys> Cells;
    static constexpr int32 TargetFaces=32*1024/sizeof(FSupportFace);
    TArray<TArray<FSupportFace>> FacePages;
    int32 TileBudget=1024*1024; // Conservative bound on fine-grid references.
    int32 MaxVolumesPerCell=0;
    int64 PrivateIndexBytes=INDEX_NONE;
    int32 FaceBudget=INDEX_NONE; // Optional test quota. Production charges upward faces by byte.
    // Charge map slack and hash storage for each new cell, list slack for every reference.
    static constexpr int64 CellBytes=2*(sizeof(FCell)+sizeof(FIntPoint)+4*sizeof(int32));
    static constexpr int64 LinkBytes=4*sizeof(int32);
    static constexpr int64 FaceBytes=2*sizeof(FSupportFace);
    void IndexSupport(FCell& Target,FIntPoint Key,int32 Index,int64& Bytes);
};
