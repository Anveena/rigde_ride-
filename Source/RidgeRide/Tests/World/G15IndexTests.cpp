#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "World/Collision/ContactScene.h"
#include "World/Terrain/WorldDefinition.h"
#include "World/Protocol/ObjectAssembly.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPlacementIdentityTest,"RidgeRide.Capacity.Identity",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FPlacementIdentityTest::RunTest(const FString&)
{
    ObjectAssembly::FLabelPrefix Prefix;
    const auto SameId=[&](const std::string& Name)
    {
        const uint64 Expected=ObjectAssembly::ObjectId(Name) ? ObjectAssembly::StableId(Name) : 0;
        return ObjectAssembly::CheckedId(Name)==Expected && ObjectAssembly::CheckedId(Name,&Prefix)==Expected;
    };
    for (int I=0;I<256;++I)
    {
        const std::string Byte(1,char(I));
        if (!TestTrue(TEXT("Instance byte and case folding"),SameId(Byte) && SameId("A"+Byte+"b"))) return false;
    }
    if (!TestTrue(TEXT("Instance length and reserved name"),SameId("") && SameId("nOnE") && SameId("None0") &&
        SameId(std::string(96,'Z')) && SameId(std::string(97,'a')))) return false;

    // Invalid bytes must be rejected on both a prefix hit and a miss.
    for (int I=0;I<256;++I)
    {
        const std::string Byte(1,char(I));
        if (!TestTrue(TEXT("Prefix boundary and reuse"),SameId("Leading_") &&
            SameId("Leading_"+Byte) && SameId("Leading_"+Byte+"Tail") &&
            SameId("Leading"+Byte+"Tail") && SameId("Leading_2"))) return false;
    }
    if (!TestTrue(TEXT("Cached prefix and length changes"),SameId("Leading") &&
        SameId("Leading_Ab") && SameId("lEADING_ab") &&
        SameId("lEADING_"+std::string(88,'q')) && SameId("lEADING_"+std::string(89,'q')))) return false;

    // A cursor borrows the frozen definitions, never strings from a decoded chunk.
    {
        FRideWorld Fixture;
        ObjectAssembly::FAssembly Load(Fixture);
        for (const char* Text : {"Span","Span_1","Ramp"})
            Load.Definitions.Add(FName(Text)).KeyText=Text;
        ObjectAssembly::FDefinitionCursor Cursor(Load.Definitions);
        auto Add=[&](const std::string& Id,const std::string& Ref,uint64 Expected=0)
        {
            return Load.PlaceInstance(Id,Ref,FVector::ZeroVector,0.,Expected,Cursor);
        };
        std::string Chunk="Span";
        if (!TestTrue(TEXT("Cold lookup"),Add("One",Chunk))) return false;
        Chunk="Span_1";
        if (!TestTrue(TEXT("Two exact template matches across chunks"),
            Add("Two",Chunk) && Cursor.Match("Span") && Cursor.Match("Span_1") &&
            Add("Three","Span",ObjectAssembly::StableId("Three")))) return false;
        if (!TestTrue(TEXT("Failed references never replace a valid cached template"),
            !Add("Four","span") && !Add("Four","SPAN_1") && !Add("Four",std::string("Span\0X",6)) &&
            !Add("Four","") && !Add("Four","None") && !Add("Four","Other") &&
            !Add("Four",std::string(97,'A')) && Cursor.Match("Span") && Cursor.Match("Span_1"))) return false;
        if (!TestTrue(TEXT("A hit still checks identity and uniqueness"),
            !Add("Four","Span",ObjectAssembly::StableId("Two")) && !Add("1Bad","Span") &&
            !Add("one","Span") && Add("Four","Ramp") && !Cursor.Match("Span") &&
            Add("Five","Span") && Fixture.Contacts.Instances.Num()==5)) return false;
        FRideWorld Other;
        ObjectAssembly::FAssembly Next(Other);
        if (!TestFalse(TEXT("Never reuse a cursor from another assembly"),
            Next.PlaceInstance("Six","Span",FVector::ZeroVector,0.,0,Cursor))) return false;
    }

    FInstanceLabelIndex Index;
    TArray<uint64> Keys;
    for (uint64 Id=1;Keys.Num()<65;++Id)
    {
        if ((GetTypeHash(Id)&255)!=255) continue;
        const int64 Offset=(int64(1)<<33)+Keys.Num();
        Keys.Add(Id);
        if (!TestTrue(TEXT("Colliding label retains its first offset"),
            Index.FindOrAdd(Id,Offset)==Offset && Index.FindOrAdd(Id,0)==Offset)) return false;
    }
    auto Copy=Index;
    Index.Reset();
    if (!TestTrue(TEXT("Reset and reuse"),Index.IsEmpty() && !Index.Contains(Keys[0]) &&
        Index.FindOrAdd(Keys[0],0)==0 && !Copy.Contains(0) && Copy.Num()==Keys.Num())) return false;
    for (int32 I=0;I<Keys.Num();++I)
    {
        const int64* Offset=Copy.Find(Keys[I]);
        if (!TestTrue(TEXT("Collision chain after growth and copy"),Offset && *Offset==(int64(1)<<33)+I)) return false;
    }
    const auto& World=FRideWorld::Get();
    const auto& Scene=World.Contacts;
    TMap<uint64,TSet<uint64>> Seen;
    for (const auto& Body : Scene.Bodies)
    {
        const FString Instance=Scene.Label(Body.Id);
        const FString* Part=Scene.PartNames.Find(Body.PartId);
        if (!TestTrue(TEXT("Recoverable contact identity"),Part && !Instance.IsEmpty() &&
            ObjectAssembly::StableId(TCHAR_TO_ANSI(*Instance))==Body.Id &&
            ObjectAssembly::StableId(TCHAR_TO_ANSI(**Part))==Body.PartId &&
            !Seen.FindOrAdd(Body.Id).Contains(Body.PartId))) return false;
        Seen.FindChecked(Body.Id).Add(Body.PartId);
        UE_LOG(LogTemp,Display,TEXT("ContactKey %s %llu %s %llu %.6f"),*Instance,Body.Id,
            **Part,Body.PartId,Body.Bounds.GetCenter().X);
    }
    for (const auto& Visual : World.Visuals)
        if (!TestTrue(TEXT("Resolvable visual identity"),Scene.Instances.Contains(Visual.Id))) return false;
    return !Seen.IsEmpty();
}


IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSpatialCapacityTest,"RidgeRide.Capacity.Spatial",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FSpatialCapacityTest::RunTest(const FString&)
{
    auto Sheet=[](double Left,double Right,double Bottom,double Top,EContactRole Role)
    {
        FContactBody Body;
        Body.Role=Role;
        Body.Points={{Left,Bottom,0.},{Right,Bottom,0.},{Right,Top,0.},{Left,Top,0.}};
        Body.Indices={0,1,2,0,2,3};
        for (const FVector& P : Body.Points) Body.Bounds+=P;
        return Body;
    };
    auto Rect=[&](int32 Width,int32 Height)
    {
        return Sheet(0.,Width*500.-1.,0.,Height*500.-1.,EContactRole::Solid);
    };
    auto Audit=[&](const TCHAR* Stage,const FContactScene& Scene)
    {
        int64 Links=0,Fine=0,Faces=0;
        for (const auto& Entry : Scene.Cells)
        {
            const auto& Cell=Entry.Value;
            Links+=int64(Cell.Supports.Num())+Cell.Solids.Num()+Cell.Volumes.Num();
            for (const auto& Tile : Cell.Tiles) Fine+=Tile.Num();
        }
        for (int32 I=0;I<Scene.Bodies.Num();++I) Faces+=Scene.SupportFaces(I).Num();
        AddInfo(FString::Printf(TEXT("Spatial %s bodies=%d cells=%d links=%lld fine=%lld faces=%lld tileRemaining=%d"),
            Stage,Scene.Bodies.Num(),Scene.Cells.Num(),Links,Fine,Faces,Scene.TileBudget));
        return Links;
    };
    // 65,537 is prime. This strip exercises the index independently of the wire coordinate range.
    for (const FIntPoint Extent : {FIntPoint(255,257),FIntPoint(256,256),FIntPoint(65537,1)})
    {
        FContactScene Scene;
        int64 Bytes=int64(Extent.X)*Extent.Y*(FContactScene::CellBytes+FContactScene::LinkBytes);
        if (!TestTrue(TEXT("Single body exact allowance"),Scene.AddBody(Rect(Extent.X,Extent.Y),&Bytes) &&
            Bytes==0 && Audit(TEXT("single"),Scene)==Extent.X*Extent.Y)) return false;
    }
    {
        FContactScene Scene;
        int64 Bytes=2*(FContactScene::CellBytes+FContactScene::LinkBytes)-1;
        if (!TestTrue(TEXT("CellBudget rejection before insertion"),!Scene.AddBody(Rect(2,1),&Bytes) &&
            Scene.Bodies.IsEmpty() && Scene.Cells.IsEmpty() && FString(Scene.IndexError).Contains(TEXT("CellBudget"))))
            return false;
        AddInfo(Scene.IndexError);
        // Actual cumulative coarse references immediately below, at and above the old cap.
        Bytes=MAX_int64;
        for (int32 I=0;I<127;++I)
            if (!Scene.AddBody(Rect(256,256),&Bytes)) return false;
        if (!Scene.AddBody(Rect(255,257),&Bytes)) return false;
        for (int32 D=-1;D<=1;++D)
        {
            if (D>=0 && !Scene.AddBody(Rect(1,1),&Bytes)) return false;
            if (!TestTrue(TEXT("Coarse links retained"),Audit(TEXT("CellBudget"),Scene)==8*1024*1024+D))
                return false;
        }
        TArray<int32,TInlineAllocator<16>> List;
        Scene.Candidates(FBox(FVector(0.,0.,-1.),FVector(1000.,1000.,1.)),EContactRole::Solid,List);
        if (!TestTrue(TEXT("One candidate per body"),List.Num()==Scene.Bodies.Num())) return false;
        AddInfo(FString::Printf(TEXT("Spatial dense solids query cells=9 unique=%d"),List.Num()));
    }
    {
        FContactScene Scene;
        auto AddFaces=[&](int32 Count,int64& Bytes)
        {
            auto Body=Sheet(0.,20.,0.,20.,EContactRole::Support);
            Body.Indices.SetNumUninitialized(Count*3);
            for (int32 I=0;I<Count*3;++I) Body.Indices[I]=I%3;
            return Scene.AddBody(MoveTemp(Body),&Bytes);
        };
        int64 Bytes=FContactScene::CellBytes+FContactScene::LinkBytes+2*FContactScene::FaceBytes-1;
        if (!TestTrue(TEXT("FaceBudget rejection without a partial body"),!AddFaces(2,Bytes) &&
            Scene.Bodies.IsEmpty() && Scene.Cells.IsEmpty() && FString(Scene.IndexError).Contains(TEXT("FaceBudget"))))
            return false;
        AddInfo(Scene.IndexError);
        Bytes=MAX_int64;
        for (int32 I=0;I<63;++I)
            if (!AddFaces(65536,Bytes)) return false;
        if (!AddFaces(65535,Bytes)) return false;
        for (int32 D=-1;D<=1;++D)
        {
            if (D>=0 && !AddFaces(1,Bytes)) return false;
            int64 Faces=0;
            for (int32 I=0;I<Scene.Bodies.Num();++I) Faces+=Scene.SupportFaces(I).Num();
            if (!TestTrue(TEXT("All upward faces retained"),Faces==4*1024*1024+D)) return false;
            Audit(TEXT("FaceBudget"),Scene);
        }
    }
    // First eligible split costs exactly 17*25. Check both neighbours and the inclusive boundary.
    for (int32 D=-1;D<=1;++D)
    {
        FContactScene Scene;
        Scene.TileBudget=17*25+D;
        for (int32 I=0;I<17;++I)
            if (!Scene.AddBody(Sheet(I*20.,I*20.+5.,1.,8.,EContactRole::Support))) return false;
        Audit(TEXT("TileBudget first split"),Scene);
        if (!TestTrue(TEXT("Detail or complete parent"),Scene.Cells.FindChecked({0,0}).Tiles.IsEmpty()==(D<0)))
            return false;
    }
    {
        FContactScene Scene;
        const int32 Last=Scene.TileBudget/25;
        int64 Bytes=MAX_int64;
        for (int32 I=0;I<=Last;++I)
        {
            const double X=(I%205)*2.,Y=(I/205)*2.;
            if (!Scene.AddBody(Sheet(X,X+2.,Y,Y+2.,EContactRole::Support),&Bytes)) return false;
            if (I<Last-2) continue;
            Audit(TEXT("TileBudget"),Scene);
            FContactScene::FSupportCursor Cursor;
            for (int32 Probe : {0,I/2,I})
            {
                double H=-1.;
                FVector2D G=FVector2D::ZeroVector;
                const FVector P((Probe%205)*2.+1.,(Probe/205)*2.+1.,5.);
                const int32 Hit=Scene.Support(P,H,G,&Cursor);
                if (!TestTrue(TEXT("Dense support survives fallback"),Hit==Probe && H==0. &&
                    Cursor.List.Num()>0 && (Cursor.List.Num()==I+1)==(I==Last))) return false;
                AddInfo(FString::Printf(TEXT("Spatial dense path=%s body=%d candidates=%d"),
                    I==Last?TEXT("parent"):TEXT("tile"),Hit,Cursor.List.Num()));
            }
        }
    }
    // Compare a 42 km uncut strip with 84 sections. Query both sides and exactly on each joint.
    for (const EContactRole Role : {EContactRole::Support,EContactRole::Solid})
    {
        FContactScene Whole,Split;
        if (!Whole.AddBody(Sheet(-2100000.,2100000.,-1750.,1750.,Role))) return false;
        for (int32 I=-42;I<42;++I)
            if (!Split.AddBody(Sheet(I*50000.,(I+1)*50000.,-1750.,1750.,Role))) return false;
        const TCHAR* Label=Role==EContactRole::Support ? TEXT("bridge") : TEXT("road");
        Audit(Label,Whole);
        Audit(Label,Split);
        int32 Probes=0,Candidates=0;
        FContactScene::FSupportCursor Cursor;
        for (int32 I=-41;I<=41;++I)
        for (double D : {-5.,0.,5.})
        {
            const FVector A(I*50000.+D,125.,15.),B(A.X,A.Y,-15.);
            if (Role==EContactRole::Support)
            {
                double U=-1.,V=-1.;
                FVector2D G=FVector2D::ZeroVector,H=FVector2D::ZeroVector;
                if (!TestTrue(TEXT("Continuous deck and shared-edge tie"),Whole.Support(A,U,G)==0 &&
                    Split.Support(A,V,H,&Cursor)==I+42-(D<=0.?1:0) && U==0. && V==U && H==G)) return false;
                Candidates+=Cursor.List.Num();
            }
            else
            {
                TArray<int32,TInlineAllocator<16>> List;
                Split.Candidates((FBox(A,A)+B).ExpandBy(1.),Role,List);
                const auto Reference=Whole.Sweep(A,B,1.);
                const auto Hit=Split.Sweep(A,B,1.);
                if (!TestTrue(TEXT("Single sweep across joint"),List.Num()==(D==0.?2:1) &&
                    Reference.Body==0 && List.Contains(Hit.Body) &&
                    FMath::Abs(Reference.Time-14./30.)<1.e-6 &&
                    FMath::Abs(Hit.Time-Reference.Time)<1.e-6 && Hit.Normal.Equals(Reference.Normal,1.e-6)))
                    return false;
                Candidates+=List.Num();
            }
            ++Probes;
        }
        AddInfo(FString::Printf(TEXT("Spatial %s seams=83 queries=%d candidates=%d"),Label,Probes,Candidates));
    }
    return true;
}
#endif
