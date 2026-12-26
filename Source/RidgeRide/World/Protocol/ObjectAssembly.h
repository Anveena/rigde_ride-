#pragma once

#include "Debug/RideBaseline.h"
#include "World/Terrain/WorldDefinition.h"
#include <array>
#include <string>

// Native assembly is shared with development-only protocol equivalence tests.
namespace ObjectAssembly
{
    // MaxInstances and MaxBytes apply only to the frozen A/B/C/D trial readers.
    constexpr int32 MaxInstances=10000;
    constexpr int32 MaxBytes=16*1024*1024;
    constexpr int32 MaxBlock=1024*1024;

    inline bool ValidId(const std::string& Id)
    {
        if (Id.empty() || Id.size()>96) return false;
        for (const char C : Id)
            if (!(C>='a' && C<='z') && !(C>='A' && C<='Z') && !(C>='0' && C<='9') && C!='_') return false;
        return true;
    }

    inline bool ObjectId(const std::string& Id)
    {
        return ValidId(Id) && FCharAnsi::IsAlpha(Id.front()) && FCStringAnsi::Stricmp(Id.c_str(),"none")!=0;
    }

    constexpr uint64 Basis=14695981039346656037ull;
    inline uint64 Mix(uint64 Hash,uint8 Byte) { return (Hash^Byte)*1099511628211ull; }

    inline uint64 StableId(const std::string& Name)
    {
        uint64 Hash=Basis;
        for (char C : Name) Hash=Mix(Hash,uint8(FCharAnsi::ToLower(C)));
        return Hash;
    }

    // Per assembly, remember one fully checked run of leading bytes. Compare
    // the bytes themselves, never a hash, before continuing the stable ID.
    struct FLabelPrefix
    {
        uint64 Bytes=0, Hash=0;
    };

    inline uint64 CheckedId(const std::string& Name,FLabelPrefix* Prefix=nullptr)
    {
        static constexpr auto Fold=[]
        {
            std::array<uint8,256> Table{};
            for (int C='A';C<='Z';++C) Table[C]=uint8(C+'a'-'A');
            for (int C='a';C<='z';++C) Table[C]=uint8(C);
            for (int C='0';C<='9';++C) Table[C]=uint8(C);
            Table['_']='_';
            return Table;
        }();
        if (Name.empty() || Name.size()>96 || Fold[uint8(Name.front())]<'a' ||
            (Name.size()==4 && !FCStringAnsi::Stricmp(Name.c_str(),"none"))) return 0;
        uint64 Id=Basis;
        size_t I=0;
        if (Prefix && Name.size()>=sizeof(Prefix->Bytes))
        {
            uint64 Bytes;
            FMemory::Memcpy(&Bytes,Name.data(),sizeof(Bytes));
            if (Prefix->Bytes==Bytes && Prefix->Hash)
            {
                Id=Prefix->Hash;
                I=sizeof(Bytes);
            }
            else
            {
                for (;I<sizeof(Bytes);++I)
                {
                    const uint8 B=Fold[uint8(Name[I])];
                    if (!B) return 0;
                    Id=Mix(Id,B);
                }
                *Prefix={Bytes,Id};
            }
        }
        for (;I<Name.size();++I)
        {
            const uint8 B=Fold[uint8(Name[I])];
            if (!B) return 0;
            Id=Mix(Id,B);
        }
        return Id;
    }

    inline std::string LegacyPart(const std::string& Role,const FContactMesh& Mesh)
    {
        uint64 Hash=Basis;
        auto Append=[&](uint64 Word,int32 Size)
        {
            for (int32 I=0;I<Size;++I) { Hash=Mix(Hash,uint8(Word)); Word>>=8; }
        };
        for (const auto& P : Mesh.Points)
            for (double V : {P.X,P.Y,P.Z}) Append(uint64(int64(FMath::RoundHalfToEven(V*1.e6))),8);
        for (int32 I : Mesh.Indices) Append(uint32(I),4);
        return Role+"_"+TCHAR_TO_ANSI(*FString::Printf(TEXT("%016llx"),Hash));
    }

    inline uint64 StoreLabel(FContactScene& Scene,const std::string& Label,uint64 Id,bool Unique,uint64 Expected)
    {
        if (!Id || (Expected && Id!=Expected)) return 0;
        const int64 Offset=Scene.Labels.Num();
        const int64 Stored=Scene.Instances.FindOrAdd(Id,Offset);
        if (Stored!=Offset) return Unique || Stored==INDEX_NONE ? 0 : Id;
        Scene.Labels.Append(Label.c_str(),int64(Label.size()+1));
        return Id;
    }

    inline uint64 Remember(FContactScene& Scene,const std::string& Label,bool Unique,uint64 Expected=0)
    {
        return StoreLabel(Scene,Label,StableId(Label),Unique,Expected);
    }

    template<class T> bool Triple(const T& Values,FVector& V)
    {
        if (Values.size()!=3) return false;
        V=FVector(Values[0],Values[1],Values[2]);
        return !V.ContainsNaN() && V.GetAbsMax()<=4000000.;
    }

    template<class T> bool Geometry(const T& G,FContactMesh& M)
    {
        if (!G.xyz_cm_size() || G.xyz_cm_size()%3 ||
            !G.indices_size() || G.indices_size()%3) return false;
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

    template<class T> bool Body(const T& B,FContactScene& Scene,FContactBody& V)
    {
        if (!ValidId(B.material_id()) || !Geometry(B.geometry(),V)) return false;
        if constexpr (requires { B.id(); })
        {
            if (!ValidId(B.id())) return false;
            V.Id=Remember(Scene,B.id(),false);
        }
        if (B.role()=="solid") V.Role=EContactRole::Solid;
        else if (B.role()=="support") V.Role=EContactRole::Support;
        else if (B.role()=="volume" && V.Points.Num()==8) V.Role=EContactRole::Volume;
        else return false;
        RIDGE_PHASE(Reference);
        // ValidId has already limited this key to ASCII.
        const FName Name(B.material_id().c_str(),FNAME_Find);
        V.Material=Scene.Materials.IndexOfByPredicate([&](const FContactMaterial& M){return Name==M.Name;});
        return V.Material!=INDEX_NONE;
    }

    template<class T> bool Visual(const T& S,FWorldVisual& V,FContactScene& Scene)
    {
        if (!ValidId(S.id())) return false;
        V.Id=Remember(Scene,S.id(),false);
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
        std::string KeyText;
        TArray<FContactBody> Parts;
        TArray<FWorldVisual> Visuals;
    };

    // Scoped to the immutable part of one load. Borrow only the templates,
    // never text owned by a chunk, which expires before the next block.
    class FDefinitionCursor
    {
        friend struct FAssembly;
        const TMap<FName,FTemplate>& Source;
        const FTemplate* Recent=nullptr;
        const FTemplate* Previous=nullptr;

    public:
        explicit FDefinitionCursor(const TMap<FName,FTemplate>& InSource) : Source(InSource) {}

        const FTemplate* Match(const std::string& Text) const
        {
            if (Recent && Text==Recent->KeyText) return Recent;
            if (Previous && Text==Previous->KeyText) return Previous;
            return nullptr;
        }

    private:
        const FTemplate* Resolve(FName Key,const std::string& Text)
        {
            const FTemplate* Result=Source.Find(Key);
            // FName can fold case. Never cache a failed exact match.
            if (!Result || Text!=Result->KeyText) return nullptr;
            Previous=Recent;
            Recent=Result;
            return Result;
        }
    };

    struct FAssembly
    {
        FRideWorld& World;
        TMap<FName,FTemplate> Definitions;
        int64 Remaining=MAX_int64;
        const TCHAR* Failure=TEXT("");
        int64 Faces=0;
        FBox Bounds{ForceInit};
        uint64 First=0,Last=0;
        int32 ExpectedCount=0;
        FLabelPrefix LastPrefix;

        explicit FAssembly(FRideWorld& InWorld) : World(InWorld) {}

        static int64 MeshBytes(const FContactMesh& M)
        {
            return int64(M.Points.Num())*sizeof(FVector)+int64(M.Indices.Num())*sizeof(int32);
        }

        // No reservation from an unverified total. Use the cheapest possible expansion
        // to reject impossible worlds, then charge the actual templates and index.
        bool Reserve(int32 Count)
        {
            int64 Minimum=MAX_int64;
            int32 Parts=MAX_int32,Views=MAX_int32;
            for (const auto& Pair : Definitions)
            {
                const auto& Def=Pair.Value;
                Parts=FMath::Min(Parts,Def.Parts.Num());
                Views=FMath::Min(Views,Def.Visuals.Num());
                int64 Cost=0;
                for (const auto& P : Def.Parts) Cost+=2*sizeof(P)+MeshBytes(P);
                for (const auto& V : Def.Visuals) Cost+=2*sizeof(V)+MeshBytes(V.Panel)+V.Mesh.GetAllocatedSize();
                Minimum=FMath::Min(Minimum,Cost);
            }
            if (Count<=0 || Definitions.IsEmpty()) return false;
            const int64 TableBytes=Count*int64(2*(sizeof(TPair<uint64,int64>)+4*sizeof(int32)));
            if (Remaining<TableBytes || Minimum>(Remaining-TableBytes)/Count ||
                Parts>MAX_int32/Count || Views>MAX_int32/Count) return false;
            Remaining-=TableBytes;
            ExpectedCount=Count;
            World.Contacts.Instances.Reserve(Count);
            World.Contacts.Bodies.Reserve(Parts*Count);
            World.Visuals.Reserve(Views*Count);
            return true;
        }

        bool Place(const std::string& Label,FName Key,const FVector& Origin,double Yaw)
        {
            return PlaceWith(Label,Origin,Yaw,0,[&]{ return Definitions.Find(Key); });
        }

        bool PlaceInstance(const std::string& Label,const std::string& Reference,const FVector& Origin,
                           double Yaw,uint64 Expected,FDefinitionCursor& Cursor)
        {
            // Only an exact match to an already validated definition can skip
            // the identifier scan. Instance labels and stable IDs are never reused.
            if (&Cursor.Source!=&Definitions) return false;
            const FTemplate* Cached=Cursor.Match(Reference);
            if (!Cached && !ObjectId(Reference)) return false;
            const FName Key=Cached ? FName() : FName(Reference.c_str(),FNAME_Find);
            return PlaceWith(Label,Origin,Yaw,Expected,[&]
            {
                return Cached ? Cached : Cursor.Resolve(Key,Reference);
            });
        }

    private:
        template<class Lookup>
        bool PlaceWith(const std::string& Label,const FVector& Origin,double Yaw,uint64 Expected,Lookup FindDefinition)
        {
            const FTemplate* Def;
            uint64 Id;
            Failure=TEXT(" budget");
            Remaining-=int64(Label.size()+1)*2;
            if (Remaining<0) return false;
            Failure=TEXT("");
            {
                RIDGE_PHASE(Reference);
                Def=FindDefinition();
                if (!Def) return false;
                Id=CheckedId(Label,&LastPrefix);
                if (!Id) return false;
                // Reserve inside the measured phase. The index uses at most
                // 32 of the 64 budgeted bytes per entry. Cap the initial hint
                // and continue charging every actual name, including its NUL.
                if (!First && ExpectedCount)
                    World.Contacts.Labels.Reserve(int64(ExpectedCount)*FMath::Min<int64>(Label.size()+1,16));
                Id=StoreLabel(World.Contacts,Label,Id,true,Expected);
                if (!Id) { Failure=TEXT(" duplicate or conflicting stable_id"); return false; }
            }
            if (!First) First=Id;
            Last=Id;
            if (Origin.ContainsNaN() || Origin.GetAbsMax()>4000000. ||
                !FMath::IsFinite(Yaw) || FMath::Abs(Yaw)>360.) return false;
            double C,S;
            FMath::SinCos(&S,&C,FMath::DegreesToRadians(Yaw));
            for (const auto& Part : Def->Parts)
            {
                Remaining-=2*sizeof(Part)+MeshBytes(Part);
                if (Remaining<0) { Failure=TEXT(" body budget"); return false; }
                FContactBody V=Part;
                V.Id=Id;
                if (!Transform(V,Origin,C,S)) return false;
                Faces+=V.Indices.Num()/3;
                Bounds+=V.Bounds;
                if (!World.Contacts.AddBody(MoveTemp(V),&Remaining))
                {
                    Failure=World.Contacts.IndexError;
                    return false;
                }
            }
            for (const auto& Src : Def->Visuals)
            {
                Remaining-=2*sizeof(Src)+MeshBytes(Src.Panel)+Src.Mesh.GetAllocatedSize();
                if (Remaining<0 || World.Visuals.Num()==MAX_int32) { Failure=TEXT(" visual budget"); return false; }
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
