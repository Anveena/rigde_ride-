#pragma once
#if WITH_DEV_AUTOMATION_TESTS
#include "World/Terrain/WorldDefinition.h"

// Use only inside a scoped FContactScene::Probe on the flat test profile.
// The route geometry and these G20 collision surfaces are independent inputs.
namespace CourseFixture
{
    inline bool Assemble(FContactScene& Scene,bool Reverse)
    {
        Scene.Materials=FRideWorld::Get().Contacts.Materials;
        TArray<FContactBody> Rows;
        auto Sheet=[&](uint64 Id,uint64 Part,FName Material,FVector P,FVector U,FVector V,EContactRole Role)
        {
            auto& B=Rows.AddDefaulted_GetRef();
            B.Id=Id;
            B.PartId=Part;
            B.Material=Scene.Materials.IndexOfByPredicate([&](const auto& M){return M.Name==Material;});
            B.Role=Role;
            B.Points={P,P+U,P+U+V,P+V};
            B.Indices={0,1,2,0,2,3};
            for (const auto& Vertex : B.Points) B.Bounds+=Vertex;
        };
        Sheet(10,1,TEXT("Earth"),{2000.,-300.,0.},{2000.,0.,320.},{0.,600.,0.},EContactRole::Support);
        Sheet(10,2,TEXT("Wood"),{4000.,-300.,320.},{2000.,0.,0.},{0.,600.,0.},EContactRole::Support);
        Sheet(10,3,TEXT("Earth"),{6000.,-300.,320.},{2000.,0.,-320.},{0.,600.,0.},EContactRole::Support);
        Sheet(20,1,TEXT("Granite"),{5500.,-90.,0.},{0.,0.,180.},{0.,180.,0.},EContactRole::Solid);
        // A low overhang outside the valid grid, inside the starting area.
        Sheet(30,1,TEXT("Wood"),{-800.,-100.,130.},{200.,0.,0.},{0.,200.,0.},EContactRole::Solid);
        for (int32 I=0;I<Rows.Num();++I)
        {
            auto& B=Rows[Reverse ? Rows.Num()-1-I : I];
            if (B.Material==INDEX_NONE || !Scene.AddBody(MoveTemp(B))) return false;
        }
        return true;
    }
}
#endif
