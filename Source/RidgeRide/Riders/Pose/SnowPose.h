#pragma once
#include "Simulation/Common/SnowContact.h"

// One local deck frame supplies the board, binding, boot and hand targets.
struct FSnowPose
{
    FVector Center[2], Hip, Target;
    FQuat Deck[2], Spine;
    double Grab, Spread;
    int32 Hand;
    bool Both = false;
    FVector Other = FVector::ZeroVector;
    FSnowPose(bool Pair, double Face, EAirMove Id, double Style, double Edge, double Weight,
        double Charge, double Fall)
    {
        using E = EAirMove;
        const auto Amount = [&](E Which){ return Id == Which ? Style : 0.; };
        Grab = Amount(E::Indy)+Amount(E::Melon)+Amount(E::Method)+Amount(E::Nose)
            + Amount(E::Tail)+Amount(E::Safety)+Amount(E::Mute)
            + Amount(E::Stale)+Amount(E::Japan)+Amount(E::Crail)+Amount(E::Seatbelt)
            + Amount(E::BoardMute)+Amount(E::Roast)+Amount(E::Chicken)+Amount(E::Rocket)
            + Amount(E::JapanSki)+Amount(E::Liu)+Amount(E::TailSki)+Amount(E::Octo)
            + Amount(E::TipSki)+Amount(E::Truck)+Amount(E::Venom)+Amount(E::DoubleMute);
        const double Tuck = FMath::Max(Grab,Amount(E::Tuck));
        Spread = Amount(E::Spread);
        const double Split = Amount(E::Daffy);
        const double Cross = Amount(E::Cross)+Amount(E::Mute)+Amount(E::DoubleMute);
        // Lift vertically before crossing the tips. Uncross before lowering.
        const double Raise = FMath::SmoothStep(0.,.36,Cross);
        const double Scissor = FMath::SmoothStep(.36,1.,Cross);
        for (int32 I=0; I<2; ++I)
        {
            const int32 Side = 2*I-1;
            Center[I] = FVector(Side*Split*46., (Pair ? SnowContact::Lane(I) : 0.)+Side*38.*Spread,
                Spread*17. + Split*18. + (I ? 17. : 4.)*Raise + 14.*Tuck);
            const double Kick = Amount(E::Liu) * Side;
            Center[I].X += 26.*Kick;
            Center[I].Z += (I ? 0. : 13.)*Amount(E::JapanSki);
            const double Tip = Amount(E::TipSki)+Amount(E::Truck);
            const double Tail = Amount(E::TailSki)+Amount(E::Octo);
            Deck[I] = FRotator(Side*Split*55.+Kick*39.+(Tip-Tail)*32.,
                -Side*Scissor*37.,Side*Spread*19.+Amount(E::JapanSki)*38.).Quaternion();
        }
        const double Reach = Amount(E::Nose)+Amount(E::Crail)+Amount(E::Rocket) - Amount(E::Tail)-Amount(E::Seatbelt);
        const double Height = 85. - 27.*Charge - 10.*FMath::Abs(Edge)/34. - 30.*Tuck - 57.*Fall;
        Hip = FVector(-10.*Weight + 19.*Reach - 14.*Fall,0,Height);
        const double Twist = (Pair ? 0. : 57. * Face - Amount(E::Shifty)*60.);
        Spine = FRotator(-18.-22.*Charge-50.*Tuck-48.*Fall,
            Twist - 45.*Reach*Face + Face*(Amount(E::Stale)*42.-Amount(E::Japan)*35.),
            -Edge*.44 + 18.*Amount(E::Method) + 35.*Amount(E::Japan)).Quaternion();
        const int32 Front = Face < 0 ? 1 : -1;
        Hand = Pair ? (Id==E::Mute || Id==E::Venom || Id==E::DoubleMute ? -1 : 1) :
            ((Id==E::Nose || Id==E::Melon || Id==E::Japan || Id==E::BoardMute ||
              Id==E::Seatbelt || Id==E::Chicken) ? Front : -Front);
        Both = Id==E::Truck || Id==E::Octo || Id==E::DoubleMute || Id==E::Rocket;
        if (Pair)
        {
            const double X = (Id==E::TipSki || Id==E::Truck) ? 66. :
                (Id==E::TailSki || Id==E::Octo) ? -62. : Id==E::Venom ? -21. : Id==E::Liu ? -14. : 16.;
            const int32 I = Id==E::JapanSki ? 0 : 1;
            Target = Center[I]+Deck[I].RotateVector(FVector(X,4.,4.));
            Other = Center[0]+Deck[0].RotateVector(FVector(X,-4.,4.));
        }
        else
        {
            const bool Heel = Id==E::Melon || Id==E::Method || Id==E::Stale ||
                Id==E::Roast || Id==E::Chicken || Id==E::Seatbelt;
            const double X = 73.*Reach + 18.*Amount(E::Japan)-15.*Amount(E::Stale);
            Target = Center[0]+FVector(X,Face*(Heel ? -12. : 12.),4.);
            Other = Center[0]+FVector(X,-Face*12.,4.);
        }
        if (Grab>0.)
        {
            for (int32 I=0; I<(Both ? 6 : 1); ++I)
            {
                const FVector Delta = (I%2 ? Other : Target) - Hip - Spine.RotateVector(FVector(0,(I%2 ? -Hand : Hand)*18,46));
                Hip += Grab * (Delta - Delta.GetClampedToMaxSize(62.));
            }
        }
    }
};
