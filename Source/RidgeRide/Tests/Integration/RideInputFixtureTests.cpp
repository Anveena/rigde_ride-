#if WITH_DEV_AUTOMATION_TESTS
#include "RideInputFixture.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "Misc/Paths.h"
#include "InputKeyEventArgs.h"
#include "Launch/RidgeLaunch.h"
#include "Player/Input/RidgeViewport.h"

DEFINE_LOG_CATEGORY_STATIC(LogRideInputFixture, Warning, All);

namespace
{
    struct FFixtureDevices
    {
        TWeakObjectPtr<URidgeViewport> Client;
        uint64 Origin = 0;
        FInputDeviceId Keys = INPUTDEVICEID_NONE, Pad = INPUTDEVICEID_NONE;

        uint64 Stamp(double Seconds) const
        {
            return Origin + uint64(FMath::RoundToInt64(Seconds / FPlatformTime::GetSecondsPerCycle64()));
        }

        void Key(FInputDeviceId Device, FKey Button, EInputEvent Event, uint64 At) const
        {
            Client->InputKey(FInputKeyEventArgs(Client->Viewport, Device, Button, Event, At));
        }

        void Axis(FInputDeviceId Device, FKey Stick, float Value, uint64 At) const
        {
            Client->InputAxis(FInputKeyEventArgs(Client->Viewport, Device, Stick, Value, 0.f, 1, At));
        }

        void Pedal(bool Down, uint64 At) const
        {
            Key(Keys, EKeys::W, Down ? IE_Pressed : IE_Released, At);
            if (Pad.IsValid()) Axis(Pad, EKeys::Gamepad_RightTriggerAxis, Down ? .6875f : 0.f, At);
        }
    };

    FFixtureDevices Fixture;
}

bool FRideInputFixture::Enabled()
{
    // A global verbose log level must never inject game input on its own.
    static const bool bEnabled = UE_LOG_ACTIVE(LogRideInputFixture, Verbose) &&
        IFileManager::Get().FileExists(*(FPaths::ProjectSavedDir() / TEXT("Temp/RideInputFixture.enable")));
    return bEnabled;
}

void FRideInputFixture::Start(URidgeViewport* View, uint64 StartCycles)
{
    Fixture = {};
    const auto& Launch = FRidgeLaunch::Get();
    if (!Enabled() || !View || !Launch.Quick || !Launch.Replay.IsEmpty()) return;

    // Quick start pre-claims the keyboard. Begin unclaimed so the normal
    // Start and P handlers exercise both ownership transfers and their Clears.
    View->Seats = {};
    View->BeginRideInput(StartCycles);
    Fixture.Client = View;
    Fixture.Origin = StartCycles;
    auto& Mapper = IPlatformInputDeviceMapper::Get();
    Fixture.Keys = Mapper.GetDefaultInputDevice();
    const auto Join = [&]()
    {
        const auto Device = Mapper.AllocateNewInputDeviceId();
        Mapper.Internal_MapInputDeviceToUser(Device, Mapper.GetPrimaryPlatformUser(), EInputDeviceConnectionState::Connected);
        Fixture.Key(Device, EKeys::Gamepad_Special_Right, IE_Pressed, Fixture.Stamp(.0001));
        return Device;
    };
    const auto First = Join();
    Fixture.Axis(First, EKeys::Gamepad_LeftX, -.425f, Fixture.Stamp(.0002));
    Fixture.Key(Fixture.Keys, EKeys::P, IE_Pressed, Fixture.Stamp(.0003));
    // Stale pad input after transfer must not reach either seat.
    Fixture.Axis(First, EKeys::Gamepad_LeftX, 1.f, Fixture.Stamp(.0004));
    if (Launch.Quick == 2)
    {
        Fixture.Pad = Join();
        Fixture.Axis(Fixture.Pad, EKeys::Gamepad_LeftX, .575f, Fixture.Stamp(.0002));
        Fixture.Axis(Fixture.Pad, EKeys::Gamepad_LeftX, 0.f, Fixture.Stamp(.0003));
    }
    Fixture.Pedal(true, Fixture.Stamp(.001));
    for (const bool Down : {true, false})
    {
        const auto At = Fixture.Stamp(Down ? .001 : .007);
        const auto Edge = Down ? IE_Pressed : IE_Released;
        Fixture.Key(Fixture.Keys, EKeys::SpaceBar, Edge, At);
        if (Fixture.Pad.IsValid()) Fixture.Key(Fixture.Pad, EKeys::Gamepad_LeftShoulder, Edge, At);
    }

    // Boundary at 15/120 s. Submit out of timestamp order and include two
    // equal timestamps. Exactly on the boundary still belongs to step 15.
    const auto Edge = Fixture.Stamp(.125);
    Fixture.Pedal(true, Edge + 1);
    Fixture.Pedal(false, Edge - 1);
    Fixture.Pedal(true, Edge);
    Fixture.Pedal(false, Edge);
    for (int32 I = 0; I < 40; ++I)
        Fixture.Pedal(I % 2 != 0, Fixture.Stamp(1.001 + .075 * I));

    UE_LOG(LogRideInputFixture, Display, TEXT("RidgeInputFixture injected seats=%d events_per_seat=52"), Launch.Quick);
}

void FRideInputFixture::Late(uint64 CompletedSteps)
{
    if (CompletedSteps == 8 && Fixture.Client.IsValid())
    {
        // Earlier than current simulation time, delivered once just before step 9.
        Fixture.Pedal(false, Fixture.Stamp(.017));
        Fixture.Pedal(true, Fixture.Stamp(.018));
    }
    if (CompletedSteps == 600 && Fixture.Client.IsValid())
    {
        // Additional latency controls inside the G13 warm measurement window.
        for (int32 I=0;I<40;++I)
            Fixture.Pedal(I%2!=0,Fixture.Stamp(12.501+2.*I));
        Fixture.Client.Reset();
    }
}
#endif
