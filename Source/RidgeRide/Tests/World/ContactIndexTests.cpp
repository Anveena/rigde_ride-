#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "World/Collision/ContactScene.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FContactIndexTest,"RidgeRide.Optimization.Index",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FContactIndexTest::RunTest(const FString&)
{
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
    // Preallocation must not consume the face budget or retain a copied body's old faces.
    FContactScene Exact;
    Exact.FaceBudget=2;
    FContactBody Deck=Scene.Bodies[0];
    if (!TestTrue(TEXT("Only upward faces count"),Exact.AddBody(MoveTemp(Deck))) ||
        !TestEqual(TEXT("Two front faces"),Exact.Bodies[0].UpwardFaces.Num(),2) ||
        !TestEqual(TEXT("Exact face budget"),Exact.FaceBudget,0)) return false;
    FContactBody Back=Scene.Bodies[0];
    Back.Indices={2,1,0,0,0,0};
    if (!TestTrue(TEXT("Back and degenerate faces cost nothing"),Exact.AddBody(MoveTemp(Back))) ||
        !TestTrue(TEXT("No stale support"),Exact.Bodies.Last().UpwardFaces.IsEmpty())) return false;
    FContactBody Excess=Scene.Bodies[0];
    if (!TestFalse(TEXT("Reject over budget"),Exact.AddBody(MoveTemp(Excess))) ||
        !TestEqual(TEXT("No partial insertion"),Exact.Bodies.Num(),2)) return false;
    FContactScene EmptyDeck;
    FContactBody Down=Scene.Bodies[0];
    Down.UpwardFaces.Empty();
    Down.Indices={2,1,0,0,0,0};
    if (!TestTrue(TEXT("No upward triangles"),EmptyDeck.AddBody(MoveTemp(Down))) ||
        !TestEqual(TEXT("No speculative storage"),EmptyDeck.Bodies[0].UpwardFaces.Max(),0)) return false;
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
