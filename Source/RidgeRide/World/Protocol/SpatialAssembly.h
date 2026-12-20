#pragma once
#include "SpatialStore.h"
#include "World/Terrain/WorldDefinition.h"

namespace WorldMessages
{
    struct FLayerStats
    {
        int64 ReadBytes=0, Pages=0, Items=0, ResidentBytes=0;
    };

    // Single-use worker result. Never publish any part of a failed load.
    struct FAssembly : FPageLease
    {
        FContactScene Scene;
        TArray<FWorldVisual> Visuals;
        TArray<FBox> Boxes;
        // Only viewport corridors need render proxies. Remote contact geometry
        // is still assembled at full resolution and enters the same index.
        TArray<FBox> Views;
        bool LimitDisplay=false;
#if WITH_DEV_AUTOMATION_TESTS
        // Test-only initial seat corridors, before overlap removal.
        TArray<FBox> Arrival;
#endif
        // Ordered HEIGHT and ROUTE arrays have no triangle topology in v1.
        struct FSamples
        {
            uint64 Id, Part;
            uint8 Layer;
            TArray<FVector> Points;
        };
        TArray<FSamples> Samples;
        bool CriticalOnly=false, DetailOnly=false;
        int64 Budget=MAX_int64;
        int64 Bytes=0, GraphicsBytes=0, PanelBytes=0;
        int32 Definitions=0;
        FLayerStats Layers[9]; // 0 = names and common tables, 1..8 = protocol layer
        bool Load(const FSpatialStore& Store,const FContactScene& Base,FString& Error);

    private:
        bool Add(const FSpatialHit& Hit,FString& Error);
        int64 AllocatedBytes() const;
    };
}
