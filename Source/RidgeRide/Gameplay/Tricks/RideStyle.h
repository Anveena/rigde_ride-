#pragma once

#include "CoreMinimal.h"

enum class ERideRig : uint8 { Bike, Board, Skis };
enum class EAirMove : uint8
{
    OneHand, Wrap, Table, OneLeg, Superman, Candy, Cliff, Nac, Kneel, Scissors, Can, Switch, Indian, McMetz, NoHands, HeelClick, LookDown, NoFeet, BarHop, Eagle, Lazy, Barney, Toboggan, Cordova, AirWalk, DoubleCan, Hart, Whip, Summit, Roll, Spin, BackFlip, FrontFlip, Indy, Melon, Method, Shifty, Nose, Tail, Stale, Japan, Crail, Seatbelt, BoardMute, Roast, Chicken, Rocket, Spread, Daffy, Cross, Tuck, Safety, Mute, JapanSki, Liu, TailSki, Octo, TipSki, Truck, Venom, DoubleMute
};
namespace RideStyle
{
    struct FMove
    {
        EAirMove Id;
        const TCHAR* Name;
        int32 Steps;
        int32 Points;
        uint8 Code; // LB=1, LT=2, RB=4, RT=8, Y=16, X=32; 64+ are flick sequences.
    };

    inline TConstArrayView<FMove> List(ERideRig Rig)
    {
        using E = EAirMove;
        static const FMove Bike[] = {
            {E::OneHand,TEXT("One Hander"),43,60,1},
            {E::Wrap,TEXT("Saran Wrap"),74,170,2},
            {E::Table,TEXT("Tabletop"),69,150,3},
            {E::OneLeg,TEXT("One Legger"),46,70,4},
            {E::Superman,TEXT("Superman"),88,230,5},
            {E::Candy,TEXT("Candy Bar"),81,190,6},
            {E::Cliff,TEXT("Cliffhanger"),96,270,7},
            {E::Nac,TEXT("Nac Nac"),79,180,9},
            {E::Kneel,TEXT("Bar Kneel"),76,180,10},
            {E::Scissors,TEXT("Scissors"),85,210,11},
            {E::Can,TEXT("Can Can"),76,170,12},
            {E::Switch,TEXT("Switchblade"),90,250,13},
            {E::Indian,TEXT("Indian Air"),92,250,14},
            {E::McMetz,TEXT("McMetz"),104,360,15},
            {E::NoHands,TEXT("No Hander"),57,110,17},
            {E::HeelClick,TEXT("Heel Clicker"),81,190,18},
            {E::LookDown,TEXT("Look Down"),83,210,19},
            {E::NoFeet,TEXT("No Footer"),56,100,20},
            {E::BarHop,TEXT("Bar Hop"),88,240,21},
            {E::Eagle,TEXT("Spread Eagle"),85,200,22},
            {E::Lazy,TEXT("Lazy Boy"),97,300,23},
            {E::Barney,TEXT("Barney"),64,140,24},
            {E::Toboggan,TEXT("Toboggan"),84,220,25},
            {E::Cordova,TEXT("Cordova"),95,290,26},
            {E::AirWalk,TEXT("Air Walk"),98,310,27},
            {E::DoubleCan,TEXT("Double Can Can"),94,260,28},
            {E::Hart,TEXT("Hart Attack"),103,340,29},
            {E::Whip,TEXT("Whipped Cat Nac"),105,360,30},
            {E::Summit,TEXT("Summit Extension"),110,600,31},
            {E::Roll,TEXT("Roll"),56,100,40},
            {E::Spin,TEXT("360"),82,180,64},
            {E::BackFlip,TEXT("Backflip"),95,250,65},
            {E::FrontFlip,TEXT("Frontflip"),98,270,66},
        };
        static const FMove Board[] = {
            {E::Indy,TEXT("Indy"),67,150,1},
            {E::Melon,TEXT("Melon"),67,150,2},
            {E::Method,TEXT("Method"),85,210,3},
            {E::Shifty,TEXT("Shifty"),56,100,4},
            {E::Nose,TEXT("Nose grab"),82,190,5},
            {E::Tail,TEXT("Tail grab"),82,190,6},
            {E::Stale,TEXT("Stalefish"),83,200,7},
            {E::Japan,TEXT("Japan"),89,230,9},
            {E::Crail,TEXT("Crail"),87,220,10},
            {E::Seatbelt,TEXT("Seatbelt"),92,250,11},
            {E::BoardMute,TEXT("Mute"),74,170,12},
            {E::Roast,TEXT("Roast beef"),78,190,13},
            {E::Chicken,TEXT("Chicken salad"),83,210,14},
            {E::Rocket,TEXT("Rocket"),94,270,15},
            {E::Indy,TEXT("Indy 360"),80,300,17},
            {E::Melon,TEXT("Melon 360"),80,300,18},
            {E::Method,TEXT("Method 360"),98,360,19},
            {E::Shifty,TEXT("Shifty 360"),69,250,20},
            {E::Nose,TEXT("Nose grab 360"),95,340,21},
            {E::Tail,TEXT("Tail grab 360"),95,340,22},
            {E::Stale,TEXT("Stalefish 360"),96,350,23},
            {E::Japan,TEXT("Japan 360"),102,380,25},
            {E::Crail,TEXT("Crail 360"),100,370,26},
            {E::Seatbelt,TEXT("Seatbelt 360"),105,400,27},
            {E::BoardMute,TEXT("Mute 360"),87,320,28},
            {E::Roast,TEXT("Roast beef 360"),91,340,29},
            {E::Chicken,TEXT("Chicken salad 360"),96,360,30},
            {E::Rocket,TEXT("Rocket 360"),107,420,24},
            {E::Method,TEXT("Method Rodeo"),110,600,31},
            {E::Roll,TEXT("Roll"),56,100,40},
            {E::Spin,TEXT("360"),82,180,64},
            {E::BackFlip,TEXT("Backflip"),95,250,65},
            {E::FrontFlip,TEXT("Frontflip"),98,270,66},
        };
        static const FMove Skis[] = {
            {E::Spread,TEXT("Spread Eagle"),66,140,1},
            {E::Daffy,TEXT("Daffy"),71,170,2},
            {E::Cross,TEXT("Cross skis"),76,180,3},
            {E::Tuck,TEXT("Tuck"),43,60,4},
            {E::Safety,TEXT("Safety grab"),70,150,5},
            {E::Mute,TEXT("Mute grab"),83,210,6},
            {E::JapanSki,TEXT("Japan grab"),85,220,7},
            {E::Liu,TEXT("Liu Kang"),86,215,9},
            {E::TailSki,TEXT("Tail grab"),84,210,10},
            {E::Octo,TEXT("Octograb"),94,260,11},
            {E::TipSki,TEXT("Tip grab"),81,195,12},
            {E::Truck,TEXT("Truck driver"),88,240,13},
            {E::Venom,TEXT("Venom"),89,240,14},
            {E::DoubleMute,TEXT("Double mute"),98,300,15},
            {E::Spread,TEXT("Spread Eagle 360"),79,290,17},
            {E::Daffy,TEXT("Daffy 360"),84,320,18},
            {E::Cross,TEXT("Cross skis 360"),89,330,19},
            {E::Tuck,TEXT("Tuck 360"),56,210,20},
            {E::Safety,TEXT("Safety grab 360"),83,300,21},
            {E::Mute,TEXT("Mute grab 360"),96,360,22},
            {E::JapanSki,TEXT("Japan grab 360"),98,370,23},
            {E::Liu,TEXT("Liu Kang 360"),99,365,25},
            {E::TailSki,TEXT("Tail grab 360"),97,360,26},
            {E::Octo,TEXT("Octograb 360"),107,410,27},
            {E::TipSki,TEXT("Tip grab 360"),94,345,28},
            {E::Truck,TEXT("Truck driver 360"),101,390,29},
            {E::Venom,TEXT("Venom 360"),102,390,30},
            {E::DoubleMute,TEXT("Double mute 360"),111,450,24},
            {E::Cross,TEXT("Cross Rodeo"),110,600,31},
            {E::Roll,TEXT("Roll"),56,100,40},
            {E::Spin,TEXT("360"),82,180,64},
            {E::BackFlip,TEXT("Backflip"),95,250,65},
            {E::FrontFlip,TEXT("Frontflip"),98,270,66},
        };
        if (Rig == ERideRig::Board) return Board;
        if (Rig == ERideRig::Skis) return Skis;
        return Bike;
    }

    inline int32 Find(ERideRig Rig, uint8 Code)
    {
        return List(Rig).IndexOfByPredicate([Code](const FMove& M){ return M.Code==Code; });
    }

    inline FString Keys(uint8 Code, bool Pad)
    {
        if (Code>=64) return FString(Pad ? TEXT("RT ") : TEXT("I ")) +
            (Code==64 ? TEXT("L-R") : Code==65 ? TEXT("UP-DN") : TEXT("DN-UP"));
        const TCHAR* Buttons[] = {TEXT("LB"),TEXT("LT"),TEXT("RB"),TEXT("RT"),TEXT("Y"),TEXT("X")};
        const TCHAR* Keyboard[] = {TEXT("J"),TEXT("K"),TEXT("U"),TEXT("I"),TEXT("F"),TEXT("H")};
        FString Result;
        for (int32 I=0; I<6; ++I)
            if (Code & (1<<I))
            {
                if (!Result.IsEmpty()) Result += TEXT("+");
                Result += Pad ? Buttons[I] : Keyboard[I];
            }
        return Result;
    }

    inline const TCHAR* RigName(ERideRig Rig)
    {
        return Rig == ERideRig::Bike ? TEXT("BIKE") : Rig == ERideRig::Board ? TEXT("SNOWBOARD") : TEXT("SKIS");
    }

    inline double Recovery(int32 Points) { return FMath::Min(.44,.10 + .001 * Points); }
}
