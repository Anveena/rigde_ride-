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
};
struct FContactBody : FContactMesh
{
    uint64 Id=0, PartId=0; // Stable contact key is the pair, never the body array index.
    EContactRole Role{};
    int32 Material=0;
    TArray<FSupportFace> UpwardFaces;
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

// Immutable after loading. No renderer, asset paths or player state.
struct FContactScene
{
    TArray<FContactMaterial> Materials;
    TArray<FTrailProfile> Trails;
    TArray<FContactBody> Bodies;
    // Per-world ASCII storage. Offsets survive array growth, world copies and moves.
    TMap<uint64,int64> Instances;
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
    const TCHAR* IndexError=TEXT("");
    int32 VolumeCapacity() const { return FMath::Min(MaxVolumesPerCell,512); }
    // A cursor is valid only for the lifetime of one immutable scene.
    struct FSupportCursor
    {
        const FContactScene* Scene=nullptr;
        FIntPoint Key=FIntPoint::ZeroValue;
        TConstArrayView<int32> List;
    };
    int32 Support(const FVector& P, double& Height, FVector2D& Gradient,FSupportCursor* Cursor=nullptr) const;
    FWorldHit Sweep(const FVector& Start, const FVector& End, double Radius) const;
    void Volumes(const FVector& A, const FVector& B, FVolumeQuery& Work) const;

private:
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
    int32 TileBudget=1024*1024; // Conservative bound on fine-grid references.
    int32 MaxVolumesPerCell=0;
    int64 PrivateIndexBytes=INDEX_NONE;
    int32 FaceBudget=INDEX_NONE; // Optional test quota. Production charges upward faces by byte.
    // Charge map slack and hash storage for each new cell, list slack for every reference.
    static constexpr int64 CellBytes=2*(sizeof(FCell)+sizeof(FIntPoint)+4*sizeof(int32));
    static constexpr int64 LinkBytes=4*sizeof(int32);
    static constexpr int64 FaceBytes=2*sizeof(FSupportFace);
    void IndexSupport(FCell& Target,FIntPoint Key,int32 Index,int64& Bytes);
    void Candidates(const FBox& Region,EContactRole Role,TArray<int32,TInlineAllocator<16>>& Out) const;
};
