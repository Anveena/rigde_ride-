#include "MountainData.h"
#include "World/Environment/BakedField.h"
#include "World/Terrain/WorldDefinition.h"
#include "Misc/Crc.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"

namespace MountainMap
{
#if !UE_BUILD_SHIPPING
    // Optional mesh preview obstacles. The wheel solver samples the ground
    // behind each step separately from the solid face that stops the axle.
    bool FMap::LoadMeshSolids(const FString& File)
    {
        TArray<FString> Lines;
        if (!FFileHelper::LoadFileToStringArray(Lines,*File) || Lines.IsEmpty() || Lines.Num()>100000)
            return false;
        for (const FString& Row : Lines)
        {
            TArray<FString> Fields;
            if (Row.ParseIntoArray(Fields,TEXT(","),false)!=5) return false;
            double V[5];
            for (int32 I=0; I<5; ++I)
                if (!LexTryParseString(V[I],*Fields[I]) || !FMath::IsFinite(V[I]) || FMath::Abs(V[I])>1000000.)
                    return false;
            if (V[3]<=V[2] || V[4]<=0. || V[4]>60.) return false;
            const FVector Base(V[0],V[1],V[2]);
            Solids.FindOrAdd(Cell(Base)).Add({Base,FVector(V[0],V[1],V[3]),V[4],true});
        }
        UE_LOG(LogTemp,Display,TEXT("Mesh ride loaded %d solid contacts"),Lines.Num());
        return true;
    }
#endif

    bool FMap::LoadLayers(uint32 TerrainCRC)
    {
        const auto& Launch = FRideWorld::Get();
        if (!Launch.Trails.IsEmpty() && !Roads.Load(Launch.Trails, TerrainCRC, Line.Num()))
        {
            UE_LOG(LogTemp, Error, TEXT("Invalid or incompatible trail data: %s"), *Launch.Trails);
            return false;
        }
        if (!Launch.ContactLayer.IsEmpty() && !Contact.Load(Launch.ContactLayer, Roads.DataCRC))
        {
            UE_LOG(LogTemp, Error, TEXT("Invalid or mismatched ground layer %s"), *Launch.ContactLayer);
            return false;
        }
        return true;
    }

    bool FMap::Load(const FString& Path)
    {
        TArray<uint8> Bytes;
        const int64 Size=IFileManager::Get().FileSize(*Path);
        if (Size<16 || Size>16000000 || !FFileHelper::LoadFileToArray(Bytes,*Path)
            || Bytes.Num()!=Size || FMemory::Memcmp(Bytes.GetData(),"ALP1",4)) return false;
        // Header field order is part of the ALP1 file format.
        uint32 Head[3];
        FMemory::Memcpy(Head,Bytes.GetData()+4,12);
        const auto [GuideCount, TreeCount, TerrainCRC] = Head;
        if (GuideCount<100 || GuideCount>10000 || TreeCount>150000 ||
            Size!=16+8*(Region.W*Region.H+Valley.W*Valley.H+GuideCount+TreeCount) ||
            FCrc::MemCrc32(Bytes.GetData()+16,Bytes.Num()-16)!=TerrainCRC) return false;
        const uint8* Cursor=Bytes.GetData()+16;
        for (FGrid* Grid : {&Region,&Valley})
        {
            Grid->P.SetNumUninitialized(Grid->W*Grid->H);
            static_assert(sizeof(FPoint)==8);
            FMemory::Memcpy(Grid->P.GetData(),Cursor,Grid->P.Num()*8);
            Cursor+=Grid->P.Num()*8;
        }
        auto Next=[&]()
        {
            int32 XY[2];
            FMemory::Memcpy(XY,Cursor,8);
            Cursor+=8;
            return FVector2D(XY[0],XY[1]);
        };
        for (uint32 K=0; K<GuideCount; ++K) Line.Add(Next());
        if (!LoadLayers(TerrainCRC)) return false;
        const auto& Launch=FRideWorld::Get();
        Spawn=Launch.GuideIndex;
        if (Spawn<0 || Spawn>=Line.Num()-6) return false;

        for (uint32 K=0; K<TreeCount; ++K)
        {
            const FVector2D XY=Next();
            const FVector P(XY,At(XY.X,XY.Y).Height);
            if (Roads.Active() && Roads.Material(P)==ESurface::Trail) continue;
            AddTree(P);
        }
        UE_LOG(LogTemp,Display,TEXT("Open mountain: %d guide points, %d trunks, start %d"), Line.Num(),Trees.Num(),Spawn);
        return true;
    }

    const FMap& Data()
    {
        static const FMap Map=[]()
        {
            FMap M;
#if !UE_BUILD_SHIPPING
            FString Path=FRideWorld::Get().Mesh;
            if (!Path.IsEmpty())
            {
                if (!M.Imported.Load(Path,M.Line))
                {
                    M.Imported=FMeshRide{};
                    FPlatformMisc::RequestExitWithStatus(false,3);
                    UE_LOG(LogTemp,Error,TEXT("Invalid ride mesh %s"),*Path);
                }
                else if (!(Path=FRideWorld::Get().Solids).IsEmpty() && !M.LoadMeshSolids(Path))
                {
                    M.Solids.Reset();
                    FPlatformMisc::RequestExitWithStatus(false,3);
                    UE_LOG(LogTemp,Error,TEXT("Invalid mesh ride solids %s"),*Path);
                }
                return M;
            }
#endif
            if (const FString& Mountain=FRideWorld::Get().Mountain; !Mountain.IsEmpty() &&
                (!M.Load(Mountain) || !ReadFieldContacts(FRideWorld::Get().Field,M)))
            {
                FPlatformMisc::RequestExitWithStatus(false,3);
                M=FMap{};
                UE_LOG(LogTemp,Error,TEXT("Invalid terrain, route or field file %s"),*Mountain);
            }
            return M;
        }();
        return Map;
    }
}
