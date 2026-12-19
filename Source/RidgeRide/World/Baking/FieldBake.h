#pragma once
#if WITH_EDITOR
#include "World/Terrain/MountainData.h"
#include "World/Environment/BakedField.h"

namespace MountainMap
{
    // Authoring inputs are resolved by the build. The installed game only reads RWF1.
    struct FEnvironmentPlan
    {
        struct FSlot
        {
            FString Id, Model, Material;
            int32 Cull=0;
            bool Shadow=true;
        };
        struct FBackdrop { FString Slot; TArray<FTransform> Items; };
        TMap<FString,FSlot> Slots;
        TArray<FBackdrop> Skyline;
        TArray<int32> Flowers, Crossings, Lifts, TimberSites;
        FString TerrainMaterial;
        int32 Village=0, RoadStart=0, RoadEnd=0, RockStart=0, RockEnd=0;
        int32 VergeStart=0, AlpineEnd=0, GroveStart=0, UnderstoryStart=0, WoodsStart=0;
        int32 TreeStart=0, CopseStart=0, CopseEnd=0, TowerCount=0;
        double LiftX=0., LiftY=0., TowerSpacing=0.;
        double LowBand=0., ShadeLimit=0., CoolMin=0., CoolMax=0.;
        double ShadedShare=0., OpenShare=0., FirShare=0., BirchShare=0.;

        bool Read(const FString& Path,int32 GuideCount);
        bool Street(int32 K) const { return K>=RoadStart && K<=RoadEnd; }
    };

    struct FFieldBake : FMap
    {
        FEnvironmentPlan Plan;
        TArray<FTransform> Lodges,Cottages,Rails;
        TArray<FTransform> Chalets,Fences,Lamps,Crags,Towers,Cabins,Cables;
        TArray<FTransform> Timber,Streamers[3];
        void BuildEnvironment();
        void BuildVillage();
        void BuildLift();
        void BuildOutcrops();
        void BuildLandmarks();
        void ThickenWoods();
        void CopseEdges();
    };

    struct FFieldWriter
    {
        FArchive& File;
        FString Library;
        const FEnvironmentPlan& Plan;
        bool Invalid=false;
        void WriteContacts(const FFieldBake& M, int32 FirstExtraTree);
        void Write(FGeometry& Mesh, const FString& Material);
        void Write(FInstances& Group);
        void Shapes(const TCHAR* Path,FLinearColor Color,const TArray<FTransform>& Items,int32 Cull,int32 FadeRange=3000);
    };

    inline constexpr const TCHAR* CubePath=TEXT("/Engine/BasicShapes/Cube.Cube");
    void AddFieldInstances(FFieldWriter& Writer,const TCHAR* Slot,const TArray<FTransform>& Items);
    void AddSkyline(FFieldWriter& Writer);
    void DressVerge(FFieldWriter& Writer,const FMap& Map);
    void DressUnderstory(FFieldWriter& Writer,const FMap& Map);
    bool NearWindfall(const FTrails& Roads,const FVector& P);
    void BakeGeometry(FFieldWriter& Writer,const FFieldBake& Map,bool Alpine);
}
#endif
