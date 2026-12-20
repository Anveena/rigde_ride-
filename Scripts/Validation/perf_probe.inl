// Included only in the sampling copy of Debug/RideTrace.cpp. Never enable in the reference binary.
#include "DynamicResolutionState.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "Framework/RidgeGameMode.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CoreDelegates.h"
#include "Misc/CommandLine.h"
#include "Performance/LatencyMarkerModule.h"
#include "SceneView.h"
#include "SceneViewExtension.h"
#include "ShaderCompiler.h"
#include "ShaderPipelineCache.h"
#include "UnrealClient.h"
#include "Vehicles/Bike/RidgeBike.h"

namespace RidePerformance
{
    static double Now() { return FPlatformTime::ToSeconds64(FPlatformTime::Cycles64()); }
    static FString Folder;
    static bool Diagnostic;
    static double RideOrigin;
    static void Write(const TCHAR* Name, const FString& Text, bool Append=false)
    {
        if (!FFileHelper::SaveStringToFile(Text, *(Folder/Name), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,
                &IFileManager::Get(), Append ? FILEWRITE_Append : 0))
            UE_LOG(LogTemp, Error, TEXT("Probe cannot save %s"), Name);
    }

    struct FPresent { uint64 Frame; double Begin, End; };
    struct FStep { uint64 Frame; double Time; int32 Seat; uint64 Index; FVector Position; };
    struct FInput { FStep At; FRideInputEvent Event; };
    struct FDraw
    {
        uint64 Frame; double Time; FIntPoint Size; int32 Seat; FIntRect Rect;
        uint64 Index; double Alpha, Rate;
    };
    struct FView { uint64 Frame; int32 Seat; FIntRect Rect; float Primary, Secondary; int32 AA; };
    struct FSetting { uint64 Frame; double Time; const TCHAR* Name; double Value; };
    static TArray<FStep> Samples;
    static TArray<FInput> Inputs;
    static TArray<FDraw> Draws;
    static TArray<FView> Views;
    static TArray<FSetting> Settings;
    static TArray<FPresent> Presents;
    static FCriticalSection PresentLock;

    // Slate passes the game frame counter to both D3D12 PresentChecked callbacks.
    // No UObject access on the submission thread. A missing callback stays visible.
    class FMarkers final : public ILatencyMarkerModule
    {
    public:
        bool Enabled=true;
        void SetPresentLatencyMarkerStart(uint64 Frame) override
        {
            const double Time=Now();
            FScopeLock Lock(&PresentLock);
            Presents.Add(FPresent{Frame,Time,0.});
        }
        void SetPresentLatencyMarkerEnd(uint64 Frame) override
        {
            const double Time=Now();
            FScopeLock Lock(&PresentLock);
            if (!Presents.IsEmpty() && Presents.Last().Frame==Frame && !Presents.Last().End)
                Presents.Last().End=Time;
            else Presents.Add(FPresent{Frame,0.,Time});
        }
        void Initialize() override {}
        void SetEnabled(bool) override {}
        bool GetEnabled() override { return Enabled; }
        bool GetAvailable() override { return true; }
        void SetFlashIndicatorEnabled(bool) override {}
        bool GetFlashIndicatorEnabled() override { return false; }
        void SetInputSampleLatencyMarker(uint64) override {}
        void SetSimulationLatencyMarkerStart(uint64) override {}
        void SetSimulationLatencyMarkerEnd(uint64) override {}
        void SetRenderSubmitLatencyMarkerStart(uint64) override {}
        void SetRenderSubmitLatencyMarkerEnd(uint64) override {}
        void SetFlashIndicatorLatencyMarker(uint64) override {}
        void SetCustomLatencyMarker(uint32,uint64) override {}
        float GetTotalLatencyInMs() override { return 0; }
        float GetGameLatencyInMs() override { return 0; }
        float GetRenderLatencyInMs() override { return 0; }
        float GetSimulationLatencyInMs() override { return 0; }
        float GetRenderSubmitLatencyInMs() override { return 0; }
        float GetPresentLatencyInMs() override { return 0; }
        float GetDriverLatencyInMs() override { return 0; }
        float GetOSRenderQueueLatencyInMs() override { return 0; }
        float GetGPURenderLatencyInMs() override { return 0; }
        float GetRenderSubmitOffsetFromFrameStartInMs() override { return 0; }
        float GetPresentOffsetFromFrameStartInMs() override { return 0; }
        float GetDriverOffsetFromFrameStartInMs() override { return 0; }
        float GetOSRenderQueueOffsetFromFrameStartInMs() override { return 0; }
        float GetGPURenderOffsetFromFrameStartInMs() override { return 0; }
    };
    static TUniquePtr<FMarkers> Markers;
    // This installed UE 5.9 is built with MSVC 19.44. Its engine-side downcast
    // subtracts one pointer width. 19.52 instead places the empty base at byte 7.
    // IModularFeatures stores this opaque identity and never dereferences it.
    static IModularFeature* Feature(ILatencyMarkerModule* Module)
    {
        static_assert(sizeof(void*)==8 && sizeof(FMarkers)>sizeof(void*));
        return reinterpret_cast<IModularFeature*>(reinterpret_cast<uint8*>(Module)+sizeof(void*));
    }

    class FViews final : public FSceneViewExtensionBase
    {
    public:
        explicit FViews(const FAutoRegister& Registration) : FSceneViewExtensionBase(Registration) {}
        void BeginRenderViewFamily(FSceneViewFamily& Family) override
        {
            if (!Family.bIsMainViewFamily) return;
            // Legacy static driver has matching actual and upper fractions. Require dynamic resolution off.
            const auto* Driver=Family.GetScreenPercentageInterface();
            const float Fraction=Driver ? Driver->GetResolutionFractionsUpperBound()[GDynamicPrimaryResolutionFraction] : -1.f;
            int32 Seat=0;
            for (const FSceneView* V : Family.Views)
                Views.Add(FView{Family.FrameCounter,++Seat,V->UnscaledViewRect,Fraction,Family.SecondaryViewFraction,int32(V->AntiAliasingMethod)});
        }
    };
    static TSharedPtr<FViews, ESPMode::ThreadSafe> Extension;
    static void Quality(double Time, FViewport& Port)
    {
        auto Add=[Time](const TCHAR* Name, double Value){ Settings.Add(FSetting{GFrameCounter,Time,Name,Value}); };
        FDynamicResolutionStateInfos Info;
        GEngine->GetDynamicResolutionCurrentStateInfos(Info);
        Add(TEXT("engine.dynamicStatus"), int32(Info.Status));
        Add(TEXT("engine.windowMode"), int32(Port.GetWindowMode()));
        Add(TEXT("shader.jobs"),GShaderCompilingManager ? GShaderCompilingManager->GetNumRemainingJobs() : -1);
        Add(TEXT("pso.remaining"),FShaderPipelineCache::NumPrecompilesRemaining());
        for (const TCHAR* Name : {
            TEXT("sg.ViewDistanceQuality"),TEXT("sg.AntiAliasingQuality"),TEXT("sg.ShadowQuality"),
            TEXT("sg.GlobalIlluminationQuality"),TEXT("sg.ReflectionQuality"),TEXT("sg.PostProcessQuality"),
            TEXT("sg.TextureQuality"),TEXT("sg.EffectsQuality"),TEXT("sg.FoliageQuality"),TEXT("sg.ShadingQuality"),
            TEXT("sg.LandscapeQuality"),TEXT("sg.ResolutionQuality"),TEXT("r.ScreenPercentage"),TEXT("r.SecondaryScreenPercentage.GameViewport"),
            TEXT("r.DynamicRes.OperationMode"),TEXT("r.VSync"),TEXT("t.MaxFPS"),TEXT("r.AntiAliasingMethod"),
            TEXT("r.TemporalAA.Upsampling"),TEXT("r.ShadowQuality"),TEXT("r.Shadow.MaxResolution"),
            TEXT("r.Shadow.MaxCSMResolution"),TEXT("r.Shadow.CSM.MaxCascades"),TEXT("r.Shadow.Virtual.Enable"),
            TEXT("r.Nanite"),TEXT("r.PSOPrecaching"),TEXT("r.ShaderPipelineCache.Enabled"),
            TEXT("r.NGX.DLSS.Enable"),TEXT("r.Streamline.DLSSG.Enable"),TEXT("r.FidelityFX.FSR3.Enabled")})
            if (auto* CVar=IConsoleManager::Get().FindConsoleVariable(Name)) Add(Name,CVar->GetFloat());
    }

    static void Draw()
    {
        UGameViewportClient* Client=GEngine->GameViewport;
        if (!Client || !Client->Viewport || !Client->GetGameInstance() || !Client->GetWorld()) return;
        const auto* Mode=Client->GetWorld()->GetAuthGameMode<ARidgeGameMode>();
        if (!Mode) return;
        const auto Size=Client->Viewport->GetSizeXY();
        const double Time=Now();
        if (Draws.IsEmpty() || GFrameCounter%120==0) Quality(Time,*Client->Viewport);
        int32 Seat=0;
        for (ULocalPlayer* Player : Client->GetGameInstance()->GetLocalPlayers())
        {
            ++Seat;
            auto* PC=Player->GetPlayerController(Client->GetWorld());
            const auto* Rider=PC ? Cast<ARidgeBike>(PC->GetPawn()) : nullptr;
            if (!Rider) continue;
            const auto End=Player->Origin+Player->Size;
            FIntRect Rect(FMath::RoundToInt(Player->Origin.X*Size.X),FMath::RoundToInt(Player->Origin.Y*Size.Y),
                          FMath::RoundToInt(End.X*Size.X),FMath::RoundToInt(End.Y*Size.Y));
            Draws.Add(FDraw{GFrameCounter,Time,Size,Seat,Rect,Rider->GetSimulation().GetStepIndex(),
                Mode->GetPresentationAlpha(),Mode->DebugRate()});
        }
    }

    static const TCHAR* StepHeader=TEXT("frame,time,seat,step,x,y,z\n");
    static const TCHAR* InputHeader=TEXT("frame,time,seat,step,event,action,value\n");
    static FString StepLine(const FStep& S)
    {
        return FString::Printf(TEXT("%llu,%.17g,%d,%llu,%.17g,%.17g,%.17g\n"),
            S.Frame,S.Time,S.Seat,S.Index,S.Position.X,S.Position.Y,S.Position.Z);
    }
    static FString InputLine(const FInput& I)
    {
        return FString::Printf(TEXT("%llu,%.17g,%d,%llu,%.17g,%d,%.9g\n"),I.At.Frame,I.At.Time,I.At.Seat,
            I.At.Index,RideOrigin+(I.Event.Capture>=0. ? I.Event.Capture : I.Event.Time),int32(I.Event.Action),double(I.Event.Value));
    }
    static void Sample(int32 Seat, const FBikeSimulation& Sim)
    {
        const FStep S{GFrameCounter,Now(),Seat,Sim.GetStepIndex(),Sim.GetState().Position};
        Samples.Add(S);
        for (const auto& Event : Sim.ConsumedInputs)
        {
            Inputs.Add(FInput{S,Event});
            if (Diagnostic) Write(TEXT("input.csv"),InputLine(Inputs.Last()),true);
        }
        if (Diagnostic && !(S.Index%60)) Write(TEXT("safe.csv"),StepLine(S),true);
    }

    static void Finish()
    {
        IModularFeatures::Get().UnregisterModularFeature(ILatencyMarkerModule::GetModularFeatureName(), Feature(Markers.Get()));
        Extension.Reset();
        FString Out=TEXT("frame,begin,end\n");
        {
            FScopeLock Lock(&PresentLock);
            for (const auto& P : Presents)
                Out+=FString::Printf(TEXT("%llu,%.17g,%.17g\n"),P.Frame,P.Begin,P.End);
        }
        Write(TEXT("present.csv"),Out);
        Out=TEXT("frame,time,width,height,seat,x,y,w,h,step,alpha,rate\n");
        for (const auto& D : Draws)
            Out+=FString::Printf(TEXT("%llu,%.17g,%d,%d,%d,%d,%d,%d,%d,%llu,%.17g,%.17g\n"),
                D.Frame,D.Time,D.Size.X,D.Size.Y,D.Seat,D.Rect.Min.X,D.Rect.Min.Y,D.Rect.Width(),D.Rect.Height(),
                D.Index,D.Alpha,D.Rate);
        Write(TEXT("draw.csv"),Out);
        Out=TEXT("frame,seat,x,y,w,h,primary,secondary,aa\n");
        for (const auto& V : Views)
            Out+=FString::Printf(TEXT("%llu,%d,%d,%d,%d,%d,%.9g,%.9g,%d\n"),V.Frame,V.Seat,
                V.Rect.Min.X,V.Rect.Min.Y,V.Rect.Width(),V.Rect.Height(),double(V.Primary),double(V.Secondary),V.AA);
        Write(TEXT("view.csv"),Out);
        Out=TEXT("frame,time,name,value\n");
        for (const auto& S : Settings)
            Out+=FString::Printf(TEXT("%llu,%.17g,%s,%.17g\n"),S.Frame,S.Time,S.Name,S.Value);
        Write(TEXT("quality.csv"),Out);
        Out=StepHeader;
        for (const auto& S : Samples) Out+=StepLine(S);
        Write(TEXT("step.csv"),Out);
        if (!Diagnostic)
        {
            Out=InputHeader;
            for (const auto& I : Inputs) Out+=InputLine(I);
            Write(TEXT("input.csv"),Out);
        }
    }
    static void Start(int32 Seat, double Origin)
    {
        RideOrigin=Origin;
        if (Folder.IsEmpty())
        {
            Folder=FPaths::ProjectSavedDir()/TEXT("Reports/Tests/Performance");
            IFileManager::Get().MakeDirectory(*Folder,true);
            Diagnostic=FParse::Param(FCommandLine::Get(),TEXT("forcelogflush"));
            Write(TEXT("start.csv"),TEXT("seat,origin\n"));
            if (Diagnostic)
            {
                Write(TEXT("safe.csv"),StepHeader);
                Write(TEXT("input.csv"),InputHeader);
            }
            Samples.Reserve(36000); Inputs.Reserve(2048); Draws.Reserve(96000);
            Views.Reserve(96000); Presents.Reserve(48000); Settings.Reserve(16000);
            Extension=FSceneViewExtensions::NewExtension<FViews>();
            Markers=MakeUnique<FMarkers>();
            const auto Key=ILatencyMarkerModule::GetModularFeatureName();
            auto& Features=IModularFeatures::Get();
            Features.RegisterModularFeature(Key,Feature(Markers.Get()));
            if (Features.GetModularFeatureImplementationCount(Key)!=1 ||
                Features.GetModularFeatureImplementation(Key,0)!=Feature(Markers.Get()))
            {
                Features.UnregisterModularFeature(Key,Feature(Markers.Get()));
                UE_LOG(LogTemp,Error,TEXT("Latency marker registration mismatch"));
            }
            GEngine->GameViewport->OnEndDraw().AddStatic(&Draw);
            FCoreDelegates::OnEnginePreExit.AddStatic(&Finish);
        }
        Write(TEXT("start.csv"),FString::Printf(TEXT("%d,%.17g\n"),Seat,Origin),true);
    }
}
