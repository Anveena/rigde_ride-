#if WITH_DEV_AUTOMATION_TESTS
#include "Tests/RidgeTestOutput.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Debug/RideTrace.h"
#include "World/Terrain/WorldDefinition.h"
#include "Simulation/Bike/BikeSimulation.h"
#include "Simulation/Common/SnowContact.h"
#include "Simulation/Common/RideUnits.h"

namespace
{
    const TCHAR* RigName(ERideRig Rig)
    {
        return Rig==ERideRig::Bike ? TEXT("bike") : Rig==ERideRig::Board ? TEXT("board") : TEXT("skis");
    }

    // During recovery only, drive the existing run-to-bike controls.
    void Retrieve(FBikeSimulation& Sim,double Time)
    {
        const auto& S=Sim.GetState();
        if (S.Recovery.Phase!=ERecovery::Running) return;
        const FVector D=FRotator(0.,S.Yaw,0.).UnrotateVector(S.Position-S.Recovery.Rider).GetSafeNormal2D();
        Sim.Enqueue({Time,ERideAction::Steer,float(D.Y)});
        Sim.Enqueue({Time,ERideAction::Pedal,float(FMath::Max(0.,D.X))});
        Sim.Enqueue({Time,ERideAction::Brake,float(FMath::Max(0.,-D.X))});
    }

    struct FSampleTable
    {
        FString Csv=TEXT("case,rig,kmh,angle,x_cm,y_cm,z_cm,grade,steps,first,contacts,longest,instance,part,material,impact_loss_kmh,end_kmh,launch,launch_mps,apex_m,landing,fall,recovered,peak_vz_mps,penetration,duplicate,step_us,end_x,end_y,end_z\n");

        void Run(const FString& Label,ERideRig Rig,int32 Speed,double Yaw,FVector Start,
                 int32 Limit,const FBox* Wall=nullptr,bool Jump=false,bool Record=false)
        {
            FBikeSimulation Sim;
            const auto& Scene=FRideWorld::Get().Contacts;
            const auto Floor=RideSurface::Sample(Start.X,Start.Y);
            Start.Z=Floor.Height;
            Sim.Start(0.,Start,Rig);
            Sim.ApplyStart(Rig,Start,Yaw,RideUnits::FromKmh(Speed),0.);
            FRideTrace Trace;
            if (Record) Trace.Start(Sim,1,0.);
            constexpr double Dt=FBikeSimulation::Step;
            if (Jump)
            {
                Sim.Enqueue({10.5*Dt,ERideAction::Jump,1.f});
                Sim.Enqueue({50.5*Dt,ERideAction::Jump,0.f});
            }
            int32 First=0,Count=0,RunLength=0,Longest=0,Fall=0,Recovered=0,Launch=0,Land=0;
            int32 Penetration=0,Duplicate=0;
            double Vz=0.,Peak=0.,Loss=0.,Apex=0.;
            uint64 Cycles=0;
            FString Id,Part,Material;
            const FRideTuning Tuning;
            const auto& S=Sim.GetState();
            for (int32 I=1;I<=Limit || (Fall && !Recovered && I<=1800);++I)
            {
                Retrieve(Sim,(I-.5)*Dt);
                const uint64 Begin=FPlatformTime::Cycles64();
                Sim.AdvanceTo(I*Dt,Tuning);
                Cycles+=FPlatformTime::Cycles64()-Begin;
                if (Record) Trace.Sample(Sim);
                const auto& Prev=Sim.GetPreviousState();
                const auto& Hit=S.WorldHit;
                const bool Contact=Hit.Step==uint64(I) && Scene.Bodies.IsValidIndex(Hit.Body);
                if (Contact)
                {
                    ++Count;
                    Longest=FMath::Max(Longest,++RunLength);
                    if (!First)
                    {
                        First=I;
                        if (Record) Trace.Save(TEXT("first"));
                        const auto& B=Scene.Bodies[Hit.Body];
                        Id=Scene.Label(B.Id);
                        Part=Hit.Part.ToString();
                        Material=Scene.Materials[B.Material].Name.ToString();
                        Loss=RideUnits::ToKmh(Prev.Speed-S.Speed);
                    }
                    if (S.Impact.Step==uint64(I) && Prev.Impact.Step+1==uint64(I) &&
                        Prev.WorldHit.Body==Hit.Body && Prev.WorldHit.Step+1==uint64(I)) Duplicate=I;
                }
                else RunLength=0;
                if (!Fall && Wall && S.Position.X>Wall->Min.X && S.Position.X<Wall->Max.X &&
                    S.Position.Y>Wall->Min.Y && S.Position.Y<Wall->Max.Y &&
                    S.Position.Z<Wall->Max.Z) Penetration=I;
                if (!Fall && Wall && Prev.Position.X<=Wall->Min.X && S.Position.X>=Wall->Max.X &&
                    FMath::Abs(S.Position.Y-Wall->GetCenter().Y)<=Wall->GetExtent().Y &&
                    S.Position.Z<Wall->Max.Z) Penetration=I;
                if (!Launch && S.TakeoffStep==uint64(I)) { Launch=I; Vz=S.VerticalSpeed; }
                if (!Land && S.LandingStep==uint64(I)) Land=I;
                Apex=FMath::Max(Apex,S.Position.Z-Start.Z);
                Peak=FMath::Max(Peak,S.VerticalSpeed);
                if (!Fall && (S.IsDown() || S.SnowRecovery>0.)) Fall=I;
                if (Fall && !S.IsDown() && S.SnowRecovery<=0.) { Recovered=I; break; }
            }
            if (Record) Trace.Save(TEXT("contact"));
            const uint64 N=Sim.GetStepIndex();
            Csv+=FString::Printf(TEXT("%s,%s,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%llu,%d,%d,%d,%s,%s,%s,%.9f,%.9f,%d,%.9f,%.9f,%d,%d,%d,%.9f,%d,%d,%.4f,%.9f,%.9f,%.9f\n"),
                *Label,RigName(Rig),Speed,Yaw,Start.X,Start.Y,Start.Z,Floor.Gradient.X,N,First,Count,Longest,*Id,*Part,
                *Material,Loss,RideUnits::ToKmh(S.Speed),Launch,Vz*.01,Apex*.01,Land,Fall,Recovered,Peak*.01,
                Penetration,Duplicate,FPlatformTime::ToSeconds64(Cycles)*1.e6/N,S.Position.X,S.Position.Y,S.Position.Z);
        }

        bool Save(const TCHAR* Name) const
        {
            return FFileHelper::SaveStringToFile(Csv,*(RidgeTestOutput::Directory()/Name),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FObjectStationsTest,"RidgeRide.ObjectLab.Stations",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FObjectStationsTest::RunTest(const FString&)
{
    FSampleTable Rows;
    const auto& Points=FRideWorld::Get().InspectionPoints;
    for (const auto& P : Points)
        Rows.Run(P.Name,ERideRig::Bike,55,P.Yaw,FVector(P.XY,0.),360,nullptr,false,true);
    return TestEqual(TEXT("Inspection starts"),Points.Num(),10) && Rows.Save(TEXT("stations.csv"));
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FObjectLanesTest,"RidgeRide.ObjectLab.Lanes",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FObjectLanesTest::RunTest(const FString&)
{
    FSampleTable Rows;
    const auto& Points=FRideWorld::Get().InspectionPoints;
    for (const auto& P : Points)
        Rows.Run(P.Name,ERideRig::Bike,55,P.Yaw,FVector(P.XY,0.),100,nullptr,false,true);
    return !Points.IsEmpty() && Rows.Save(TEXT("lanes.csv"));
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FObjectAnglesTest,"RidgeRide.ObjectLab.Angles",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FObjectAnglesTest::RunTest(const FString&)
{
    const auto& Bodies=FRideWorld::Get().Contacts.Bodies;
    if (Bodies.Num()!=1 || Bodies[0].Role!=EContactRole::Solid) return false;
    const FBox& Wall=Bodies[0].Bounds;
    FSampleTable Rows;
    for (auto Rig : {ERideRig::Bike,ERideRig::Board,ERideRig::Skis})
    {
        const bool Bike=Rig==ERideRig::Bike;
        const double Arm=Bike ? BikeContact::HalfBase : SnowContact::HalfLength(Rig)-9.;
        const double Radius=Bike ? BikeContact::Radius : 9.;
        for (int32 Speed : {5,15,30,50,70,100})
        for (int32 Angle=0;Angle<=90;Angle+=15)
        {
            const FVector Direction=FRotator(0.,Angle,0.).Vector();
            const double Reach=FMath::Max(27.,Radius+Arm*Direction.X);
            const double Lead=Angle==90 ? 180. : Reach+8.;
            const double Side=Angle==90 ? -Wall.GetExtent().Y-100. : -Direction.Y*(Arm+8./Direction.X);
            Rows.Run(TEXT("wall"),Rig,Speed,Angle,{Wall.Min.X-Lead,Wall.GetCenter().Y+Side,0.},120,&Wall);
        }
        Rows.Run(TEXT("jump"),Rig,50,0.,{Wall.Min.X-600.,Wall.Max.Y+600.,0.},360,nullptr,true);
    }
    return Rows.Save(TEXT("angles.csv"));
}
#endif
