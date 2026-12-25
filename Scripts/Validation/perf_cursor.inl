// Disposable diagnostic only. Shadow keys never supply candidate lists or physics results.
#include "HAL/PlatformStackWalk.h"
#include "Misc/FileHelper.h"
#include "Tests/RidgeTestOutput.h"
#include "Windows/WindowsHWrapper.h"

namespace RideCursor
{
    struct FKey
    {
        uint64 Generation=0;
        FIntPoint Tile=FIntPoint::ZeroValue;
        bool Matches(FKey Other) const
        {
            return Generation && Generation==Other.Generation && Tile==Other.Tile;
        }
    };

    struct FTotals
    {
        int32 Calls, PreviousHits, Hits, Corrections, Advances;
    };

    struct FChange
    {
        int32 Step, Call, Correction, Seat, Grounded;
        FVector Offset, Point;
        FKey Previous, Current, Reset;
    };

    struct FTrace
    {
        void* PC[24];
        int32 Depth;
        void Capture()
        {
            Depth=RtlCaptureStackBackTrace(0,UE_ARRAY_COUNT(PC),PC,nullptr);
        }
    };

    inline FTotals Totals[480]{};
    inline FChange Changes[4096]{};
    inline FTrace ResetTrace{}, SupportTrace{};
    inline int32 Used=0;
    inline thread_local int32 Step=0, Seat=0;
    inline thread_local FKey Shadow{}, Reset{};
    inline thread_local FVector Offset=FVector::ZeroVector;
    inline thread_local bool Grounded=false;

    inline void Advance()
    {
        if (!Step) return;
        ++Totals[Step-1].Advances;
        Shadow={}; // Pre-G10: invalidate once on entering each rider's step.
    }

    struct FCorrection
    {
        FCorrection(uint32 Rider,bool OnGround,const FVector& Delta)
        {
            if (!Step) return;
            Seat=int32(Rider);
            Grounded=OnGround;
            Offset=Delta;
            Reset={};
            ++Totals[Step-1].Corrections;
        }
        ~FCorrection() { Seat=0; }
    };

    inline void Invalidate(uint64 Generation,FIntPoint Key)
    {
        if (!Step || !Seat) return;
        Reset={Generation,Key};
        if (!Used) ResetTrace.Capture();
    }

    inline void Observe(FKey Before,FKey After,const FVector& Point)
    {
        if (!Step) return;
        auto& T=Totals[Step-1];
        ++T.Calls;
        const bool Old=Shadow.Matches(After), Now=Before.Matches(After);
        T.PreviousHits+=int32(Old);
        T.Hits+=int32(Now);
        if (Old!=Now)
        {
            if (!Used) SupportTrace.Capture();
            check(Old && Seat && !Before.Generation && Reset.Matches(Shadow) && Used<UE_ARRAY_COUNT(Changes));
            Changes[Used++]={Step,T.Calls,T.Corrections,Seat,int32(Grounded),Offset,Point,Shadow,After,Reset};
        }
        Shadow=After;
        Reset={};
    }

    inline void Dump()
    {
        auto Write=[](const TCHAR* Name,const FString& Data)
        {
            const bool Saved=FFileHelper::SaveStringToFile(Data,*(RidgeTestOutput::Directory()/Name),
                FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
            check(Saved);
        };
        FString Text=TEXT("step,support,old_hits,hits,corrections,advances\n");
        for (int32 I=0;I<UE_ARRAY_COUNT(Totals);++I)
        {
            const auto& T=Totals[I];
            Text+=FString::Printf(TEXT("%d,%d,%d,%d,%d,%d\n"),I+1,T.Calls,T.PreviousHits,T.Hits,T.Corrections,T.Advances);
        }
        Write(TEXT("cursor-totals.csv"),Text);
        Text=TEXT("step,call,correction,seat,grounded,dx,dy,dz,x,y,z,old_gen,old_x,old_y,gen,key_x,key_y,reset_gen,reset_x,reset_y\n");
        for (int32 I=0;I<Used;++I)
        {
            const auto& C=Changes[I];
            Text+=FString::Printf(TEXT("%d,%d,%d,%d,%d,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%llu,%d,%d,%llu,%d,%d,%llu,%d,%d\n"),
                C.Step,C.Call,C.Correction,C.Seat,C.Grounded,C.Offset.X,C.Offset.Y,C.Offset.Z,C.Point.X,C.Point.Y,C.Point.Z,
                C.Previous.Generation,C.Previous.Tile.X,C.Previous.Tile.Y,C.Current.Generation,C.Current.Tile.X,C.Current.Tile.Y,
                C.Reset.Generation,C.Reset.Tile.X,C.Reset.Tile.Y);
        }
        Write(TEXT("cursor-calls.csv"),Text);
        Text.Reset();
        FPlatformStackWalk::InitStackWalking();
        for (const auto* Trace : {&ResetTrace,&SupportTrace})
        {
            Text+=Trace==&ResetTrace ? TEXT("[reset]\n") : TEXT("[support]\n");
            for (int32 I=0;I<Trace->Depth;++I)
            {
                FProgramCounterSymbolInfo Info{};
                FPlatformStackWalk::ProgramCounterToSymbolInfo(uint64(Trace->PC[I])-1,Info);
                Text+=FString::Printf(TEXT("%p %s %s:%d\n"),Trace->PC[I],ANSI_TO_TCHAR(Info.FunctionName),
                    ANSI_TO_TCHAR(Info.Filename),Info.LineNumber);
            }
        }
        Write(TEXT("cursor-stack.txt"),Text);
    }
}
