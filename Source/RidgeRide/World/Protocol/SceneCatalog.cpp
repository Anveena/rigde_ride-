#include "RuntimeMessages.h"
#include "ObjectAssembly.h"
#include "HAL/FileManager.h"
#include "Misc/Crc.h"
#include "Misc/Paths.h"

THIRD_PARTY_INCLUDES_START
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "World/runtime.pb.h"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace WorldMessages
{
    namespace Proto = ridge::runtime;
    using ObjectAssembly::ValidId;

    static bool Pairs(const google::protobuf::RepeatedPtrField<Proto::Pair>& Rows,TArray<FVector2D>& Out)
    {
        for (const auto& Item : Rows)
        {
            if (!Item.has_first() || !Item.has_second() || !FMath::IsFinite(Item.first()) ||
                !FMath::IsFinite(Item.second()) || (!Out.IsEmpty() && Item.first()<=Out.Last().X)) return false;
            Out.Emplace(Item.first(),Item.second());
        }
        return true;
    }

    static bool Point(const Proto::Start& P,FVector2D& XY,double& Yaw)
    {
        XY=FVector2D(P.x_cm(),P.y_cm());
        Yaw=P.yaw_deg();
        return P.has_x_cm() && P.has_y_cm() && P.has_yaw_deg() && !XY.ContainsNaN() &&
            FMath::IsFinite(Yaw) && FMath::Abs(Yaw)<=360. && FMath::Abs(XY.X)<=705600. && FMath::Abs(XY.Y)<=529200.;
    }

    static bool Profile(const Proto::World& Data,FRideWorld& W)
    {
        const auto& P=Data.profile();
        W.MinX=P.min_x_cm();
        W.HalfWidth=P.half_width_cm();
        TArray<FVector2D> Rows;
        if (!P.has_min_x_cm() || !FMath::IsFinite(W.MinX) || W.MinX < -4000000. ||
            !P.has_half_width_cm() || !FMath::IsFinite(W.HalfWidth) || W.HalfWidth<=0. || W.HalfWidth>4000000. ||
            !Pairs(P.sections(),Rows) || Rows.IsEmpty() || Rows[0].X<=W.MinX || Rows.Last().X>4000000. ||
            !Pairs(P.snow_bands(),W.SnowBands) || !Pairs(P.ramps(),W.Ramps) ||
            !Pairs(P.straights(),W.Straights)) return false;
        double Previous=W.MinX;
        for (const auto& Band : W.SnowBands)
        {
            if (Band.X<Previous || Band.X>=Band.Y || Band.Y>Rows.Last().X) return false;
            Previous=Band.Y;
        }
        double Height=0.;
        if (P.has_height_cm())
        {
            Height=P.height_cm();
            FVector2D XY;
            if (W.HasDrills() || !W.SnowBands.IsEmpty() || P.has_timed_length_cm() || Rows.Num()!=1 ||
                !FMath::IsFinite(Height) || Height<=-590000. || Height>4000000. ||
                !P.has_surface() || P.surface()>uint32(RideSurface::ESurface::Scree) ||
                !Point(Data.start(),XY,W.StartHeading) || XY.X<W.MinX || XY.X>Rows.Last().X ||
                FMath::Abs(XY.Y)>W.HalfWidth) return false;
            W.StartXY=XY;
            W.BaseSurface=RideSurface::ESurface(P.surface());
        }
        else
        {
            W.TimedLength=P.timed_length_cm();
            if (Data.has_start() || P.has_surface() || !FMath::IsFinite(W.TimedLength) ||
                W.TimedLength<=0. || W.Straights.IsEmpty()) return false;
        }
        W.Profile.Add({W.MinX,Height,0.});
        for (const auto& Row : Rows)
        {
            const auto& Prev=W.Profile.Last();
            if (Row.Y<0. && !W.FirstDescent) W.FirstDescent=Prev.X;
            if (Row.Y>0. && !W.FirstAscent) W.FirstAscent=Prev.X;
            const double Z=Prev.Z+(Row.X-Prev.X)*Row.Y;
            if (!FMath::IsFinite(Z) || Z<=-590000. || Z>4000000.) return false;
            W.Profile.Add({Row.X,Z,Row.Y});
        }
        W.EndX=W.Profile.Last().X;
        return true;
    }

    static bool WorldData(const Proto::World& Data,FScene& Entry,FString& Error)
    {
        auto& W=Entry.World;
        Error=TEXT("world.fog/light/altitude");
        if (Data.fog_size()!=5 || (Data.has_light() && Data.light()!="daylight") ||
            !FMath::IsFinite(Data.altitude_meters()) || !FMath::IsFinite(Data.snow_from_y_cm())) return false;
        for (double N : Data.fog()) if (!FMath::IsFinite(N) || N<0. || N>MAX_flt) return false;
        W.FogStart=Data.fog(0);
        W.FogDensity=Data.fog(1);
        W.FogColor=FLinearColor(float(Data.fog(2)),float(Data.fog(3)),float(Data.fog(4)));
        W.Daylight=Data.light()=="daylight";
        W.Route=Data.route();
        W.TileMaterials=Data.tile_materials();
        if (Data.has_altitude_meters()) W.AltitudeBase=Data.altitude_meters();
        if (Data.has_snow_from_y_cm()) W.SnowFromY=Data.snow_from_y_cm();
        Error=TEXT("world.profile.sections/height_cm/surface/start");
        if (Data.has_profile()!=W.Mountain.IsEmpty()) return false;
        if (Data.has_profile())
        {
            if (Data.ground_size() || Data.stations_size() || Data.has_snow_from_y_cm() ||
                Data.has_route() || Data.has_tile_materials() || !Profile(Data,W)) return false;
        }
        else if (Data.has_start()) return false;
        Error=TEXT("world.ground");
        TArray<FVector2D> Layers;
        if (!Pairs(Data.ground(),Layers)) return false;
        for (const auto& Row : Layers)
        {
            if (Row.Y<0. || Row.Y>int32(RideSurface::ESurface::Scree) || Row.Y!=int32(Row.Y)) return false;
            W.Ground.Add({Row.X,RideSurface::ESurface(int32(Row.Y))});
        }
        Error=TEXT("world.stations/lane_centers_cm/finish_x_cm");
        if (!Pairs(Data.stations(),W.Stations)) return false;
        if (!W.Stations.IsEmpty())
        {
            if (Data.lane_centers_cm_size()!=2 || !Data.has_finish_x_cm()) return false;
            W.FinishX=Data.finish_x_cm();
            W.LaneCenters=FVector2D(Data.lane_centers_cm(0),Data.lane_centers_cm(1));
            if (!FMath::IsFinite(W.FinishX) || W.LaneCenters.ContainsNaN() || W.LaneCenters.X>=W.LaneCenters.Y) return false;
            double Last=0.;
            for (const auto& Station : W.Stations)
            {
                if (Station.X<Last || Station.X>=Station.Y || Station.Y>=W.FinishX) return false;
                Last=Station.Y;
            }
        }
        else if (Data.has_finish_x_cm() || Data.lane_centers_cm_size()) return false;
        Error=TEXT("world.spawns.name/guide/point");
        TSet<FName> Names;
        Names.Add(FName(TEXT("Start")));
        for (const auto& S : Data.spawns())
        {
            if (!ValidId(S.name()) || Names.Contains(FName(S.name().c_str()))) return false;
            Names.Add(FName(S.name().c_str()));
            auto& Item=Entry.Spawns.AddDefaulted_GetRef();
            Item.Name=UTF8_TO_TCHAR(S.name().c_str());
            if (S.has_guide())
            {
                if (W.Mountain.IsEmpty() || S.guide()>MAX_int32) return false;
                Item.Guide=int32(S.guide());
                continue;
            }
            if (!Point(S.point(),Item.XY,Item.Yaw)) return false;
            if (Data.has_profile())
            {
                if (Item.XY.X<W.MinX || Item.XY.X>W.EndX || FMath::Abs(Item.XY.Y)>W.HalfWidth) return false;
                W.InspectionPoints.Add({Item.Name,Item.XY,Item.Yaw});
            }
        }
        return true;
    }


    static bool Leaf(const std::string& Name)
    {
        return !Name.empty() && Name.size()<=128 && Name.find("..")==std::string::npos &&
            Name.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")==std::string::npos;
    }

    bool FCatalog::Load(const FString& Folder,bool Baking,FString& Error)
    {
        Error=TEXT("Scenes.pb size/read");
        TArray<uint8> Bytes;
        {
            RIDGE_PHASE(Read);
            TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*(Folder/TEXT("Scenes.pb"))));
            if (!Reader || Reader->TotalSize()<=0 || Reader->TotalSize()>4*1024*1024) return false;
            Bytes.SetNumUninitialized(int32(Reader->TotalSize()));
            Reader->Serialize(Bytes.GetData(),Bytes.Num());
            if (Reader->IsError()) return false;
        }
        Proto::Catalog Catalog;
        {
            RIDGE_PHASE(Parse);
            Proto::SceneManifest Envelope;
            Error=TEXT("Scenes.pb catalog/crc32");
            if (!Envelope.ParseFromArray(Bytes.GetData(),Bytes.Num()) || !Envelope.has_crc32() ||
                FCrc::MemCrc32(Envelope.catalog().data(),int32(Envelope.catalog().size()))!=Envelope.crc32() ||
                !Catalog.ParseFromString(Envelope.catalog())) return false;
        }
        Error=TEXT("Scenes.pb major/baking/count/default_scene");
        if (Catalog.major()!=1 || Catalog.baking()!=Baking || Catalog.scenes_size()<1 ||
            Catalog.scenes_size()>1024 || !ValidId(Catalog.default_scene())) return false;
        Default=UTF8_TO_TCHAR(Catalog.default_scene().c_str());
        TSet<FName> Ids;
        TMap<FString,FString> Expected;
        for (const auto& S : Catalog.scenes())
        {
            Error=TEXT("Scenes.pb scenes.id");
            if (!ValidId(S.id())) return false;
            auto& E=Scenes.AddDefaulted_GetRef();
            E.Id=UTF8_TO_TCHAR(S.id().c_str());
            const FString Prefix=TEXT("Scenes.pb ")+E.Id+TEXT(" ");
            Error=Prefix+TEXT("id/level/mode/variant");
            if (Ids.Contains(FName(*E.Id)) || (S.has_variant() && !ValidId(S.variant())) ||
                (S.level()!="/Engine/Maps/Entry" && (S.level().find("/Game/RidgeRide/Maps/")!=0 ||
                S.level().find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_/")!=std::string::npos)) ||
                (S.mode()!="free" && S.mode()!="physics_lab" && S.mode()!="trick_practice" &&
                 S.mode()!="speed_test" && S.mode()!="contact_practice")) return false;
            Ids.Add(FName(*E.Id));
            E.Level=UTF8_TO_TCHAR(S.level().c_str());
            E.Mode=UTF8_TO_TCHAR(S.mode().c_str());
            E.Variant=UTF8_TO_TCHAR(S.variant().c_str());
            E.Objects=S.has_objects();
            E.External=S.has_instances();
            E.Visuals=S.has_visuals();
            Error=Prefix+TEXT("field/contact/objects/instances/visuals");
            if ((S.has_field() && S.field()!=S.id()+".field") ||
                (S.has_contact() && (!S.has_field() || !Leaf(S.contact()) || !S.contact().ends_with(".contact"))) ||
                (E.Objects && S.objects()!=S.id()+".objects.pb") ||
                (E.External && (!E.Objects || S.instances()!=S.id()+".instances.pb")) ||
                (E.Visuals && (!E.Objects || S.visuals()!=S.id()+".visuals.pb"))) return false;
            auto Add=[&](const FString& File,const TCHAR* Kind)
            {
                Expected.Add(File,Kind);
                E.Payloads.Add(File);
                return Folder/File;
            };
            Add(TEXT("Physics.pb"),TEXT("physics"));
            if (S.has_field())
            {
                E.World.Field=Add(E.Id+TEXT(".field"),TEXT("field"));
                E.World.Mountain=Add(E.Id+TEXT(".bin"),TEXT("terrain"));
                E.World.Trails=Add(E.Id+TEXT(".trails"),TEXT("trails"));
                if (S.has_contact()) E.World.ContactLayer=Add(UTF8_TO_TCHAR(S.contact().c_str()),TEXT("contact"));
            }
            if (S.has_partition() || S.has_pages())
            {
                Error=Prefix+TEXT("partition/pages");
                if (S.has_field() || E.Objects || S.partition()!=S.id()+".partition.pb" ||
                    S.pages()!=S.id()+".pages.pb") return false;
                Add(E.Id+TEXT(".partition.pb"),TEXT("partition"));
                Add(E.Id+TEXT(".pages.pb"),TEXT("pages"));
            }
            if (E.Objects) Add(E.Id+TEXT(".objects.pb"),TEXT("objects"));
            if (E.External) Add(E.Id+TEXT(".instances.pb"),TEXT("instances"));
            if (E.Visuals) Add(E.Id+TEXT(".visuals.pb"),TEXT("visuals"));
            if (!WorldData(S.world(),E,Error))
            {
                Error=Prefix+Error;
                return false;
            }
        }
        Error=TEXT("Scenes.pb default_scene");
        if (!Ids.Contains(FName(*Default))) return false;
        for (const auto& Record : Catalog.files())
        {
            Error=TEXT("Scenes.pb files.name/kind");
            if (!Leaf(Record.name()) || !ValidId(Record.kind())) return false;
            const FString Name=UTF8_TO_TCHAR(Record.name().c_str());
            const FString Kind=UTF8_TO_TCHAR(Record.kind().c_str());
            Error=TEXT("Scenes.pb ")+Name+TEXT(" kind/major/length/crc32");
            if (Expected.FindRef(Name)!=Kind || Record.major()!=1 || Files.Contains(Name)) return false;
            const bool Pending=Baking && Kind==TEXT("field");
            if (Pending ? (Record.has_length() || Record.has_crc32()) :
                (!Record.length() || Record.length()>MAX_int64 || !Record.has_crc32())) return false;
            Files.Add(Name,FPayload{Kind,int64(Record.length()),Record.crc32()});
        }
        for (const auto& Pair : Expected)
            if (!Files.Contains(Pair.Key))
            {
                Error=TEXT("Scenes.pb missing files.name ")+Pair.Key;
                return false;
            }
        Error.Reset();
        return true;
    }

    bool FCatalog::VerifyTerrain(const FString& Folder,const FScene& Scene,FString& Error) const
    {
        RIDGE_PHASE(Read);
        TArray<uint8> Buffer;
        for (const auto& Name : Scene.Payloads)
        {
            const auto& Info=Files.FindChecked(Name);
            if (!Info.Length) continue; // Only a pending field in the bake commandlet.
            if (Name.EndsWith(TEXT(".pb"))) continue; // Native assembly verifies these buffers in memory.
            Error=TEXT("Invalid terrain, route or field file ");
            Error+=Name+TEXT(" length/crc32");
            TUniquePtr<FArchive> File(IFileManager::Get().CreateFileReader(*(Folder/Name)));
            if (!File || File->TotalSize()!=Info.Length) return false;
            uint32 Crc=0;
            for (int64 Pos=0;Pos<Info.Length;)
            {
                const int32 Count=int32(FMath::Min<int64>(1024*1024,Info.Length-Pos));
                Buffer.SetNumUninitialized(Count,EAllowShrinking::No);
                File->Serialize(Buffer.GetData(),Count);
                if (File->IsError()) return false;
                if (!Pos && Info.Kind==TEXT("terrain"))
                {
                    if (Count<8) return false;
                    uint32 Guides;
                    FMemory::Memcpy(&Guides,Buffer.GetData()+4,4);
                    for (const auto& S : Scene.Spawns)
                        if (S.Guide!=INDEX_NONE && int64(S.Guide)+6>=Guides)
                        {
                            Error=Name+TEXT(" spawns.guide ")+S.Name;
                            return false;
                        }
                }
                Crc=FCrc::MemCrc32(Buffer.GetData(),Count,Crc);
                Pos+=Count;
            }
            if (Crc!=Info.Crc) return false;
        }
        Error.Reset();
        return true;
    }
}
