#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Debug/RideBaseline.h"
#include "World/Collision/ContactScene.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FContactIndexTest,"RidgeRide.Optimization.Index",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FContactIndexTest::RunTest(const FString&)
{
    // Two overlapping faces in one body. The second has a different slope.
    FContactScene Layers;
    FContactBody Layer;
    Layer.Role=EContactRole::Support;
    Layer.Points={{0,0,0},{8,0,8},{0,8,0},{0,0,10},{8,0,10},{0,8,26}};
    Layer.Indices={0,1,2,3,4,5};
    for (const auto& Point : Layer.Points) Layer.Bounds+=Point;
    if (!Layers.AddBody(MoveTemp(Layer))) return false;
    FContactScene::FSupportCursor LayerCursor;
    auto CheckSlope=[&](double Ceiling,double Ground,int32 Expected,double Height,FVector2D Slope)
    {
        FVector2D Gradient(3.,4.);
        const int32 Hit=Layers.Support({2.,2.,Ceiling},Ground,Gradient,&LayerCursor);
        return Hit==Expected && Ground==Height && Gradient==Slope;
    };
    if (!TestTrue(TEXT("Winning face gradient and untouched terrain on a miss"),
        CheckSlope(30.,-1.,0,14.,{0.,2.}) && CheckSlope(9.,-1.,0,2.,{1.,0.}) &&
        CheckSlope(1.,-1.,INDEX_NONE,-1.,{3.,4.}) && CheckSlope(30.,14.,INDEX_NONE,14.,{3.,4.}))) return false;

    // The larger body bounds let each face edge decide whether to test the triangle.
    {
        FContactScene Edges;
        FContactBody Body;
        Body.Role=EContactRole::Support;
        Body.Points={{10,20,0},{18,20,0},{10,24,0}};
        Body.Indices={0,1,2};
        Body.Bounds=FBox(FVector(9,19,-1),FVector(19,25,1));
        if (!Edges.AddBody(MoveTemp(Body))) return false;
        const auto& Face=Edges.SupportFaces(0)[0];
        FContactScene::FSupportCursor EdgeCursor;
        RideBaseline::FQueries Counts;
        TGuardValue<RideBaseline::FQueries*> Guard(RideBaseline::Current,&Counts);
        auto CheckEdge=[&](double X,double Y,int32 Expected)
        {
            const int32 Before=Counts.Triangles;
            double H=-1.;
            FVector2D G(3.,4.);
            const int32 Hit=Edges.Support({X,Y,1.},H,G,&EdgeCursor);
            return Hit==INDEX_NONE && H==-1. && G==FVector2D(3.,4.) && Counts.Triangles-Before==Expected;
        };
        constexpr double Delta=1.e-12;
        if (!TestTrue(TEXT("Inclusive double precision face bounds"),
            CheckEdge(Face.Min.X,22.,1) && CheckEdge(Face.Min.X-Delta,22.,0) &&
            CheckEdge(Face.Max.X,22.,1) && CheckEdge(Face.Max.X+Delta,22.,0) &&
            CheckEdge(14.,Face.Min.Y,1) && CheckEdge(14.,Face.Min.Y-Delta,0) &&
            CheckEdge(14.,Face.Max.Y,1) && CheckEdge(14.,Face.Max.Y+Delta,0)) ||
            !TestTrue(TEXT("One cold query and seven cursor hits"),
                Counts.CacheMisses==1 && Counts.CacheHits==7 && Counts.Candidates==8)) return false;
    }

    FContactScene Scene;
    // Sloped decks straddle both positive and negative grid boundaries.
    for (int32 I=0;I<90;++I)
    {
        const double X=(I%10-5)*100.;
        const double Y=(I/10-4)*100.;
        for (double Z : {0.,360.})
        {
            FContactBody Body;
            Body.Role=EContactRole::Support;
            Body.Points={{X-50,Y-50,Z},{X+100,Y-50,Z+15},{X+100,Y+100,Z+15},{X-50,Y+100,Z}};
            Body.Indices={0,1,2,0,2,3,2,1,0};
            for (const auto& P : Body.Points) Body.Bounds+=P;
            if (!Scene.AddBody(MoveTemp(Body))) return false;
        }
    }
    TestTrue(TEXT("Dense cells split"),Scene.Cells.FindChecked({0,0}).Tiles.Num()>0);
    // Copying a scene preserves spans, but never aliases the source storage.
    {
        FContactScene Copy=Scene;
        if (!TestTrue(TEXT("Dense support uses shared pages"),Copy.FacePages.Num()>1 &&
            Copy.FacePages.Num()<Copy.Bodies.Num() && Copy.SupportFaces(1).GetData()==Copy.SupportFaces(0).GetData()+2))
            return false;
        FContactScene Moved=MoveTemp(Copy);
        for (int32 I=0;I<Scene.Bodies.Num();++I)
        {
            const auto A=Scene.SupportFaces(I), B=Moved.SupportFaces(I);
            if (!TestTrue(TEXT("Copied and moved support span"),A.Num()==2 && B.Num()==A.Num() &&
                A.GetData()!=B.GetData() && !FMemory::Memcmp(A.GetData(),B.GetData(),A.Num()*sizeof(FSupportFace))))
                return false;
        }
        const int64 Size=Moved.AllocatedBytes();
        auto Storage=MoveTemp(Moved.FacePages);
        int64 Footprint=Storage.GetAllocatedSize();
        for (const auto& Page : Storage) Footprint+=Page.GetAllocatedSize();
        if (!TestEqual(TEXT("Account for page table and all face storage"),
            Size-Moved.AllocatedBytes(),Footprint)) return false;
        Moved.FacePages=MoveTemp(Storage);
        // Leave room for a small append but force a new page for a large mesh.
        constexpr int32 Limit=FContactScene::TargetFaces;
        const int32 Needed=Limit/2-Moved.FacePages.Last().Num();
        for (int32 I=0;I<Needed;I+=2)
        {
            FContactBody Extra=Scene.Bodies[0];
            if (!Moved.AddBody(MoveTemp(Extra))) return false;
        }
        const int32 PriorBodies=Moved.Bodies.Num();
        const int32 Pages=Moved.FacePages.Num();
        if (!TestTrue(TEXT("Exercise rollback on either side of a page boundary"),
            Moved.FacePages.Last().Num()>=Limit/2 && Moved.FacePages.Last().Num()<=Limit-2)) return false;
        Moved.FaceBudget=1;
        for (int32 Count : {2,Limit+1})
        {
            FContactBody Failed=Scene.Bodies[0];
            Failed.Indices.Reset();
            for (int32 I=0;I<Count;++I) Failed.Indices.Append({0,1,2});
            const int32 Used=Moved.FacePages.Last().Num();
            if (!TestTrue(TEXT("Reject partial span and retain prior pages"),
                !Moved.AddBody(MoveTemp(Failed)) && Moved.Bodies.Num()==PriorBodies &&
                Moved.FaceBudget==1 && Moved.FacePages.Num()==Pages && Moved.FacePages.Last().Num()==Used))
                return false;
        }
        Moved.FaceBudget=2;
        FContactBody More=Scene.Bodies.Last();
        if (!TestTrue(TEXT("Retry after rejection"),Moved.AddBody(MoveTemp(More)) &&
            Moved.SupportFaces(PriorBodies).Num()==2 && Moved.FaceBudget==0)) return false;
    }
    // Preallocation must not consume the face budget or retain a copied body's old faces.
    FContactScene Exact;
    Exact.FaceBudget=2;
    FContactBody Deck=Scene.Bodies[0];
    if (!TestTrue(TEXT("Only upward faces count"),Exact.AddBody(MoveTemp(Deck))) ||
        !TestEqual(TEXT("Two front faces"),Exact.SupportFaces(0).Num(),2) ||
        !TestEqual(TEXT("Exact face budget"),Exact.FaceBudget,0)) return false;
    FContactBody Back=Scene.Bodies[0];
    Back.Indices={2,1,0,0,0,0};
    if (!TestTrue(TEXT("Back and degenerate faces cost nothing"),Exact.AddBody(MoveTemp(Back))) ||
        !TestTrue(TEXT("No stale support"),Exact.SupportFaces(1).IsEmpty())) return false;
    FContactBody Excess=Scene.Bodies[0];
    if (!TestFalse(TEXT("Reject over budget"),Exact.AddBody(MoveTemp(Excess))) ||
        !TestEqual(TEXT("No partial insertion"),Exact.Bodies.Num(),2)) return false;
    FContactScene EmptyDeck;
    FContactBody Down=Scene.Bodies[0];
    Down.Indices={2,1,0,0,0,0};
    if (!TestTrue(TEXT("No upward triangles"),EmptyDeck.AddBody(MoveTemp(Down))) ||
        !TestTrue(TEXT("No speculative storage"),EmptyDeck.SupportFaces(0).IsEmpty() &&
            EmptyDeck.FacePages.GetAllocatedSize()==0)) return false;
    FContactScene::FSupportCursor Cursor;
    int32 Probes=0;
    auto Verify=[&](FVector P)
    {
        double H=-100.;
        FVector2D G=FVector2D::ZeroVector;
        int32 Winner=INDEX_NONE;
        // Exhaust every triangle, including back faces. No cell or precomputed face list.
        for (int32 I=0;I<Scene.Bodies.Num();++I)
        {
            const auto& B=Scene.Bodies[I];
            // The previous body keeps a height tie at a shared top edge (P4).
            const double PriorHeight=H;
            for (int32 J=0;J<B.Indices.Num();J+=3)
            {
                const FVector A=B.Points[B.Indices[J]];
                const FVector U=B.Points[B.Indices[J+1]]-A, V=B.Points[B.Indices[J+2]]-A;
                const FVector N=U^V;
                if (N.Z<=1.e-8) continue;
                const double S=((P-A)^V).Z/N.Z, T=(U^(P-A)).Z/N.Z;
                if (S< -1.e-7 || T< -1.e-7 || S+T>1.0000001) continue;
                const double Z=A.Z+U.Z*S+V.Z*T;
                if (Z>H && Z<=P.Z && B.Bounds.Max.Z>PriorHeight && B.Bounds.Min.Z<=P.Z)
                {
                    Winner=I;
                    H=Z;
                    G=FVector2D(-N.X/N.Z,-N.Y/N.Z);
                }
            }
        }
        double Height=-100.;
        FVector2D Gradient=FVector2D::ZeroVector;
        const int32 Hit=Scene.Support(P,Height,Gradient);
        double CachedH=-100.;
        FVector2D CachedG=FVector2D::ZeroVector;
        const int32 Cached=Scene.Support(P,CachedH,CachedG,&Cursor);
        if (P==FVector(-400.,-300.,100.) &&
            !TestTrue(TEXT("Exact shared endpoint"),Hit==0 && Cached==0 && Height==15. && CachedH==15.)) return false;
        ++Probes;
        if (Cached==Winner && CachedH==H && CachedG==G && Winner==Hit && Height==H && G==Gradient) return true;
        AddError(FString::Printf(TEXT("Probe %s body %d vs %d, height %.17g vs %.17g"),
                 *P.ToString(),Winner,Hit,H,Height));
        return false;
    };
    for (int32 X=-6;X<=6;++X)
    for (int32 Y=-5;Y<=5;++Y)
    for (double D : {-.001,0.,.001,49.,51.})
    for (double Z : {-1.,10.,100.,370.,999.})
        if (!Verify({100.*X+D,100.*Y-D,Z})) return false;
    FRandomStream Random(20261213);
    for (int32 N=0;N<2000;++N)
    {
        const double X=Random.FRandRange(-600.f,600.f);
        const double Y=Random.FRandRange(-500.f,500.f);
        if (!Verify({X,Y,N%2?450.:150.})) return false;
    }

    // Exhaustion falls back to the complete parent, never to an empty cell.
    FContactScene Limited;
    Limited.TileBudget=0;
    for (const auto& B : Scene.Bodies)
    {
        FContactBody Copy=B;
        if (!Limited.AddBody(MoveTemp(Copy))) return false;
    }
    for (const FVector& P : {FVector(0.,0.,500.),FVector(-200.,50.,50.),FVector(99.,100.,400.)})
    {
        double A=-100.,B=-100.;
        FVector2D U=FVector2D::ZeroVector,V=FVector2D::ZeroVector;
        if (!TestTrue(TEXT("Parent fallback"),Scene.Support(P,A,U)==Limited.Support(P,B,V) && A==B && U==V))
            return false;
    }
    for (int32 I=-12;I<=12;++I)
    {
        const double X=100.*I;
        FContactBody Wall;
        Wall.Role=EContactRole::Solid;
        Wall.Points={{X,-540.,0.},{X,540.,0.},{X,0.,240.}};
        Wall.Indices={0,1,2};
        for (const auto& P : Wall.Points) Wall.Bounds+=P;
        if (!Scene.AddBody(MoveTemp(Wall))) return false;
    }
    for (int32 I=0;I<512;++I)
    {
        const double Y=Random.FRandRange(-200.f,200.f);
        const FVector Start(I%2?1500.:-1500.,Y,60.);
        const FVector End(-Start.X,Y,60.);
        const FBox Region=(FBox(Start,Start)+End).ExpandBy(9.);
        TArray<int32,TInlineAllocator<16>> Actual;
        Scene.Candidates(Region,EContactRole::Solid,Actual);
        TArray<int32,TInlineAllocator<16>> Expected;
        for (int32 K=0;K<Scene.Bodies.Num();++K)
        {
            const auto& Body=Scene.Bodies[K];
            if (Body.Role==EContactRole::Solid && Body.Bounds.Intersect(Region)) Expected.Add(K);
        }
        Actual.Sort();
        if (!TestTrue(TEXT("Exhaustive thin wall candidates, no duplicates"),Actual==Expected)) return false;
        const auto Hit=Scene.Sweep(Start,End,9.);
        if (!TestTrue(TEXT("Nearest thin wall both directions"),Hit.Body==(I%2?Expected.Last():Expected[0]) &&
            FMath::Abs(Hit.Time-291./3000.)<1.e-9)) return false;
    }
    AddInfo(FString::Printf(TEXT("Exhaustive support=%d walls=512"),Probes));
    return true;
}
#endif
