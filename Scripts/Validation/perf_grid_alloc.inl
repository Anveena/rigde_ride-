// Probe only. Counters and trace storage are fixed before the first ride.
namespace GridAlloc
{
    enum EPhase : int32 { Before, Riders, Nearby, Resolve, Finish, Capture, Count };
    struct FAttempt
    {
        int32 Step, Frame, Index, Committed;
        int32 Calls[Count][3];
        RideBaseline::FQueries Totals;
    };
    inline bool Enabled=false;
    inline FAttempt Rows[4096]{};
    inline int32 Num=0;
    inline EPhase Phase=Before;
    inline FAttempt* Active=nullptr;
    inline RideAlloc::FStack First[Count][2][2]{};

    inline void Begin(uint64 Step)
    {
        check(!Active && Num<UE_ARRAY_COUNT(Rows) && RideBaseline::Current);
        Active=&Rows[Num++];
        Active->Step=int32(Step);
        Active->Index=RideBaseline::CapturedSteps();
        Active->Frame=int32(GFrameCounter);
        Phase=Before;
    }
    inline void End(bool Committed)
    {
        if (!Active) return;
        Active->Committed=int32(Committed);
        Active->Totals=*RideBaseline::Current;
        Active=nullptr;
    }
    inline void Record(int32 Kind)
    {
        if (!Active) return;
        ++Active->Calls[Phase][Kind];
        if (Kind>1) return;
        auto& Trace=First[Phase][Active->Step>120][Kind];
        if (Trace.Sample) return;
        Trace.Sample=Num;
        Trace.Depth=RtlCaptureStackBackTrace(0,UE_ARRAY_COUNT(Trace.PC),Trace.PC,nullptr);
    }
    inline void Dump()
    {
        if (!Num) return;
        const FString Path=FPaths::ProjectSavedDir();
        auto Save=[&](const TCHAR* File,const FString& Text)
        {
            FFileHelper::SaveStringToFile(Text,*(Path/File),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
        };
        const TCHAR* Names[]={TEXT("before"),TEXT("riders"),TEXT("nearby"),TEXT("resolve"),TEXT("finish"),TEXT("capture")};
        FString Text=TEXT("row,step,frame,index,committed,malloc,realloc,free,support,candidates,triangles,cache_hits,cache_misses,parses,mesh_loads\n");
        FString Calls=TEXT("row,phase,malloc,realloc,free\n");
        for (int32 I=0;I<Num;++I)
        {
            const auto& R=Rows[I];
            const auto& Q=R.Totals;
            Text.Appendf(TEXT("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n"),I+1,R.Step,R.Frame,R.Index,
                R.Committed,Q.Malloc,Q.Realloc,Q.Free,Q.Support,Q.Candidates,Q.Triangles,Q.CacheHits,Q.CacheMisses,Q.Parses,Q.MeshLoads);
            for (int32 P=0;P<Count;++P)
            {
                const auto& C=R.Calls[P];
                if (C[0] || C[1] || C[2])
                    Calls.Appendf(TEXT("%d,%s,%d,%d,%d\n"),I+1,Names[P],C[0],C[1],C[2]);
            }
        }
        Save(TEXT("attempts.csv"),Text);
        Save(TEXT("allocations.csv"),Calls);
        Text.Reset();
        FPlatformStackWalk::InitStackWalking();
        for (int32 P=0;P<Count;++P)
        for (const auto& Window : First[P])
        for (int32 Kind=0;Kind<2;++Kind)
        {
            const auto& S=Window[Kind];
            if (!S.Sample) continue;
            Text.Appendf(TEXT("row=%d phase=%s kind=%d\n"),S.Sample,Names[P],Kind);
            for (int32 I=0;I<S.Depth;++I)
            {
                FProgramCounterSymbolInfo Info{};
                FPlatformStackWalk::ProgramCounterToSymbolInfo(uint64(S.PC[I])-1,Info);
                Text.Appendf(TEXT("%p %s %s:%d\n"),S.PC[I],ANSI_TO_TCHAR(Info.FunctionName),
                    ANSI_TO_TCHAR(Info.Filename),Info.LineNumber);
            }
        }
        Save(TEXT("grid-stacks.txt"),Text);
    }
}
