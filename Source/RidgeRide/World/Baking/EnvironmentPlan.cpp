#if WITH_EDITOR
#include "FieldBake.h"
#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"

namespace MountainMap
{
    // The temporary plan has already passed the source schema and asset checks.
    bool FEnvironmentPlan::Read(const FString& Path,int32 GuideCount)
    {
        FString Text;
        TSharedPtr<FJsonObject> Data;
        if (!FFileHelper::LoadFileToString(Text,*Path) ||
            !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Data) || !Data) return false;
        TerrainMaterial=Data->GetStringField(TEXT("terrainMaterial"));
        for (const auto& Entry : Data->GetObjectField(TEXT("slots"))->Values)
        {
            const auto& Row=Entry.Value->AsObject();
            auto& Slot=Slots.Add(FString(Entry.Key));
            Slot.Id=Row->GetStringField(TEXT("id"));
            Slot.Model=Row->GetStringField(TEXT("model"));
            Slot.Material=Row->GetStringField(TEXT("material"));
            Slot.Cull=Row->GetIntegerField(TEXT("cullCm"));
            Slot.Shadow=Row->GetBoolField(TEXT("shadow"));
        }
        const auto& Route=Data->GetObjectField(TEXT("route"));
        Village=Route->GetIntegerField(TEXT("village"));
        RoadStart=Route->GetIntegerField(TEXT("roadStart"));
        RoadEnd=Route->GetIntegerField(TEXT("roadEnd"));
        RockStart=Route->GetIntegerField(TEXT("rockStart"));
        RockEnd=Route->GetIntegerField(TEXT("rockEnd"));
        VergeStart=Route->GetIntegerField(TEXT("vergeStart"));
        AlpineEnd=Route->GetIntegerField(TEXT("alpineEnd"));
        GroveStart=Route->GetIntegerField(TEXT("groveStart"));
        UnderstoryStart=Route->GetIntegerField(TEXT("understoryStart"));
        WoodsStart=Route->GetIntegerField(TEXT("woodsStart"));
        TreeStart=Route->GetIntegerField(TEXT("treeStart"));
        CopseStart=Route->GetIntegerField(TEXT("copseStart"));
        CopseEnd=Route->GetIntegerField(TEXT("copseEnd"));

        auto Indices=[&](const TCHAR* Key,TArray<int32>& Out)
        {
            for (const auto& V : Data->GetArrayField(Key))
            {
                const int32 I=V->AsNumber();
                if (I<0 || I>=GuideCount-1) return false;
                Out.Add(I);
            }
            return true;
        };
        if (!Indices(TEXT("flowers"),Flowers) || !Indices(TEXT("crossings"),Crossings) ||
            !Indices(TEXT("lifts"),Lifts) || !Indices(TEXT("timber"),TimberSites)) return false;
        const auto& Lift=Data->GetArrayField(TEXT("liftCm"));
        if (Lift.Num()!=4) return false;
        LiftX=Lift[0]->AsNumber();
        LiftY=Lift[1]->AsNumber();
        TowerSpacing=Lift[2]->AsNumber();
        TowerCount=Lift[3]->AsNumber();
        const auto& Canopy=Data->GetObjectField(TEXT("canopy"));
        LowBand=Canopy->GetNumberField(TEXT("lowBandCm"));
        ShadeLimit=Canopy->GetNumberField(TEXT("shadeLimitCm"));
        const auto& Cool=Canopy->GetArrayField(TEXT("coolSlopeCm"));
        const auto& Mix=Canopy->GetArrayField(TEXT("broadleafChoice"));
        if (Cool.Num()!=2 || Mix.Num()!=2) return false;
        CoolMin=Cool[0]->AsNumber();
        CoolMax=Cool[1]->AsNumber();
        ShadedShare=Mix[0]->AsNumber();
        OpenShare=Mix[1]->AsNumber();
        FirShare=Canopy->GetNumberField(TEXT("firShare"));
        BirchShare=Canopy->GetNumberField(TEXT("birchShare"));
        for (const auto& Entry : Data->GetObjectField(TEXT("skylineMeters"))->Values)
        {
            auto& Group=Skyline.AddDefaulted_GetRef();
            Group.Slot=Entry.Key;
            for (const auto& Values : Entry.Value->AsArray())
            {
                const auto& P=Values->AsArray();
                if (P.Num()!=6) return false;
                Group.Items.Emplace(FRotator(0.,P[3]->AsNumber(),0.),
                    FVector(P[0]->AsNumber(),P[1]->AsNumber(),P[2]->AsNumber())*100.,
                    FVector(P[4]->AsNumber(),1.,P[5]->AsNumber()));
            }
        }
        return Village>=0 && Village+1<GuideCount && RockStart>0 && RockEnd<GuideCount &&
            CopseStart>=0 && CopseEnd+1<GuideCount && VergeStart>=0 && UnderstoryStart>=0 && TreeStart>=0;
    }

    void AddFieldInstances(FFieldWriter& Writer,const TCHAR* Slot,const TArray<FTransform>& Items)
    {
        const auto* Asset=Writer.Plan.Slots.Find(Slot);
        if (!Asset)
        {
            UE_LOG(LogTemp,Error,TEXT("Missing environment binding %s"),Slot);
            Writer.Invalid=true;
            return;
        }
        FInstances Group;
        Group.Label=Asset->Id;
        Group.Model=Asset->Model;
        Group.Material=Asset->Material;
        Group.Items=Items;
        Group.Shadow=Asset->Shadow;
        Group.Fade=Asset->Cull-3500;
        Group.Cull=Asset->Cull;
        Writer.Write(Group);
    }

    void AddSkyline(FFieldWriter& Owner)
    {
        for (const auto& Group : Owner.Plan.Skyline)
            AddFieldInstances(Owner,*Group.Slot,Group.Items);
    }
}
#endif
