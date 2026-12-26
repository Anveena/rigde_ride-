#include "RideVideoMemory.h"
#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
THIRD_PARTY_INCLUDES_START
#include <dxgi1_4.h>
THIRD_PARTY_INCLUDES_END
#include "Windows/HideWindowsPlatformTypes.h"
#elif PLATFORM_MAC
#include "DynamicRHI.h"
THIRD_PARTY_INCLUDES_START
#import <Metal/Metal.h>
THIRD_PARTY_INCLUDES_END
#endif

uint64 RideVideoMemory(uint64& Budget)
{
    Budget=0;
    uint64 Total=0;
#if PLATFORM_WINDOWS
    void* Lib=FPlatformProcess::GetDllHandle(TEXT("dxgi.dll"));
    if (!Lib) return 0;
    auto Create=reinterpret_cast<decltype(&CreateDXGIFactory1)>(FPlatformProcess::GetDllExport(Lib,TEXT("CreateDXGIFactory1")));
    IDXGIFactory1* Factory=nullptr;
    if (Create && SUCCEEDED(Create(IID_PPV_ARGS(&Factory))))
    {
        IDXGIAdapter1* Adapter=nullptr;
        for (UINT Index=0;Factory->EnumAdapters1(Index,&Adapter)==S_OK;++Index)
        {
            IDXGIAdapter3* Stats=nullptr;
            if (SUCCEEDED(Adapter->QueryInterface(IID_PPV_ARGS(&Stats))))
            {
                DXGI_QUERY_VIDEO_MEMORY_INFO Info{};
                if (SUCCEEDED(Stats->QueryVideoMemoryInfo(0,DXGI_MEMORY_SEGMENT_GROUP_LOCAL,&Info)))
                    { Total+=Info.CurrentUsage; Budget+=Info.Budget; }
                Stats->Release();
            }
            Adapter->Release();
        }
        Factory->Release();
    }
    FPlatformProcess::FreeDllHandle(Lib);
#elif PLATFORM_MAC
    // Query the renderer's device, including on Macs with multiple GPUs.
    if (RHIGetInterfaceType() == ERHIInterfaceType::Metal)
    {
        id<MTLDevice> Device = (__bridge id<MTLDevice>)GDynamicRHI->RHIGetNativeDevice();
        Budget = Device.recommendedMaxWorkingSetSize;
        Total = Device.currentAllocatedSize;
    }
#endif
    return Total;
}

FRideMemoryBudget FRideMemoryBudget::Measure(uint64& Usage, uint64& Budget)
{
    constexpr int64 Unit = 1024 * 1024;
    const auto Mem = FPlatformMemory::GetStats();
    Usage = RideVideoMemory(Budget);
    return {FMath::Min<int64>(1024*Unit, FMath::Min(Mem.AvailableVirtual, Mem.AvailablePhysical)/4),
        Budget ? FMath::Min<int64>(512*Unit, (Budget-FMath::Min(Budget,Usage))/4) : 128*Unit};
}

FRideMemoryBudget FRideMemoryBudget::GearShare(uint64 Usage, uint64 Budget)
{
    constexpr int64 Unit = 1024 * 1024;
    const auto Mem = FPlatformMemory::GetStats();
    const int64 CpuFree = FMath::Min(Mem.AvailableVirtual, Mem.AvailablePhysical)/4;
    const int64 GpuFree = (Budget - FMath::Min(Usage, Budget))/4;
    return {FMath::Clamp<int64>(CpuFree-1024*Unit, 0, 1024*Unit),
        FMath::Clamp<int64>(GpuFree-512*Unit, 0, 512*Unit)};
}
