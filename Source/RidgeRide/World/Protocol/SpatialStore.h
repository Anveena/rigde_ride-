#pragma once

#include "CoreMinimal.h"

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

    // The world owns only the directory. Each successful read owns its immutable
    // definitions, candidates and transforms until the caller releases the region.
    class FSpatialStore
    {
    public:
        static TSharedPtr<const FSpatialStore> Open(const FString& Folder,const FString& Scene,
            const FPayload& Directory,const FPayload& Stream,TConstArrayView<FContactMaterial> Materials,FString& Error);
        // Layer uses the protocol enum. Zero selects all layers.
        bool Read(TConstArrayView<FBox> Boxes,FRegion& Out,FString& Error,int32 Layer=0) const;
        bool Names(TConstArrayView<uint64> Ids,TMap<uint64,FString>& Out,TArray<FPageRead>& Reads,FString& Error) const;
    private:
        struct FDirectory;
        TSharedPtr<const FDirectory> Data;
    };
}
