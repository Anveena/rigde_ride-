#pragma once

#include "Debug/RideBaseline.h"
#include "World/Terrain/WorldDefinition.h"
#include <string>

// Native assembly is shared with development-only protocol equivalence tests.
namespace ObjectAssembly
{
    constexpr int32 MaxInstances=10000;
    constexpr int32 MaxWorldInstances=1000000;
    constexpr int32 MaxBytes=16*1024*1024;
    constexpr int32 MaxBlock=1024*1024;

    inline bool ValidId(const std::string& Id)
    {
        if (Id.empty() || Id.size()>96) return false;
        for (const char C : Id)
            if (!(C>='a' && C<='z') && !(C>='A' && C<='Z') && !(C>='0' && C<='9') && C!='_') return false;
        return true;
    }

    template<class T> bool Triple(const T& Values,FVector& V)
    {
        if (Values.size()!=3) return false;
        V=FVector(Values[0],Values[1],Values[2]);
        return !V.ContainsNaN() && V.GetAbsMax()<=4000000.;
    }

    template<class T> bool Geometry(const T& G,FContactMesh& M)
    {
        if (!G.xyz_cm_size() || G.xyz_cm_size()%3 || G.xyz_cm_size()>900000 ||
            !G.indices_size() || G.indices_size()%3 || G.indices_size()>300000) return false;
        M.Points.Reserve(G.xyz_cm_size()/3);
        M.Indices.Reserve(G.indices_size());
        for (int32 I=0;I<G.xyz_cm_size();I+=3)
        {
            const FVector P(G.xyz_cm(I),G.xyz_cm(I+1),G.xyz_cm(I+2));
            if (P.ContainsNaN() || P.GetAbsMax()>4000000.) return false;
            M.Points.Add(P);
            M.Bounds+=P;
        }
        for (const uint32 I : G.indices())
        {
            if (I>=uint32(M.Points.Num())) return false;
            M.Indices.Add(int32(I));
        }
        return true;
    }

    template<class T> bool Body(const T& B,const FContactScene& Scene,FContactBody& V)
    {
        if (!ValidId(B.material_id()) || !Geometry(B.geometry(),V)) return false;
        if constexpr (requires { B.id(); })
        {
            if (!ValidId(B.id())) return false;
            V.Id=FName(UTF8_TO_TCHAR(B.id().c_str()));
        }
        if (B.role()=="solid") V.Role=EContactRole::Solid;
        else if (B.role()=="support") V.Role=EContactRole::Support;
        else if (B.role()=="volume" && V.Points.Num()==8) V.Role=EContactRole::Volume;
        else return false;
        RIDGE_PHASE(Reference);
        // ValidId has already limited this key to ASCII.
        const FName Name(B.material_id().c_str());
        V.Material=Scene.Materials.IndexOfByPredicate([&](const FContactMaterial& M){return Name==M.Name;});
        return V.Material!=INDEX_NONE;
    }

    template<class T> bool Visual(const T& S,FWorldVisual& V)
    {
        if (!ValidId(S.id())) return false;
        V.Id=FName(UTF8_TO_TCHAR(S.id().c_str()));
        if (S.has_panel())
            return S.mesh().empty() && !S.has_yaw_deg() && !S.origin_cm_size() && !S.size_cm_size() &&
                Geometry(S.panel(),V.Panel) && Triple(S.color(),V.Color);
        if (S.mesh().size()>512 || S.mesh().find('\0')!=std::string::npos || S.color_size()) return false;
        V.Mesh=UTF8_TO_TCHAR(S.mesh().c_str());
        V.Yaw=S.yaw_deg();
        return V.Mesh.StartsWith(TEXT("/Game/RidgeRide/Environment/")) && !V.Mesh.Contains(TEXT("..")) &&
            S.has_yaw_deg() && FMath::IsFinite(V.Yaw) && FMath::Abs(V.Yaw)<=360. &&
            Triple(S.size_cm(),V.Size) && V.Size.GetMin()>0. && Triple(S.origin_cm(),V.Origin);
    }

    inline bool Transform(FContactMesh& M,const FVector& Origin,double C,double S)
    {
        // Same six-decimal cm output as the placement compiler.
        auto Cm=[](double X){return FMath::RoundHalfToEven(X*1.e6)/1.e6;};
        M.Bounds=FBox(ForceInit);
        for (FVector& P : M.Points)
        {
            P=FVector(Cm(Origin.X+C*P.X-S*P.Y),Cm(Origin.Y+S*P.X+C*P.Y),Cm(Origin.Z+P.Z));
            if (P.GetAbsMax()>4000000.) return false;
            M.Bounds+=P;
        }
        return true;
    }

    struct FTemplate
    {
        TArray<FContactBody> Parts;
        TArray<FWorldVisual> Visuals;
    };

    struct FAssembly
    {
        FRideWorld& World;
        TMap<FName,FTemplate> Definitions;
        TSet<FName> Seen;
        int64 Remaining=MaxBytes*4;
        int32 InstanceLimit=MaxInstances;

        explicit FAssembly(FRideWorld& InWorld) : World(InWorld) {}

        void Reserve(int32 Count)
        {
            Seen.Reserve(Count);
            World.Contacts.Bodies.Reserve(Count);
            World.Visuals.Reserve(Count);
        }

        bool Place(FName Id,FName Key,const FVector& Origin,double Yaw)
        {
            const FTemplate* Def;
            {
                RIDGE_PHASE(Reference);
                bool Duplicate=false;
                Seen.Add(Id,&Duplicate);
                Def=Definitions.Find(Key);
                if (Id.IsNone() || Duplicate || !Def || Seen.Num()>InstanceLimit) return false;
            }
            if (Origin.ContainsNaN() || Origin.GetAbsMax()>=2000000. ||
                !FMath::IsFinite(Yaw) || FMath::Abs(Yaw)>360.) return false;
            double C,S;
            FMath::SinCos(&S,&C,FMath::DegreesToRadians(Yaw));
            for (const auto& Part : Def->Parts)
            {
                Remaining-=sizeof(Part)+Part.Points.Num()*sizeof(FVector)+Part.Indices.Num()*sizeof(int32);
                if (Remaining<0) return false;
                FContactBody V=Part;
                V.Id=Id;
                if (!Transform(V,Origin,C,S) || !World.Contacts.AddBody(MoveTemp(V))) return false;
            }
            for (const auto& Src : Def->Visuals)
            {
                Remaining-=sizeof(Src)+Src.Panel.Points.Num()*sizeof(FVector)+Src.Panel.Indices.Num()*sizeof(int32)+Src.Mesh.GetAllocatedSize();
                if (Remaining<0) return false;
                auto& V=World.Visuals.Add_GetRef(Src);
                V.Id=Id;
                if (V.Mesh.IsEmpty())
                {
                    if (!Transform(V.Panel,Origin,C,S)) return false;
                }
                else
                {
                    if (!V.Origin.IsZero() || V.Yaw!=0.) return false;
                    V.Origin=Origin;
                    V.Yaw=Yaw;
                }
            }
            return true;
        }
    };
}
