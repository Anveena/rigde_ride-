#pragma once
#include "WorldDefinition.h"

class UProceduralMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;

namespace GradeProfile
{
    inline double Height(const FRideWorld& World, double X, double& Grade)
    {
        const auto& Rows = World.Profile;
        if (Rows.Num()<2) { Grade=0.; return -600000.; }
        int32 Lo = 1, Hi = Rows.Num() - 1;
        while (Lo < Hi)
        {
            const int32 Mid = (Lo + Hi) / 2;
            if (X < Rows[Mid].X) Hi = Mid;
            else Lo = Mid + 1;
        }
        const auto& Face = Rows[Lo];
        Grade = Face.Grade;
        return Face.Z + (X - Face.X) * Grade;
    }

    UMaterialInstanceDynamic* Build(UProceduralMeshComponent& Mesh,UMaterialInterface* Base);
}
