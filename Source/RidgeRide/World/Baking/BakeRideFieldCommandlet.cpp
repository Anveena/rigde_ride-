#include "BakeRideFieldCommandlet.h"
#if WITH_EDITOR
#include "FieldBake.h"
#include "World/Terrain/WorldDefinition.h"
#include "Misc/Compression.h"
#include "Misc/Crc.h"
#include "Misc/Parse.h"
#include "Serialization/BufferArchive.h"

namespace MountainMap
{
    static void WriteBlock(FArchive& File,const TArray<uint8>& Bytes)
    {
        int32 Raw=Bytes.Num();
        uint32 CRC=FCrc::MemCrc32(Bytes.GetData(),Raw);
        int64 Size=0;
        TArray<uint8> Packed;
        if (FCompression::CompressMemoryBound(NAME_Zlib,Size,Raw))
        {
            Packed.SetNumUninitialized(Size);
            if (!FCompression::CompressMemory(NAME_Zlib,Packed.GetData(),Size,Bytes.GetData(),Raw,COMPRESS_BiasSpeed))
                Size=0;
        }
        const bool Compressed=Size>0 && Size<Raw;
        int32 Length=Compressed ? int32(Size) : Raw;
        File << Raw << Length << CRC;
        File.Serialize(Compressed ? Packed.GetData() : const_cast<uint8*>(Bytes.GetData()),Length);
    }

    void FFieldWriter::WriteContacts(const FFieldBake& M,int32 FirstExtraTree)
    {
        uint32 Magic=FieldMagic, TrailsCRC=M.Roads.DataCRC, ContactCRC=M.Contact.DataCRC;
        File << Magic << TrailsCRC << ContactCRC;
        FBufferArchive Bytes;
        int32 Trees=M.Trees.Num()-FirstExtraTree, Posts=0;
        Bytes << Trees;
        for (int32 I=FirstExtraTree; I<M.Trees.Num(); ++I)
        {
            FVector P=M.Trees[I];
            Bytes << P;
        }
        for (const auto& Cell : M.Solids) Posts+=Cell.Value.Num();
        Bytes << Posts;
        for (const auto& Cell : M.Solids)
        for (auto Post : Cell.Value) Bytes << Post.Start << Post.End << Post.Radius;
        WriteBlock(File,Bytes);
        UE_LOG(LogTemp,Display,TEXT("Field contacts: %d added trees, %d solid posts"),Trees,Posts);
    }

    void FFieldWriter::Write(FGeometry& Mesh,const FString& Material)
    {
        if (Mesh.V.IsEmpty()) return;
        uint8 Kind=GeometryBlock;
        File << Kind;
        Mesh.Material=Material;
        FBufferArchive Bytes;
        Mesh.Serialize(Bytes);
        WriteBlock(File,Bytes);
        Mesh=FGeometry{};
    }

    void FFieldWriter::Write(FInstances& Group)
    {
        if (Group.Items.IsEmpty()) return;
        uint8 Kind=InstanceBlock;
        File << Kind;
        FBufferArchive Bytes;
        Group.Serialize(Bytes);
        WriteBlock(File,Bytes);
    }

    void FFieldWriter::Shapes(const TCHAR* Path,FLinearColor Color,const TArray<FTransform>& Items,int32 Cull,int32 FadeRange)
    {
        FInstances Group;
        Group.Model=Path;
        Group.Items=Items;
        Group.Tint=Color;
        Group.Fade=Cull-FadeRange;
        Group.Cull=Cull;
        Write(Group);
    }
}
#endif

int32 UBakeRideFieldCommandlet::Main(const FString& Params)
{
#if WITH_EDITOR
    FString Recipe, Library;
    if (!FParse::Value(*Params,TEXT("Library="),Library) || !Library.StartsWith(TEXT("/Game/RidgeRide/"))) return 1;
    if (!FParse::Value(*Params,TEXT("Recipe="),Recipe) || (Recipe!=TEXT("layered") && Recipe!=TEXT("woodland"))) return 1;
    const auto& World=FRideWorld::Get();
    MountainMap::FFieldBake M;
    if (World.Mountain.IsEmpty() || World.Field.IsEmpty() || !M.Load(World.Mountain)) return 2;
    const int32 Initial=M.Trees.Num();
    const bool Alpine=Recipe==TEXT("layered");
    if (Alpine)
    {
        if (M.Roads.GroundMix.IsEmpty() || !M.Plan.Read(World.Field+TEXT(".json"),M.Line.Num())) return 3;
        M.BuildEnvironment();
    }
    TUniquePtr<FArchive> File(IFileManager::Get().CreateFileWriter(*World.Field));
    if (!File) return 4;
    MountainMap::FFieldWriter Writer{*File, Library, M.Plan};
    Writer.WriteContacts(M,Initial);
    MountainMap::BakeGeometry(Writer,M,Alpine);
    uint8 End=MountainMap::EndField;
    *File << End;
    return File->Close() && !File->IsError() && !Writer.Invalid ? 0 : 5;
#else
    return 1;
#endif
}
