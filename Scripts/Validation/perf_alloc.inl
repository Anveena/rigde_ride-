// Included only by the disposable Win64 allocation probe. No heap use in the hook.
#include "HAL/PlatformStackWalk.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#include "Windows/WindowsHWrapper.h"
#include "Debug/RideBaseline.h"

namespace RideAlloc
{
    struct FSample
    {
        int32 Step, Frame, Camera, Count, Capacity;
        int32 Calls[3];
    };
    struct FStack
    {
        int32 Sample, Depth;
        void* PC[24];
    };
    inline FSample Rows[16384]{};
    inline int32 Num=0;
    inline FSample* Active=nullptr;
    inline FStack First[2][2][2]{};

    struct FScope
    {
        explicit FScope(bool Camera)
        {
            check(!Active && Num<UE_ARRAY_COUNT(Rows));
            Active=&Rows[Num++];
            Active->Camera=Camera;
            Active->Step=RideBaseline::CapturedSteps();
            Active->Frame=int32(GFrameCounter);
        }
        void Size(int32 Count,int32 Capacity)
        {
            Active->Count=Count;
            Active->Capacity=Capacity;
        }
        ~FScope() { Active=nullptr; }
    };

    inline void Record(int32 Kind)
    {
        if (!Active) return;
        ++Active->Calls[Kind];
        if (Kind>1) return;
        FStack& Trace=First[Active->Camera][Active->Step>120][Kind];
        if (Trace.Sample) return;
        Trace.Sample=Num;
        Trace.Depth=RtlCaptureStackBackTrace(0,UE_ARRAY_COUNT(Trace.PC),Trace.PC,nullptr);
    }

    // Called after removal of GGameThreadMallocHook.
    inline void Dump()
    {
        const FString Path=FPaths::ProjectSavedDir();
        FString Text=TEXT("row,step,frame,camera,count,capacity,malloc,realloc,free\n");
        for (int32 I=0;I<Num;++I)
        {
            const auto& R=Rows[I];
            Text+=FString::Printf(TEXT("%d,%d,%d,%d,%d,%d,%d,%d,%d\n"),I+1,R.Step,R.Frame,
                R.Camera,R.Count,R.Capacity,R.Calls[0],R.Calls[1],R.Calls[2]);
        }
        FFileHelper::SaveStringToFile(Text,*(Path/TEXT("buffers.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
        Text.Reset();
        FPlatformStackWalk::InitStackWalking();
        for (const auto& Scope : First)
        for (const auto& Window : Scope)
        for (const auto& S : Window)
        {
            if (!S.Sample) continue;
            Text+=FString::Printf(TEXT("row=%d kind=%d\n"),S.Sample,int32(&S-Window));
            for (int32 I=0;I<S.Depth;++I)
            {
                FProgramCounterSymbolInfo Info{};
                FPlatformStackWalk::ProgramCounterToSymbolInfo(uint64(S.PC[I])-1,Info);
                Text+=FString::Printf(TEXT("%p %s %s:%d\n"),S.PC[I],ANSI_TO_TCHAR(Info.FunctionName),
                    ANSI_TO_TCHAR(Info.Filename),Info.LineNumber);
            }
        }
        FFileHelper::SaveStringToFile(Text,*(Path/TEXT("stacks.txt")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
}
