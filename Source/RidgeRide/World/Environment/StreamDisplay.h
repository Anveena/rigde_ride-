#pragma once
#include "CoreMinimal.h"

struct FWorldVisual;
class UMaterialInterface;

// Game-thread lifetime is the local round. Each world owns its renderer and
// polls its own asset handles. No callback ever captures the world or a slot.
class FStreamDisplay
{
public:
    struct FStats
    {
        int32 Active=0, Staged=0, Details=0, Queued=0, Retiring=0, Shared=0;
        int32 Submitted=0, Released=0, PendingAssets=0, Models=0, Requests=0;
        double ReleaseMs=0.;
    };

    FStreamDisplay();
    ~FStreamDisplay();
    FStreamDisplay(const FStreamDisplay&)=delete;
    FStreamDisplay& operator=(const FStreamDisplay&)=delete;

    // Visuals belongs to the candidate assembly until Publish or Cancel.
    void Stage(UWorld& World,UMaterialInterface* Material,TConstArrayView<FWorldVisual> Visuals);
    void Pump(int32 SubmitBudget,int32 ReleaseBudget);
    bool Ready() const;
    bool Failed() const;
    void Publish();
    void Cancel();
    // A single optional batch for the published assembly. Copies its inputs.
    void Detail(TConstArrayView<FWorldVisual> Visuals);
    const FStats& Stats() const;
    bool Visible(uint64 Id,uint64 Part) const;
private:
    struct FState;
    TUniquePtr<FState> State;
};
