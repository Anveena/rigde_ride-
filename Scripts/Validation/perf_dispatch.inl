#include "Windows/WindowsHWrapper.h"
#include "Tests/RidgeTestOutput.h"
#include "Misc/FileHelper.h"
namespace ScheduleProbe
{
    // For this local diagnostic validate each counter against PerfOS before launch.
    struct FProcessorData
    {
        uint32 First;
        uint32 Count,Other[4];
    };
    using FSnapshot=LONG (WINAPI*)(ULONG,void*,ULONG,ULONG*);
    static FSnapshot Query=nullptr;
    static FProcessorData ReadCPU(uint32 Index)
    {
        FProcessorData CPU[64];
        ULONG Size=0;
        verify(Query(23,CPU,sizeof(CPU),&Size)==0);
        check(Size==GetActiveProcessorCount(ALL_PROCESSOR_GROUPS)*sizeof(FProcessorData) && Index<Size/sizeof(FProcessorData));
        return CPU[Index];
    }
    struct FAudit
    {
        uint32 Thread,Logical,EndCPU,Switches,GapSwitches;
        uint64 Start,Stop,Cycles,Reasons,OuterStart,OuterStop;
        uint64 BeforeRead,AfterRead,CycleStart,CycleStop;
        uint32 SwitchStart,SwitchStop;
        FProcessorData First,Last;
    };
    static constexpr int EmptyPairs=128;
    static FAudit Rows[481+EmptyPairs]{};
    static HANDLE Profile=nullptr;
    static uint32 Prior=0;
    static PERFORMANCE_DATA Capture()
    {
        PERFORMANCE_DATA D{};
        D.Size=sizeof(D);
        D.Version=PERFORMANCE_DATA_VERSION;
        verify(ReadThreadProfilingData(Profile,READ_THREAD_PROFILING_FLAG_DISPATCHING,&D)==0);
        return D;
    }
    static void BeginStep(int32 Step)
    {
        if (Step==1)
        {
            verify(EnableThreadProfiling(GetCurrentThread(),THREAD_PROFILING_FLAG_DISPATCH,0,&Profile)==0);
            Prior=0;
            Query=reinterpret_cast<FSnapshot>(FPlatformProcess::GetDllExport(FPlatformProcess::GetDllHandle(TEXT("ntdll.dll")),TEXT("NtQuerySystemInformation")));
            check(Query);
        }
        auto& R=Rows[Step];
        R.Thread=GetCurrentThreadId();
        verify(R.Thread==Rows[1].Thread);
        R.Logical=GetCurrentProcessorNumber();
        R.OuterStart=FPlatformTime::Cycles64();
        R.First=ReadCPU(R.Logical);
        R.BeforeRead=FPlatformTime::Cycles64();
        const auto D=Capture();
        R.CycleStart=D.CycleTime;
        R.SwitchStart=D.ContextSwitchCount;
        R.Switches=R.SwitchStart;
        R.GapSwitches=R.Switches-Prior;
        R.Start=FPlatformTime::Cycles64();
    }
    static void EndStep(int32 Step)
    {
        auto& R=Rows[Step];
        R.Stop=FPlatformTime::Cycles64();
        const auto D=Capture();
        R.AfterRead=FPlatformTime::Cycles64();
        R.Last=ReadCPU(R.Logical);
        R.OuterStop=FPlatformTime::Cycles64();
        R.EndCPU=GetCurrentProcessorNumber();
        R.CycleStop=D.CycleTime;
        R.SwitchStop=D.ContextSwitchCount;
        R.Cycles=R.CycleStop-R.CycleStart;
        R.Switches=R.SwitchStop-R.SwitchStart;
        Prior=D.ContextSwitchCount;
        R.Reasons=D.WaitReasonBitMap;
    }
    static void SaveCycles()
    {
        // Empty pairs run only after the last measured step. Never subtract them.
        for(int I=481;I<=480+EmptyPairs;++I)
        {
            BeginStep(I);
            EndStep(I);
        }
        verify(DisableThreadProfiling(Profile)==0);
        Profile=nullptr;
        FString Report=TEXT("step,thread,cpu,end_cpu,thread_cycles,qpc_us,switches,gap_switches,reasons,dpc_queued,outer_us\n");
        for(int I=1;I<=480;++I)
        {
            const auto& R=Rows[I];
            Report+=FString::Printf(TEXT("%d,%u,%u,%u,%llu,%.3f,%u,%u,%llu,%u,%.3f\n"),
                I,R.Thread,R.Logical,R.EndCPU,R.Cycles,FPlatformTime::ToSeconds64(R.Stop-R.Start)*1e6,
                R.Switches,R.GapSwitches,R.Reasons,R.Last.Count-R.First.Count,
                FPlatformTime::ToSeconds64(R.OuterStop-R.OuterStart)*1e6);
        }
        FFileHelper::SaveStringToFile(Report,*(RidgeTestOutput::Directory()/TEXT("dispatch.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
        FString Windows=TEXT("index,thread,cpu,end_cpu,outer_start,before_read,start,stop,after_read,outer_stop,cycle_start,cycle_stop,switch_start,switch_stop,dpc_before,dpc_after\n");
        for(int I=1;I<=480+EmptyPairs;++I)
        {
            const auto& R=Rows[I];
            Windows+=FString::Printf(TEXT("%d,%u,%u,%u,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%u,%u,%u,%u\n"),
                I,R.Thread,R.Logical,R.EndCPU,R.OuterStart,R.BeforeRead,R.Start,R.Stop,R.AfterRead,R.OuterStop,
                R.CycleStart,R.CycleStop,R.SwitchStart,R.SwitchStop,R.First.Count,R.Last.Count);
        }
        FFileHelper::SaveStringToFile(Windows,*(RidgeTestOutput::Directory()/TEXT("dispatch-windows.csv")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    }
}
