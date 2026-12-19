#pragma once

#include "World/Terrain/WorldDefinition.h"

namespace WorldMessages
{
    struct FSpawn
    {
        FString Name;
        int32 Guide=INDEX_NONE;
        FVector2D XY=FVector2D::ZeroVector;
        double Yaw=0.;
    };

    struct FScene
    {
        FString Id,Level,Mode,Variant;
        TArray<FSpawn> Spawns;
        TArray<FString> Payloads;
        bool Objects=false,External=false,Visuals=false;
        FRideWorld World;
    };

    struct FPayload
    {
        FString Kind;
        int64 Length;
        uint32 Crc;
    };

    struct FCatalog
    {
        FString Default;
        TArray<FScene> Scenes;
        TMap<FString,FPayload> Files;

        bool Load(const FString& Folder,bool Baking,FString& Error);
        bool ReadWorld(const FString& Folder,FScene& Scene,FString& Error) const;

    private:
        bool VerifyTerrain(const FString& Folder,const FScene& Scene,FString& Error) const;
    };
}
