#include "SpatialAssembly.h"
#include "ObjectAssembly.h"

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
    namespace LayerWire = ridge::runtime;

    int64 FAssembly::AllocatedBytes() const
    {
        int64 Total=sizeof(*this)+Scene.AllocatedBytes()+Boxes.GetAllocatedSize()+Views.GetAllocatedSize()+Pages.GetAllocatedSize()+
            SharedBytes+Samples.GetAllocatedSize()+Visuals.GetAllocatedSize();
        for (const auto& V : Visuals)
            Total+=V.Panel.Points.GetAllocatedSize()+V.Panel.Indices.GetAllocatedSize()+V.Mesh.GetAllocatedSize();
        for (const auto& Row : Samples) Total+=Row.Points.GetAllocatedSize();
        return Total;
    }

    bool FAssembly::Add(const FSpatialHit& Hit,FString& Error)
    {
        const auto Layer=Hit.Definition->layer();
        const auto& Part=Hit.Definition->part();
        const auto& Geometry=Part.geometry();
        const bool SamplesOnly=Layer==LayerWire::HEIGHT || Layer==LayerWire::ROUTE;
        const bool Decoration=Layer==LayerWire::DISPLAY || Layer==LayerWire::DISTANT;

        // Never expand an untrusted shared template once per placement without
        // first charging its output buffers, separately from the decoded page.
        const bool Visible=!LimitDisplay || Views.ContainsByPredicate(
            [&](const FBox& View){return View.Intersect(Hit.Bounds);});
        const int64 MeshBytes=int64(Geometry.xyz_cm_size()/3)*sizeof(FVector)+
            int64(Geometry.indices_size())*sizeof(int32);
        Remaining-=512+(SamplesOnly ? MeshBytes+2*sizeof(FSamples) :
            (Visible ? 2 : 1)*MeshBytes+2*(sizeof(FWorldVisual)+sizeof(FContactBody)));
        if (Remaining<0)
        {
            Error=TEXT("partition geometry expansion budget");
            return false;
        }
        const FString Label=ANSI_TO_TCHAR(Part.part_id().c_str());
        if (!Scene.PartNames.FindOrAdd(Hit.Part,Label).Equals(Label,ESearchCase::IgnoreCase))
        {
            Error=TEXT("partition conflicting part label");
            return false;
        }

        double C,S;
        FMath::SinCos(&S,&C,FMath::DegreesToRadians(Hit.Yaw));
        FContactBody Body;
        if (SamplesOnly)
        {
            Body.Points.Reserve(Geometry.xyz_cm_size()/3);
            for (int32 J=0;J<Geometry.xyz_cm_size();J+=3)
                Body.Points.Emplace(Geometry.xyz_cm(J),Geometry.xyz_cm(J+1),Geometry.xyz_cm(J+2));
        }
        else if (Decoration)
        {
            if (!ObjectAssembly::Geometry(Geometry,Body)) return false;
        }
        else if (!ObjectAssembly::Body(Part,Scene,Body)) return false;
        if (!ObjectAssembly::Transform(Body,Hit.Position,C,S) ||
            !Body.Bounds.Min.Equals(Hit.Bounds.Min,1.01e-6) ||
            !Body.Bounds.Max.Equals(Hit.Bounds.Max,1.01e-6)) return false;
        if (SamplesOnly)
        {
            Samples.Add({Hit.Id,Hit.Part,uint8(Layer),MoveTemp(Body.Points)});
            return true;
        }

        // Version 1 describes geometry and asset cost IDs, not UE asset paths.
        // Keep the original triangle order for contact and a separate copy for
        // the two-sided display proxy. The renderer cannot modify the index.
        Body.Id=Hit.Id;
        Body.PartId=Hit.Part;
        Body.Layer=uint8(Layer);
        Body.Bounds=Hit.Bounds;
        if (Visible)
        {
            auto& V=Visuals.AddDefaulted_GetRef();
            V.Id=Hit.Id;
            V.Part=Hit.Part;
            V.Panel=Body;
            V.Color=Layer==LayerWire::VEGETATION ? FVector(.10,.23,.12) :
                Body.Role==EContactRole::Solid ? FVector(.54,.31,.13) : FVector(.39,.41,.43);
            GraphicsBytes+=4096+int64(Body.Indices.Num())*128;
            PanelBytes+=4096+int64(Body.Indices.Num())*320;
        }
        if (!Decoration && !Scene.AddBody(MoveTemp(Body),&Remaining))
        {
            Error=Scene.IndexError;
            return false;
        }
        return true;
    }

    bool FAssembly::Load(const FSpatialStore& Store,const FContactScene& Base,FString& Error)
    {
        static_assert(LayerWire::DISTANT==8);
        Error=TEXT("partition invalid assembly request");
        if (Boxes.IsEmpty() || (DetailOnly && CriticalOnly) || Bytes || !Pages.IsEmpty()) return false;
        if (Stopped()) { Error=TEXT("cancelled before assembly"); return false; }
        if (!DetailOnly)
        {
            Scene.Materials=Base.Materials;
            Scene.Trails=Base.Trails;
        }
        const auto Memory=FPlatformMemory::GetStats();
        Remaining=FMath::Min(Budget,int64(FMath::Min(Memory.AvailablePhysical,Memory.AvailableVirtual)/2))-AllocatedBytes();
        if (Remaining<0) { Error=TEXT("partition initial budget"); return false; }
        auto Record=[&](int32 Layer,const TArray<FPageRead>& Reads)
        {
            Layers[Layer].Pages+=Reads.Num();
            for (const auto& Read : Reads) Layers[Layer].ReadBytes+=Read.Length;
        };

#if WITH_DEV_AUTOMATION_TESTS
        // Exercise both completion orders within the same one-read budget.
        // Keep strong leases, then assemble their union using the production
        // path. A shared page is fetched once even when both seats need it.
        for (int32 N=0;N<Arrival.Num();++N)
        {
            const int32 Seat=ReverseReads ? Arrival.Num()-1-N : N;
            const int32 Before=Pages.Num();
            for (const auto Layer : {LayerWire::SURFACE,LayerWire::ROAD,LayerWire::OBJECT,
                                     LayerWire::VEGETATION,LayerWire::HEIGHT,LayerWire::ROUTE})
            {
                FRegion Region;
                if (!Store.Read(MakeArrayView(&Arrival[Seat],1),Region,Error,int32(Layer),this) || !Region.Ready) return false;
                Record(Layer,Region.Reads);
            }
            UE_LOG(LogTemp,Display,TEXT("StreamArrival order=%d seat=%d newPages=%d held=%d"),
                N+1,Seat+1,Pages.Num()-Before,Pages.Num());
        }
#endif
        TMap<uint64,TPair<FVector,double>> Anchors;
        TSet<TPair<uint64,uint64>> Keys;
        TSet<const LayerWire::Shape*> Unique;
        int64 Assigned=0;
        for (const auto Layer : {LayerWire::SURFACE, LayerWire::ROAD, LayerWire::OBJECT, LayerWire::VEGETATION,
                                 LayerWire::HEIGHT, LayerWire::ROUTE, LayerWire::DISPLAY, LayerWire::DISTANT})
        {
            const bool Detail=Layer==LayerWire::DISPLAY || Layer==LayerWire::DISTANT;
            if (Detail ? CriticalOnly : DetailOnly) continue;
            if (Stopped()) { Error=TEXT("cancelled before layer"); return false; }
            const int64 Before=AllocatedBytes();
            FRegion Region;
            const bool Ok=Store.Read(Boxes,Region,Error,int32(Layer),this);
            Record(Layer,Region.Reads);
            if (!Ok || !Region.Ready) return false;
            Layers[Layer].Items=Region.Hits.Num();
            for (const auto& Hit : Region.Hits)
            {
                if (Stopped()) { Error=TEXT("cancelled before placement"); return false; }
                const auto& Anchor=Anchors.FindOrAdd(Hit.Id,TPair<FVector,double>(Hit.Position,Hit.Yaw));
                bool Duplicate=false;
                Keys.Add({Hit.Id,Hit.Part},&Duplicate);
                Error=FString::Printf(TEXT("partition layer %d instance %llu part %llu identity/transform/geometry"),
                    int32(Layer),Hit.Id,Hit.Part);
                if (Duplicate || Anchor.Key!=Hit.Position || Anchor.Value!=Hit.Yaw || !Add(Hit,Error)) return false;
                Unique.Add(Hit.Definition.Get());
            }
            Layers[Layer].ResidentBytes=AllocatedBytes()-Before;
            Assigned+=Layers[Layer].ResidentBytes;
        }

        TArray<uint64> Ids;
        Anchors.GenerateKeyArray(Ids);
        TArray<FPageRead> Reads;
        TMap<uint64,FString> Names;
        const bool Ok=Store.Names(Ids,Names,Reads,Error,this);
        Record(0,Reads);
        if (!Ok) return false;
        for (const auto& Pair : Names)
        {
            if (!ObjectAssembly::Remember(Scene,TCHAR_TO_ANSI(*Pair.Value),true,Pair.Key))
            {
                Error=TEXT("partition invalid label");
                return false;
            }
        }
        Definitions=Unique.Num();
        Bytes=AllocatedBytes();
        Layers[0].Items=Names.Num();
        Layers[0].ResidentBytes=Bytes-Assigned;
        if (Bytes>Budget) { Error=TEXT("partition resident budget"); return false; }
        if (Stopped()) { Error=TEXT("cancelled after assembly"); return false; }
        Error.Reset();
        return true;
    }
}
