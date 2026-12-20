#include "MountainTrails.h"
#include "World/Terrain/WorldDefinition.h"
#include "Simulation/Bike/BikeInteractions.h"
#include "Misc/Crc.h"
#include "Misc/FileHelper.h"

namespace MountainMap
{
    static constexpr double DX=1400./FTrails::Dim;

    static FIntPoint ObjectCell(FVector P)
    {
        return FIntPoint(FMath::FloorToInt32(P.X/1600.),FMath::FloorToInt32(P.Y/1600.));
    }

    const TArray<int32>* FTrails::NearbyFeatures(FVector P) const
    {
        return Local.Find(ObjectCell(P));
    }

    bool FTrails::Load(const FString& Path,uint32 MapCRC,int32 LineCount)
    {
        TArray<uint8> Bytes;
        const int64 Size=IFileManager::Get().FileSize(*Path);
        if (Size<24 || Size>32000000 || !FFileHelper::LoadFileToArray(Bytes,*Path) ||
            Bytes.Num()!=Size) return false;
        // Only the compact and layered encodings are produced by current bakes.
        const bool Layered=FMemory::Memcmp(Bytes.GetData(),"TRLB",4)==0;
        if (!Layered && FMemory::Memcmp(Bytes.GetData(),"TRL2",4)!=0) return false;
        const uint32 Stride=Layered ? 23 : 9;
        const int32 LastKind=int32(Layered ? EObject::Fence : EObject::Boulder);
        uint32 H[5];
        FMemory::Memcpy(H,Bytes.GetData()+4,20);
        if (H[0]!=MapCRC || !H[1] || H[1]>15000 || H[2]>10000 || H[3]>256 ||
            Size!=24+(4+289*Stride)*H[1]+24*H[2]+8*H[3] || FCrc::MemCrc32(Bytes.GetData()+24,Size-24)!=H[4]) return false;
        DataCRC=H[4];
        const uint8* Cursor=Bytes.GetData()+24;
        auto Next=[&](){int32 V; FMemory::Memcpy(&V,Cursor,4); Cursor+=4; return V;};
        Lookup.Init(INDEX_NONE,1008*756);
        for (uint32 K=0;K<H[1];++K)
        {
            const uint32 UV=Next();
            const FIntPoint XY(UV&65535, UV>>16);
            if (XY.X>=1008 || XY.Y>=756) return false;
            int32& Index=Lookup[XY.Y*1008+XY.X];
            if (Index!=INDEX_NONE) return false;
            Index=Tiles.Add(XY);
        }
        Nodes.Reserve(H[1]*289);
        if (Layered)
        {
            Piste.Reserve(H[1]*289);
            GroundMix.Reserve(H[1]*289);
        }
        for (uint32 K=0;K<H[1]*289;++K)
        {
            const int32 Z=Next();
            if (*Cursor>5) return false;
            Nodes.Add({Z,Cursor[0],Cursor[1],Cursor[2],Cursor[3],Cursor[4]});
            Cursor+=5;
            if (Layered)
            {
                int16 Across;
                FMemory::Memcpy(&Across,Cursor,2);
                Cursor+=2;
                const int32 Along=Next();
                Piste.Add({Across,Along,Cursor[0],Cursor[1],Cursor[2],Cursor[3]});
                Cursor+=4;
                GroundMix.Add({Cursor[0],Cursor[1],Cursor[2],Cursor[3]});
                Cursor+=4;
            }
        }
        auto Point=[&]()
        {
            const int32 X=Next(),Y=Next();
            RideSurface::FSurface S{};
            if (!Sample(X,Y,S)) return FVector::ZeroVector;
            return FVector(X,Y,S.Height);
        };
        for (uint32 K=0;K<H[2];++K)
        {
            const int32 Kind=Next();
            const FVector A=Point(), B=Point();
            const int32 Height=Next();
            if (Kind<1 || Kind>LastKind || Height<1 || Height>400 || A.IsZero() || B.IsZero() ||
                FVector::DistSquared2D(A,B)<1. || FVector::DistSquared2D(A,B)>FMath::Square(850.)) return false;
            const int32 Id=Objects.Add({EObject(Kind),A,B,double(Height)});
            const FIntPoint C=ObjectCell((A+B)*.5);
            for (int32 I=-1; I<=1; ++I)
            for (int32 J=-1; J<=1; ++J) Local.FindOrAdd(C+FIntPoint(I,J)).Add(Id);
        }
        for (uint32 K=0;K<H[3];++K)
        {
            const int32 A=Next(),B=Next();
            if (A<0 || B<=A || B>=LineCount) return false;
            Forks.Add({A,B});
        }
        UE_LOG(LogTemp,Display,TEXT("Mountain trails: %d forks, %d features, %d tiles"),Forks.Num(),Objects.Num(),Tiles.Num());
        return true;
    }

    // Same diagonal and coordinates as the fine patches used for rendering.
    bool FTrails::Sample(double X,double Y,RideSurface::FSurface& S) const
    {
        const double U=(705600.-X)/1400., V=(529200.-Y)/1400.;
        if (U<0 || V<0 || U>=1008 || V>=756) return false;
        const int32 T=Tile(int32(U),int32(V));
        if (T==INDEX_NONE) return false;
        const double I=(U-int32(U))*Dim,J=(V-int32(V))*Dim;
        const int32 A=T*289+int32(I)+17*int32(J);
        const double P=Nodes[A].Z, Q=Nodes[A+1].Z, R=Nodes[A+17].Z,D=Nodes[A+18].Z;
        const double F=I-int32(I),G=J-int32(J);
        if (F+G<=1.) S={P+F*(Q-P)+G*(R-P),FVector2D((P-Q)/DX,(P-R)/DX)};
        else S={D+(1.-F)*(R-D)+(1.-G)*(Q-D),FVector2D((R-D)/DX,(Q-D)/DX)};
        return true;
    }

    ESurface FTrails::Paint(FVector P) const
    {
        const double U=(705600.-P.X)/1400., V=(529200.-P.Y)/1400.;
        if (Active() && U>=0 && U<1008 && V>=0 && V<756)
        {
            const int32 T=Tile(int32(U),int32(V));
            if (T!=INDEX_NONE)
            {
                const int32 N=T*289+FMath::RoundToInt32((U-int32(U))*Dim)+17*FMath::RoundToInt32((V-int32(V))*Dim);
                if (Nodes[N].Mat) return ESurface(Nodes[N].Mat);
            }
        }
        return ESurface::Natural;
    }

    ESurface FTrails::Material(FVector P) const
    {
        return Material(P,FRideWorld::Get());
    }

    ESurface FTrails::Material(FVector P,const FRideWorld& World) const
    {
        const ESurface Painted=World.TileMaterials ? Paint(P) : ESurface::Natural;
        return Painted==ESurface::Natural ? World.Background(P.Z) : Painted;
    }

    template<typename Allocator>
    void FTrails::Solids(FVector P,TArray<FRideCapsule,Allocator>& Out) const
    {
        const auto* List=NearbyFeatures(P);
        if (!List) return;
        for (int32 Id : *List)
        {
            const auto& O=Objects[Id];
            if (!O.Solid()) continue;
            const FVector C=(O.A+O.B)*.5;
            if (FVector::DistSquared2D(P,C)>FMath::Square(450.)) continue;
            auto Post=[&](FVector Base,double Radius)
            {
                if (!Out.ContainsByPredicate([&](const FRideCapsule& T){return T.Start.X==Base.X && T.Start.Y==Base.Y;}))
                    Out.Add({Base-FVector(0,0,45),Base+FVector(0,0,O.Height-Radius),Radius,true,TEXT("trail"),Id});
            };
            const auto& Profile=O.Profile();
            if (Profile.Posts==1) Post(C,Profile.Radius);
            else for (int32 J=0;J<Profile.Posts;++J)
                Post(FMath::Lerp(O.A,O.B,double(J)/(Profile.Posts-1)),Profile.Radius);
        }
    }

    template void FTrails::Solids(FVector,TArray<FRideCapsule>&) const;
    template void FTrails::Solids(FVector,FCameraCapsules&) const;
}
