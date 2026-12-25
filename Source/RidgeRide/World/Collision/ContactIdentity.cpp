#include "ContactIdentity.h"
#include "Hash/Blake3.h"
#include "World/Protocol/SpatialStore.h"
#include "World/Terrain/MountainData.h"
#include "World/Terrain/WorldDefinition.h"

namespace
{
    // Same-build scalar bits. Never hash struct padding, FName pool offsets,
    // render assets, acceleration structures, resident addresses or filenames.
    struct FContactDigest
    {
        FBlake3 Hash;
        template<class... T> void Add(const T&... Values)
        {
            (Hash.Update(&Values,sizeof(Values)),...);
        }
        void Point(const FVector& P) { Add(P.X,P.Y,P.Z); }
        void Label(const FString& Text)
        {
            const FString Lower=Text.ToLower();
            Add(Lower.Len());
            Hash.Update(*Lower,Lower.Len()*sizeof(TCHAR));
        }
        void XY(const TArray<FVector2D>& Values)
        {
            Add(Values.Num());
            for (const auto& P : Values) Add(P.X,P.Y);
        }
        TPair<uint64,uint64> LegacyKey() const
        {
            const auto Bytes=Hash.Finalize();
            uint64 A,B;
            FMemory::Memcpy(&A,Bytes.GetBytes(),8);
            FMemory::Memcpy(&B,Bytes.GetBytes()+8,8);
            return {A,B};
        }
    };
}

TPair<uint64,uint64> FContactIdentity::TreeKey(FVector Base)
{
    FContactDigest Key;
    Key.Point(Base);
    return Key.LegacyKey();
}

TPair<uint64,uint64> FContactIdentity::TrailKey(const RideSurface::FFeature& O)
{
    FContactDigest Key;
    Key.Add(O.Kind,O.Height);
    Key.Point(O.A);
    Key.Point(O.B);
    return Key.LegacyKey();
}

TPair<uint64,uint64> FContactIdentity::PostKey(const FRideCapsule& Post)
{
    FContactDigest Key;
    Key.Point(Post.Start);
    Key.Point(Post.End);
    Key.Add(Post.Radius);
    return Key.LegacyKey();
}

bool FContactIdentity::FTable::Add(FKey Key)
{
    const int32 Slot=Keys.Add(Key);
    if (!Key.Key) return false;
    if (int32* Existing=Slots.Find(Key))
    {
        // Some legacy records can coincide. Never bind an ambiguous reference.
        *Existing=INDEX_NONE;
        return false;
    }
    Slots.Add(Key,Slot);
    return true;
}

bool FContactIdentity::IndexObjects(const FContactScene& Scene)
{
    const int64 Count=int64(Scene.Bodies.Num())+Scene.HistoryKeys.Num();
    if (Count>MAX_int32) return false;
    Objects.Keys.Reset();
    Objects.Slots.Reset();
    Objects.Keys.Reserve(int32(Count));
    Objects.Slots.Reserve(int32(Count));
    Resident=Scene.Bodies.Num();
    for (const auto& B : Scene.Bodies)
        if (!B.PartId || !Scene.Materials.IsValidIndex(B.Material) || !Objects.Add({B.Id,B.PartId})) return false;
    for (const auto& Key : Scene.HistoryKeys)
        if (!Objects.Add(Key)) return false;
    return true;
}

#if WITH_DEV_AUTOMATION_TESTS
bool FContactIdentity::RefreshWindow(const FRideWorld& W)
{
    if (!Generation || !W.Partition || BoundStore.Pin()!=W.Partition) return false;
    const auto& Scene=W.Contacts.ForQuery();
    Generation=0;
    if (!IndexObjects(Scene)) return false;
    Generation=Scene.Generation();
    return Generation!=0;
}
#endif

bool FContactIdentity::Build(const FRideWorld& W)
{
    *this=FContactIdentity{};
    const auto& Scene=W.Contacts.ForQuery();
    FContactDigest D;
    D.Add(W.MinX,W.EndX,W.HalfWidth,W.TimedLength,W.FinishX,W.Route,W.LaneCenters.X,W.LaneCenters.Y,
          W.TileMaterials,W.BaseSurface,W.AheadCm,W.GuideIndex,W.StartHeading,W.StartXY.IsSet());
    if (W.StartXY) D.Add(W.StartXY->X,W.StartXY->Y);
    for (const auto& Option : {W.AltitudeBase,W.FirstDescent,W.FirstAscent,W.SnowFromY})
        D.Add(Option.IsSet(),Option.Get(0.));
    D.XY(W.Ramps);
    D.XY(W.Straights);
    D.XY(W.Stations);
    D.XY(W.SnowBands);
    D.Add(W.Profile.Num());
    for (const auto& S : W.Profile) D.Add(S.X,S.Z,S.Grade);
    D.Add(W.Ground.Num());
    for (const auto& G : W.Ground) D.Add(G.Above,G.Type);
    D.Add(Scene.Trails.Num());
    for (const auto& T : Scene.Trails)
        D.Add(T.Solid,T.Strike,T.Continuous,T.Radius,T.HeightScale,T.Taper,T.Retention,T.Posts);

    // Legacy terrain material slots are fixed by the physics loader. Object
    // material bindings use names, including after a catalog permutation.
    TArray<FString> Materials;
    for (const auto& M : Scene.Materials) Materials.Add(M.Name.ToString().ToLower());
    TArray<int32> Sorted;
    D.Add(Materials.Num());
    for (int32 I=0;I<Materials.Num();++I)
    {
        if (I<9) D.Label(Materials[I]);
        Sorted.Add(I);
    }
    Sorted.Sort([&](int32 A,int32 B) { return Materials[A]<Materials[B]; });
    for (int32 I : Sorted)
    {
        const auto& M=Scene.Materials[I];
        D.Label(Materials[I]);
        D.Add(M.Resistance,M.Grip,M.Hardness,M.DragPerM);
    }

    // Mesh winding and face order can decide a normal at a shared edge. Keep
    // the complete ordered mesh as the compatibility boundary. No solver stores
    // a triangle slot beyond its query.
    const auto& Bodies=Scene.Bodies;
    if (!IndexObjects(Scene)) return false;
    Sorted.Reset(Bodies.Num());
    // A streaming window is transient. Its immutable content boundary is the
    // checked directory, including all dependency and geometry page CRCs.
    if (W.Partition)
    {
        D.Label(W.Partition->Identity());
#if WITH_DEV_AUTOMATION_TESTS
        BoundStore=W.Partition;
#endif
    }
    else for (int32 I=0;I<Bodies.Num();++I) Sorted.Add(I);
    Sorted.Sort([&](int32 A,int32 B) { return Bodies[A].Before(Bodies[B]); });
    D.Add(Sorted.Num());
    for (int32 I : Sorted)
    {
        const auto& B=Bodies[I];
        D.Add(B.Id,B.PartId,B.Role);
        D.Label(Scene.Label(B.Id));
        D.Label(Scene.PartNames.FindRef(B.PartId));
        D.Label(Materials[B.Material]);
        D.Add(B.Points.Num());
        for (const auto& P : B.Points) D.Point(P);
        D.Add(B.Indices.Num());
        if (!B.Indices.IsEmpty()) D.Hash.Update(B.Indices.GetData(),uint64(B.Indices.Num())*sizeof(int32));
    }

    // Legacy layers remain order-sensitive (e.g. first road strike). Bind
    // verified layer checksums and loaded terrain, guide and obstacle data.
    const auto& Map=MountainMap::Data();
    D.Add(Map.Roads.DataCRC,Map.Contact.DataCRC,Map.Spawn,Map.Imported.Faces.Num());
    for (const auto& F : Map.Imported.Faces) { D.Point(F.A); D.Point(F.B); D.Point(F.C); }
    D.XY(Map.Line);
    for (const auto* Grid : {&Map.Region,&Map.Valley})
    {
        D.Add(Grid->W,Grid->H,Grid->Step,Grid->X0,Grid->Y0,Grid->P.Num());
        for (const auto& P : Grid->P) D.Add(P.Z);
    }
    TArray<FIntPoint> Cells;
    Map.Solids.GetKeys(Cells);
    Cells.Sort([](FIntPoint A,FIntPoint B) { return A.X!=B.X ? A.X<B.X : A.Y<B.Y; });
    D.Add(Cells.Num());
    for (auto Cell : Cells)
    {
        const auto& Posts=Map.Solids.FindChecked(Cell);
        D.Add(Cell.X,Cell.Y,Posts.Num());
        for (const auto& P : Posts) { D.Point(P.Start); D.Point(P.End); D.Add(P.Radius,P.bSolid); }
    }
    D.Add(Map.Trees.Num());
    for (const auto& P : Map.Trees)
    {
        Trees.Add(TreeKey(P));
        D.Point(P);
    }
    D.Add(Map.Roads.Objects.Num());
    for (const auto& O : Map.Roads.Objects)
    {
        Trails.Add(TrailKey(O));
        D.Add(O.Kind,O.Height);
        D.Point(O.A);
        D.Point(O.B);
    }
    Generation=Scene.Generation();
    Digest=LexToString(D.Hash.Finalize());
    return true;
}

bool FContactIdentity::Current(const FRideWorld& World) const
{
    return Generation && Generation==World.Contacts.ForQuery().Generation();
}

const FContactIdentity::FTable* FContactIdentity::Table(const TCHAR* Source) const
{
    if (!FCString::Strcmp(Source,TEXT("object"))) return &Objects;
    if (!FCString::Strcmp(Source,TEXT("tree"))) return &Trees;
    if (!FCString::Strcmp(Source,TEXT("trail"))) return &Trails;
    return nullptr;
}

bool FContactIdentity::Encode(const TCHAR* Source,int32 Slot,uint64& Id,uint64& Part) const
{
    if (!Generation || !Source) return false;
    Id=Part=0;
    if (Slot==INDEX_NONE) return true;
    const auto* T=Table(Source);
    if (T==&Trails && Slot==-2) { Part=1; return true; } // Continuous trail contact
    if (T==&Objects)
    {
        if (Slot>=Resident) return false;
        if (Slot<INDEX_NONE)
        {
            const int32 Index=-2-Slot;
            if (Index>=Objects.Keys.Num()-Resident) return false;
            Slot=Resident+Index;
        }
    }
    if (!T || !T->Keys.IsValidIndex(Slot)) return false;
    const FKey& Key=T->Keys[Slot];
    const auto* Found=T->Slots.Find(Key);
    if (!Found || *Found!=Slot) return false;
    Id=Key.Key;
    Part=Key.Value;
    return true;
}

bool FContactIdentity::Decode(const TCHAR* Source,uint64 Id,uint64 Part,int32& Slot) const
{
    if (!Generation || !Source) return false;
    if (!Id && !Part) { Slot=INDEX_NONE; return true; }
    const auto* T=Table(Source);
    if (T==&Trails && !Id && Part==1) { Slot=-2; return true; }
    if (!T) return false;
    const auto* Found=T->Slots.Find(FKey(Id,Part));
    if (!Found || *Found==INDEX_NONE) return false;
    Slot=(T==&Objects && *Found>=Resident) ? FContactScene::HistoryToken(*Found-Resident) : *Found;
    return true;
}
