#include "BakedField.h"
#include "World/Terrain/MountainData.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ProceduralMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Serialization/MemoryReader.h"
#include "Misc/Compression.h"
#include "Misc/Crc.h"

namespace MountainMap
{
    class FFieldReader final : public FMemoryReader
    {
    public:
        explicit FFieldReader(const TArray<uint8>& Bytes) : FMemoryReader(Bytes)
        {
            ArMaxSerializeSize=Bytes.Num();
        }
    };

    void FGeometry::Serialize(FArchive& Ar)
    {
        Ar << Material << V << Faces << N << WorldUV << TrackUV << Cover << Marks << Colors << Tangents;
    }

    bool FGeometry::Draw(AActor& Owner) const
    {
        auto* Surface=LoadObject<UMaterialInterface>(nullptr,*Material);
        if (!Surface || V.IsEmpty() || V.Num()!=N.Num() || V.Num()!=Colors.Num() || Faces.Num()%3) return false;
        for (const int32 I : Faces) if (!V.IsValidIndex(I)) return false;
        TArray<FProcMeshTangent> Axes;
        Axes.Reserve(Tangents.Num());
        for (const auto& T : Tangents) Axes.Emplace(T,false);
        auto* Mesh=NewObject<UProceduralMeshComponent>(&Owner);
        Owner.AddInstanceComponent(Mesh);
        Mesh->SetupAttachment(Owner.GetRootComponent());
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Mesh->SetMaterial(0,Surface);
        Mesh->CreateMeshSection_LinearColor(0,V,Faces,N,WorldUV,TrackUV,Cover,Marks,Colors,Axes,false,false);
        Mesh->RegisterComponent();
        return true;
    }

    void FInstances::Serialize(FArchive& Ar)
    {
        Ar << Model << Material << Label << Items << Fade << Cull << Shadow << Tint;
    }

    bool FInstances::Draw(AActor& Owner,UMaterialInterface* Base) const
    {
        auto* ModelAsset=LoadObject<UStaticMesh>(nullptr,*Model);
        if (!ModelAsset || Items.IsEmpty()) return false;
        auto* Part=NewObject<UHierarchicalInstancedStaticMeshComponent>(&Owner);
        Owner.AddInstanceComponent(Part);
        Part->SetupAttachment(Owner.GetRootComponent());
        Part->SetStaticMesh(ModelAsset);
        if (!Material.IsEmpty())
        {
            auto* Override=LoadObject<UMaterialInterface>(nullptr,*Material);
            if (!Override) return false;
            Part->SetMaterial(0,Override);
        }
        else if (Label.IsEmpty())
            Part->CreateDynamicMaterialInstance(0,Base)->SetVectorParameterValue(TEXT("Color"),Tint);
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Part->SetCanEverAffectNavigation(false);
        Part->SetCastShadow(Shadow);
        Part->SetCullDistances(Fade,Cull);
        Part->RegisterComponent();
        Part->AddInstances(Items,false,false,false);
        if (!Label.IsEmpty())
            UE_LOG(LogTemp,Display,TEXT("Field group %s: %d instances, %d LODs"),*Label,Items.Num(),ModelAsset->GetNumLODs());
        return true;
    }

    static bool ReadBlock(FArchive& File,TArray<uint8>& Bytes)
    {
        int32 Raw=0, Packed=0;
        uint32 CRC=0;
        File << Raw << Packed << CRC;
        if (File.IsError() || Raw<=0 || Raw>128*1024*1024 || Packed<=0 || Packed>Raw ||
            Packed>File.TotalSize()-File.Tell()) return false;
        Bytes.SetNumUninitialized(Raw);
        if (Raw==Packed) File.Serialize(Bytes.GetData(),Raw);
        else
        {
            TArray<uint8> Compressed;
            Compressed.SetNumUninitialized(Packed);
            File.Serialize(Compressed.GetData(),Packed);
            if (!FCompression::UncompressMemory(NAME_Zlib,Bytes.GetData(),Raw,Compressed.GetData(),Packed)) return false;
        }
        return !File.IsError() && FCrc::MemCrc32(Bytes.GetData(),Raw)==CRC;
    }

    bool ReadFieldContacts(const FString& Path,FMap& Map)
    {
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*Path));
        if (!File || File->TotalSize()<32) return false;
        uint32 Magic=0, TrailsCRC=0, ContactCRC=0;
        *File << Magic << TrailsCRC << ContactCRC;
        if (Magic!=FieldMagic || TrailsCRC!=Map.Roads.DataCRC || ContactCRC!=Map.Contact.DataCRC) return false;
        TArray<uint8> Bytes;
        if (!ReadBlock(*File,Bytes)) return false;
        FMemoryReader Ar(Bytes);
        int32 Count=0;
        Ar << Count;
        if (Count<0 || Count>500000) return false;
        for (int32 I=0;I<Count;++I)
        {
            FVector P;
            Ar << P;
            if (Ar.IsError() || P.ContainsNaN()) return false;
            Map.AddTree(P);
        }
        Ar << Count;
        if (Count<0 || Count>500000) return false;
        for (int32 I=0;I<Count;++I)
        {
            FRideCapsule Post{};
            Ar << Post.Start << Post.End << Post.Radius;
            if (Ar.IsError() || Post.Start.ContainsNaN() || Post.End.ContainsNaN() ||
                !(Post.Radius>0. && Post.Radius<10000.)) return false;
            Post.bSolid=true;
            Map.Solids.FindOrAdd(Cell(Post.Start)).Add(Post);
        }
        Map.VisualOffset=File->Tell();
        return !Ar.IsError() && Ar.AtEnd() && Map.VisualOffset<File->TotalSize();
    }

    bool DrawField(const FString& Path,AActor& Owner,UMaterialInterface* Base)
    {
        TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*Path));
        if (!File || Data().VisualOffset<=0 || Data().VisualOffset>=File->TotalSize()) return false;
        File->Seek(Data().VisualOffset);
        TArray<uint8> Bytes;
        int32 Sections=0;
        while (!File->AtEnd())
        {
            uint8 Kind=0;
            *File << Kind;
            if (Kind==EndField) return !File->IsError() && File->AtEnd() && Sections>0;
            if (!ReadBlock(*File,Bytes)) return false;
            FFieldReader Ar(Bytes);
            if (Kind==GeometryBlock)
            {
                FGeometry Mesh;
                Mesh.Serialize(Ar);
                if (Ar.IsError() || !Ar.AtEnd() || !Mesh.Draw(Owner)) return false;
                ++Sections;
            }
            else if (Kind==InstanceBlock)
            {
                FInstances Group;
                Group.Serialize(Ar);
                if (Ar.IsError() || !Ar.AtEnd() || !Group.Draw(Owner,Base)) return false;
            }
            else return false;
        }
        return false;
    }
}
