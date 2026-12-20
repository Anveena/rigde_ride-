#pragma once

#include "CoreMinimal.h"
#include <atomic>

struct FContactMaterial;
namespace ridge::runtime { class Shape; }

namespace WorldMessages
{
    struct FPayload;
    struct FSpatialHit
    {
        uint64 Id,Part;
        FVector Position;
        double Yaw;
        TSharedPtr<const ridge::runtime::Shape> Definition;
        TArray<int32> CandidateTriangles;
        FBox Bounds{ForceInit};
    };

    struct FPageRead { int32 Page; int64 Offset; uint32 Length; };
    struct FRegion
    {
        bool Ready=false;
        TArray<FSpatialHit> Hits;
        TArray<FPageRead> Reads;
    };

    struct FDecodedPage;
    // Strong ownership belongs exclusively to live assemblies. The directory
    // has only weak references. Synchronous reference queries bypass the cache.
    struct FPageLease
    {
#if WITH_DEV_AUTOMATION_TESTS
        bool ReverseReads=false;
#endif
        TSharedPtr<std::atomic<bool>> Cancelled;
        TMap<int32,TSharedPtr<const FDecodedPage>> Pages;
        int64 SharedBytes=0, SharedHits=0;
        int64 Remaining=MAX_int64;
        bool Stopped() const { return Cancelled && Cancelled->load(); }
        int64 OverlapBytes(const FPageLease& Other,const FPageLease* Exclude=nullptr) const;
    };

    // The world owns only the directory. Each successful read owns its immutable
    // definitions, candidates and transforms until the caller releases the region.
    class FSpatialStore
    {
    public:
        static TSharedPtr<const FSpatialStore> Open(const FString& Folder,const FString& Scene,
            const FPayload& Directory,const FPayload& Stream,TConstArrayView<FContactMaterial> Materials,FString& Error);
        const FString& Identity() const { return Fingerprint; }
        // Layer uses the protocol enum. Zero selects all layers.
        bool Read(TConstArrayView<FBox> Boxes,FRegion& Out,FString& Error,int32 Layer=0,FPageLease* Lease=nullptr) const;
        bool Names(TConstArrayView<uint64> Ids,TMap<uint64,FString>& Out,TArray<FPageRead>& Reads,FString& Error,
            FPageLease* Lease=nullptr) const;
    private:
        FString Fingerprint;
        struct FDirectory;
        TSharedPtr<const FDirectory> Data;
    };
}
