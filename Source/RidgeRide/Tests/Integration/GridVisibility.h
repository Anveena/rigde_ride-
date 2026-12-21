#pragma once

#if WITH_DEV_AUTOMATION_TESTS
#include "CoreMinimal.h"

class ARidgeBike;
class URidgeViewport;

// Game-thread observer for OnEndDraw. Does not create views, load assets or
// contribute streaming demand. Keep one observer through all rounds of a run.
struct FGridVisibility
{
    void Sample(URidgeViewport& View,TConstArrayView<TWeakObjectPtr<ARidgeBike>> Riders,uint64 Race,uint64 Step);
    bool Save(const FString& Directory) const;

private:
    bool RecordedSettings=false;
    FString Views=TEXT("race,step,frame,view,seat,player,generation,rig,swap,proxy,recent,in_view,height_px,clear,seen,x1,y1,x2,y2,min_x,max_x,min_y,max_y\n");
    FString Resources=TEXT("race,step,frame,seconds,world,views,simulated,proxies,left,right,both,unique,slots,roots,users,shared,reads,loaded,denied,errors,gear_cpu,gear_gpu,working_set,peak_working_set,commit,peak_commit,gpu,budget,available_cpu,width,height\n");
};
#endif
