#pragma once
#if WITH_DEV_AUTOMATION_TESTS
#include "Framework/RideSnapshot.h"
#include "GridVisibility.h"
#include "Misc/AutomationTest.h"

class ARidgeGameMode;
class URidgeViewport;

class FGridRun final : public IAutomationLatentCommand
{
public:
    FGridRun(FAutomationTestBase& Owner,ARidgeGameMode& Game,URidgeViewport& View,const FString& Case);
    bool Update() override;
    void Ready(TArrayView<FBikeSimulation*> Bikes);
    bool Complete() const;
    void Before(TArrayView<FBikeSimulation*> Bikes);
    TArray<FRideInteraction>* AfterRiders(TArrayView<FBikeSimulation*> Bikes);
    void Reject(TArrayView<FBikeSimulation*> Bikes);
    void Commit(TArrayView<FBikeSimulation*> Bikes);
private:
    bool Start();
    bool Withdraw();
    bool Save() const;
    void Check(bool Ok,const TCHAR* Reason);
    FAutomationTestBase& Test;
    ARidgeGameMode& Mode;
    URidgeViewport& View;
    bool Reverse,Single,Departure,Failed=false,Running=false,Departed=false;
    uint64 Round=27001,Binding=0,Committed=0,Attempts=0,Fault=0;
    double Begin=FPlatformTime::Seconds();
    FDelegateHandle Draw;
    FRideSnapshot Snapshot,Reference;
    FString BoundEquipment;
    uint64 BoundWorld=0;
    FGridVisibility Visibility;
    TArray<FRideInteraction> Events;
    TArray<uint8> Prior,Old;
    FString Folder;
    FString Steps=TEXT("race,step,state,events,contacts,ticket,bodies,visible,rollbacks,attempts,frame,seconds,working_set,commit\n");
    FString Tracks=TEXT("race,step,order,seat,player,generation,equipment,x,y,z,speed,yaw,rig,swap,down,recovery,mounted,rewind,grounded,hit,contact,body,part,life,toss,target\n");
    FString Inputs=TEXT("race,step,player,sequence,time,capture,action,value\n");
    FString Interactions=TEXT("race,step,kind,actor,target\n");
};
#endif
