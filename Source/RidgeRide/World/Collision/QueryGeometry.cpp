#include "QueryGeometry.h"

namespace RideQuery
{
    namespace
    {
        // Extrude the target by [-Axis,Axis], then cast a point against its
        // offset by the combined radii. Planes, edge cylinders and vertex
        // spheres cover the entire boundary, including grazing contacts.
        // Work relative to Start and map each feature back to the target.
        struct FCast
        {
            FVector Start,Motion,Axis;
            double Radius,OtherRadius;
            FContact& Result;
            bool Found=false;
            double InitialDistance=UE_DOUBLE_BIG_NUMBER;
            static constexpr double Epsilon=1.e-8; // cm

            void Submit(double T,FVector Target,FVector Delta,FVector Fallback)
            {
                const double Distance=Delta.Size();
                if (Found && (T>Result.Time || (T==Result.Time && (T>0. || Distance>=InitialDistance)))) return;
                if (Distance>Epsilon) Fallback=Delta/Distance;
                else if ((Fallback|Motion)>0.) Fallback=-Fallback;
                Result={T,Fallback,Start+Target+Fallback*OtherRadius};
                InitialDistance=Distance;
                Found=true;
            }

            // Entry into a sphere in the space perpendicular to a feature.
            // Use the perpendicular miss distance to retain precision on
            // long casts with a narrow target, including a radius of zero.
            bool Entry(FVector Offset,FVector Velocity,double& T) const
            {
                T=0.;
                if (Offset.SizeSquared()<=FMath::Square(Radius+Epsilon)) return true;
                const double Speed=Velocity.Size();
                if (Speed<=Epsilon) return false;
                const FVector Direction=Velocity/Speed;
                const double Along=-(Offset|Direction);
                if (Along<0. || Along>Speed+Radius+Epsilon) return false;
                const double MissSquared=(Offset+Direction*Along).SizeSquared();
                if (MissSquared>FMath::Square(Radius+Epsilon)) return false;
                const double Travel=Along-FMath::Sqrt(FMath::Max(0.,Radius*Radius-MissSquared));
                if (Travel>Speed+Epsilon) return false;
                T=FMath::Clamp(Travel/Speed,0.,1.);
                return !Found || T<=Result.Time;
            }

            // On a cap U and V span a triangle. On a side V is the
            // extrusion and collapses to a point on the stationary edge.
            void Face(FVector A,FVector U,FVector V,FVector Shift,bool Side)
            {
                const FVector Cross=U^V;
                const double Area=Cross.Size();
                if (Area==0.) return;
                const FVector N=Cross/Area;
                const FVector Origin=A+Shift;
                const double Height=-(Origin|N), Speed=Motion|N;
                double T=0.;
                if (FMath::Abs(Height)>Radius+Epsilon)
                {
                    if (Height*Speed>=0.) return;
                    const double Travel=FMath::Abs(Height)-Radius;
                    if (Travel>FMath::Abs(Speed)+Epsilon) return;
                    T=FMath::Min(1.,Travel/FMath::Abs(Speed));
                    if (Found && T>Result.Time) return;
                }
                const FVector P=Motion*T-Origin;
                const double S=((P^V)|N)/Area, W=((U^P)|N)/Area;
                if (S<0. || W<0. || (Side ? S>1. || W>1. : S+W>1.)) return;
                Submit(T,A+U*S+(Side ? FVector::ZeroVector : V*W),N*(P|N),N);
            }

            void Cylinder(FVector A,FVector Edge,FVector Shift,bool AlongAxis)
            {
                const double Length=Edge.Size();
                if (Length==0.) return;
                const FVector Direction=Edge/Length, Origin=A+Shift;
                const FVector Velocity=Motion-Direction*(Motion|Direction);
                double T;
                if (!Entry(Direction*(Origin|Direction)-Origin,Velocity,T)) return;
                const FVector P=Motion*T-Origin;
                const double S=P|Direction;
                if (S<0. || S>Length) return;
                const FVector Offset=Direction*S;
                Submit(T,AlongAxis ? A : A+Offset,P-Offset,
                    (-Velocity).GetSafeNormal(1.e-20,FVector::UpVector));
            }

            void Vertex(FVector A,FVector Shift)
            {
                double T;
                if (Entry(-A-Shift,Motion,T))
                    Submit(T,A,Motion*T-A-Shift,(-Motion).GetSafeNormal(1.e-20,FVector::UpVector));
            }

            template<int Count>
            bool Cast(const FVector (&Points)[Count])
            {
                const bool Extended=!Axis.IsZero();
                if constexpr (Count==3)
                {
                    const FVector A=Points[0], U=Points[1]-A, V=Points[2]-A;
                    const FVector N=U^V;
                    // The centre starts inside the prism if the initial
                    // axis pierces the face, even far from every boundary.
                    if (Extended && (N|Axis)!=0.)
                    {
                        const double S=(N|A)/(N|Axis);
                        const FVector Offset=Axis*S-A;
                        const double I=(Offset^V)|N, J=(U^Offset)|N;
                        if (FMath::Abs(S)<=1. && I>=0. && J>=0. && I+J<=N.SizeSquared())
                        {
                            Submit(0.,Axis*S,FVector::ZeroVector,N/N.Size());
                            return true;
                        }
                    }
                    // Reject on the common separating plane before testing
                    // individual edges. An interior sphere/face entry is
                    // already the earliest possible contact with the plane.
                    const double Support=FMath::Abs(Axis|N)+(Radius+Epsilon)*N.Size();
                    const double First=A|N, Last=(A-Motion)|N;
                    if (FMath::Min(First,Last)>Support || FMath::Max(First,Last)<-Support) return false;
                    Face(A,U,V,-Axis,false);
                    if (Found && !Extended) return true;
                    if (Extended) Face(A,U,V,Axis,false);
                }

                constexpr int Edges=Count==3 ? 3 : 1;
                for (int I=0;I<Edges;++I)
                {
                    const FVector A=Points[I], Edge=Points[(I+1)%Count]-A;
                    if (Extended) Face(A,Edge,Axis*2.,-Axis,true);
                    Cylinder(A,Edge,-Axis,false);
                    if (Extended) Cylinder(A,Edge,Axis,false);
                }
                for (const FVector& A : Points)
                {
                    if (Extended) Cylinder(A,Axis*2.,-Axis,true);
                    Vertex(A,-Axis);
                    if (Extended) Vertex(A,Axis);
                }
                return Found;
            }
        };
    }

    bool Triangle(FVector Start,FVector End,FVector Axis,double Radius,
        FVector A,FVector B,FVector C,FContact& Out)
    {
        const FVector Points[]={A-Start,B-Start,C-Start};
        if (!FCast{Start,End-Start,Axis,Radius,0.,Out}.Cast(Points)) return false;
        // A zero-radius ray hitting a shared edge has no radial direction.
        // Keep the face normal even if roundoff selected the edge cylinder.
        if (Radius==0. && Axis.IsZero())
        {
            const FVector N=(B-A)^(C-A);
            const double Dot=N|(End-Start);
            if (Dot!=0.) Out.Normal=(Dot>0. ? -N : N)/N.Size();
        }
        return true;
    }

    bool Capsule(FVector Start,FVector End,FVector Axis,double Radius,
        FVector A,FVector B,double OtherRadius,FContact& Out)
    {
        const FVector Points[]={A-Start,B-Start};
        return FCast{Start,End-Start,Axis,Radius+OtherRadius,OtherRadius,Out}.Cast(Points);
    }
}
