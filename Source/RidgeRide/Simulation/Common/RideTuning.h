#pragma once

#include "Gameplay/Tricks/RideStyle.h"

// Immutable snow profiles stay out of the per-step bike contact snapshot.
struct FSnowHandling
{
    double MaxLeanDegrees;
    double TurnDegreesPerSecond;
    double Traction;
    double Resistance; // cm/s²
    double SpeedCap;   // cm/s
};

namespace SnowHandling
{
    inline constexpr FSnowHandling Board{34., 105., 8., 21., 2240.};
    inline constexpr FSnowHandling Skis{26., 85., 11., 14., 2420.};
    inline constexpr double DryResistance = 185.;
    inline constexpr double DrySpeedCap = 960.;
    inline constexpr double BrakeDeceleration = 820.;
    inline constexpr double OverSpeedDeceleration = 370.;
}

struct FRideTuning
{
    double WheeliePitch = 22.0;
    double StoppiePitch = 15.0;
    double AirPitch = 40.0;
    double AeroDrag = 0.000038;
    double TuckReduction = 0.32;
    double UprightPenalty = 0.24;
    double PedalAcceleration = 425.0;
    double BrakeDeceleration = 850.0;
    // Flat reference speed (cm/s) at the high end of seated cadence.
    // Grade, surface resistance and rider input determine the speed in play.
    double TopSpeed = 2100.0;
    double SteerRate = 95.0;
    double AirSteerRatio = 0.22;
    double StandingAcceleration = 225.;
    double StandingSpeed = 270.;
    double StaminaDrain = .15;
    double DriveRatio = 6.;
    double DriftTraction = 2.6;
    double GroundTraction = 15.0;
    double MinJumpSpeed = 250.0;
    double MaxJumpSpeed = 535.0;
    double FullChargeTime = 0.34;
    double HardLandingSpeed = 900.0;
    double LandingPitchTolerance = 37.0;
    double GradeLimitGain = 1.25;
    double Gravity = 980.;
    double CrestMinSpeed = 550.; // cm/s
    double CrestPrediction = .12; // seconds
    double CompressedClearance = 22.; // cm of usable extension during rider preload
    double CrestClearance = 4.; // cm above the projected support
    double CrestPitchRate = 40.; // degrees/s
    double AlignedLandingGain = .85;
    double LandingCarry = .5;
    double CleanDrop = 250.;       // vertical clearance in cm
    double CleanWheelGap = 10.;    // unloaded tire clearance in cm
    double CleanSpeedGain = 280.;  // cm/s
    double CleanDuration = .85;
    double SteepGrade = .65;
    double SlideLimit = 245.;
    double SeparationLimit = 205.;
    double RunoutSpeed(double Speed, double Vz, double Grade) const
    {
        const double Projected = (Speed + Grade * Vz) / (1. + Grade * Grade);
        return FMath::Max(0., Projected > Speed ? FMath::Lerp(Speed, Projected, LandingCarry) : Projected);
    }
    double PickupRadius = 135.;
    double RunSpeed = 425.;
    double LiftSpeed = 155.;
    double ObstacleFallSpeed = 470.;
    double EjectionSpeed = 850.;
    double MaxImpactPitch = 21.;
};
