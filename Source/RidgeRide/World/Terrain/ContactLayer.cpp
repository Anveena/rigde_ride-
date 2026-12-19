#include "ContactLayer.h"
#include "Misc/Crc.h"
#include "Misc/FileHelper.h"

bool FRideContactLayer::Load(const FString& Path, uint32 TerrainCRC)
{
    static_assert(sizeof(FPatch)==484);
    TArray<uint8> Bytes;
    if (IFileManager::Get().FileSize(*Path)>49200016 ||
        !FFileHelper::LoadFileToArray(Bytes,*Path) || Bytes.Num()<16 ||
        FMemory::Memcmp(Bytes.GetData(),"RCL1",4)) return false;
    uint32 Header[3];
    FMemory::Memcpy(Header,Bytes.GetData()+4,12);
    const auto* P=Bytes.GetData()+16;
    if (Header[0]!=TerrainCRC || !Header[1] || Bytes.Num()!=16+492LL*Header[1] ||
        FCrc::MemCrc32(P,Bytes.Num()-16)!=Header[2]) return false;
    DataCRC=Header[2];
    TMap<FIntPoint,FPatch> Loaded;
    Loaded.Reserve(Header[1]);
    for (uint32 I=0; I<Header[1]; ++I,P+=492)
    {
        int32 XY[2];
        FMemory::Memcpy(XY,P,8);
        const FIntPoint Key(XY[0],XY[1]);
        if (Key.X<0 || Key.X>=1008*16 || Key.Y<0 || Key.Y>=756*16 || Loaded.Contains(Key)) return false;
        auto& Tile=Loaded.Add(Key);
        FMemory::Memcpy(&Tile,P+8,sizeof(Tile));
        for (float Z : Tile.Z) if (!FMath::IsFinite(Z) || FMath::Abs(Z)>600000.) return false;
        for (uint8 Bits : Tile.Mask) if (Bits>3) return false;
    }
    Tiles=MoveTemp(Loaded);
    UE_LOG(LogTemp,Display,TEXT("RideContact %d patches CRC %08x"),Tiles.Num(),Header[2]);
    return true;
}

bool FRideContactLayer::Sample(double X,double Y,RideSurface::FSurface& Out) const
{
    if (Tiles.IsEmpty()) return false;
    constexpr double Pitch=87.5/9.;
    const double U=(705600.-X)/Pitch,V=(529200.-Y)/Pitch;
    if (U<0 || V<0 || U>=1008*144 || V>=756*144) return false;
    const int32 I=int32(U),J=int32(V);
    const auto* Tile=Tiles.Find({I/9,J/9});
    if (!Tile) return false;
    const double F=U-I,G=V-J;
    const bool First=F+G<=1.;
    if (!(Tile->Mask[I%9+9*(J%9)] & (First ? 1 : 2))) return false;
    const auto* Z=Tile->Z+I%9+10*(J%9);
    const double A=Z[0],B=Z[1],C=Z[10],D=Z[11];
    if (First) Out={A+F*(B-A)+G*(C-A),FVector2D((A-B)/Pitch,(A-C)/Pitch)};
    else Out={D+(1.-F)*(C-D)+(1.-G)*(B-D),FVector2D((C-D)/Pitch,(B-D)/Pitch)};
    return true;
}
