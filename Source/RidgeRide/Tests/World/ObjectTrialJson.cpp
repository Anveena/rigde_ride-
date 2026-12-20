#if WITH_DEV_AUTOMATION_TESTS && UE_BUILD_DEVELOPMENT && PLATFORM_WINDOWS
#include "World/Terrain/WorldDefinition.h"
#include "World/Protocol/ObjectAssembly.h"
#include "Dom/JsonObject.h"
#include "Debug/RideBaseline.h"

// Only the isolated A/C comparison fixtures use the old expanded JSON rows.
namespace
{
    using FRows=TArray<TSharedPtr<FJsonValue>>;
}

bool FContactMesh::Read(const FJsonObject& Data)
{
    const FRows *Vertices=nullptr, *Triangles=nullptr;
    if (!Data.TryGetArrayField(TEXT("vertices"),Vertices) ||
        !Data.TryGetArrayField(TEXT("indices"),Triangles) || Triangles->IsEmpty() || Triangles->Num()%3) return false;
    for (const auto& Item : *Vertices)
    {
        const FRows* XYZ=nullptr;
        FVector P;
        if (!Item->TryGetArray(XYZ) || XYZ->Num()!=3 || !(*XYZ)[0]->TryGetNumber(P.X) ||
            !(*XYZ)[1]->TryGetNumber(P.Y) || !(*XYZ)[2]->TryGetNumber(P.Z) || P.ContainsNaN() ||
            P.GetAbsMax()>4000000.) return false;
        Points.Add(P);
        Bounds+=P;
    }
    for (const auto& Item : *Triangles)
    {
        int32 Index;
        if (!Item->TryGetNumber(Index) || !Points.IsValidIndex(Index)) return false;
        Indices.Add(Index);
    }
    return true;
}

bool FContactScene::ReadBodies(const FJsonObject& Data)
{
    const FRows* Rows=nullptr;
    if (!Data.TryGetArrayField(TEXT("bodies"),Rows)) return false;
    for (const auto& Row : *Rows)
    {
        const TSharedPtr<FJsonObject>* M=nullptr;
        FContactBody V;
        FString Name, Role, MaterialName;
        if (!Row->TryGetObject(M) || !(*M)->TryGetStringField(TEXT("id"),Name) ||
            !(*M)->TryGetStringField(TEXT("role"),Role) ||
            !(*M)->TryGetStringField(TEXT("material"),MaterialName) || !V.Read(**M)) return false;
        {
            RIDGE_PHASE(Reference);
            const FName MaterialId(*MaterialName);
            V.Material=Materials.IndexOfByPredicate([&](const FContactMaterial& M){ return M.Name==MaterialId; });
            if (V.Material==INDEX_NONE) return false;
        }
        V.Id=ObjectAssembly::Remember(*this,TCHAR_TO_UTF8(*Name),false);
        if (Role==TEXT("support")) V.Role=EContactRole::Support;
        else if (Role==TEXT("solid")) V.Role=EContactRole::Solid;
        else if (Role==TEXT("volume") && V.Points.Num()==8) V.Role=EContactRole::Volume;
        else return false;
        if (!AddBody(MoveTemp(V))) return false;
    }
    return true;
}

bool FWorldVisual::Read(const FJsonObject& Data,FContactScene& Scene)
{
    auto Triple=[&](const TCHAR* Key,FVector& V)
    {
        const FRows* A=nullptr;
        return Data.TryGetArrayField(Key,A) && A->Num()==3 &&
            (*A)[0]->TryGetNumber(V.X) && (*A)[1]->TryGetNumber(V.Y) && (*A)[2]->TryGetNumber(V.Z) &&
            !V.ContainsNaN();
    };
    FString Name;
    if (!Data.TryGetStringField(TEXT("id"),Name) || Name.IsEmpty() || Name.Len()>=NAME_SIZE) return false;
    Id=ObjectAssembly::Remember(Scene,TCHAR_TO_UTF8(*Name),false);
    if (!Data.HasField(TEXT("mesh"))) return Triple(TEXT("color"),Color) && Panel.Read(Data);
    return Data.TryGetStringField(TEXT("mesh"),Mesh) && !Mesh.IsEmpty() &&
        Triple(TEXT("origin"),Origin) && Triple(TEXT("size"),Size) && Size.GetMin()>0. &&
        Data.TryGetNumberField(TEXT("yaw"),Yaw) && FMath::IsFinite(Yaw);
}

#endif
