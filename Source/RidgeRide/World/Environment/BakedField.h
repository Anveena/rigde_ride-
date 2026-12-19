#pragma once
#include "CoreMinimal.h"

class UMaterialInterface;

namespace MountainMap
{
    struct FMap;
    constexpr uint32 FieldMagic=0x31465752; // RWF1
    enum : uint8 { EndField=0, GeometryBlock=1, InstanceBlock=2 };

    // The streamed file starts with contacts, followed by independent visual batches.
    // Geometry uses local cm. All normals and tangents are in world space.
    struct FGeometry
    {
        FString Material;
        TArray<FVector> V,N,Tangents;
        TArray<FVector2D> WorldUV,TrackUV,Cover,Marks;
        TArray<FLinearColor> Colors;
        TArray<int32> Faces;
        void Serialize(FArchive& Ar);
        bool Draw(AActor& Owner) const;
    };

    struct FInstances
    {
        FString Model,Material,Label;
        TArray<FTransform> Items;
        int32 Fade=0, Cull=0;
        bool Shadow=true;
        FLinearColor Tint=FLinearColor::White;
        void Serialize(FArchive& Ar);
        bool Draw(AActor& Owner,UMaterialInterface* Base) const;
    };

    bool ReadFieldContacts(const FString& Path,FMap& Map);
    bool DrawField(const FString& Path,AActor& Owner,UMaterialInterface* Base);
}
