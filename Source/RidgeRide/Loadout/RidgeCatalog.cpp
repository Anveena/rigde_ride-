#include "RidgeCatalog.h"
#include "Dom/JsonObject.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#if PLATFORM_WINDOWS
#include "Windows/WindowsHWrapper.h"
#pragma comment(lib, "bcrypt.lib")
#endif

THIRD_PARTY_INCLUDES_START
#if PLATFORM_MAC
#include <CommonCrypto/CommonDigest.h>
#elif PLATFORM_WINDOWS
#include <bcrypt.h>
#endif
#pragma push_macro("check")
#pragma push_macro("verify")
#undef check
#undef verify
#include "Loadout/catalog.pb.cc"
#pragma pop_macro("verify")
#pragma pop_macro("check")
THIRD_PARTY_INCLUDES_END

namespace RidgeCatalog
{
    namespace Wire = ridge::loadout;

    struct FStrategy
    {
        const char* Kind;
        const char* Contact;
        const char* Motion;
        const TCHAR* Folder;
    };
    constexpr FStrategy Strategies[] = {
        {"Rider", "Body", "Rider", TEXT("Characters/")},
        {"Bike", "Wheels", "Cycle", TEXT("Vehicles/Bikes/")},
        {"Board", "SingleEdge", "Board", TEXT("Vehicles/Snowboards/")},
        {"Skis", "TwinEdges", "Skis", TEXT("Vehicles/Skis/")}
    };

    struct FLocation
    {
        ERidgeKind Kind;
        int32 Offset;
    };
    struct FDirectory
    {
        TArray<FRidgeItem> Groups[4];
        int32 Defaults[4] = {INDEX_NONE, INDEX_NONE, INDEX_NONE, INDEX_NONE};
        TMap<FString, FLocation> Lookup;
        FString Equipment;
    };

    static FString Digest(const std::string& Bytes)
    {
        uint8 Result[32]{};
#if PLATFORM_MAC
        if (!CC_SHA256(Bytes.data(), static_cast<CC_LONG>(Bytes.size()), Result)) return {};
#elif PLATFORM_WINDOWS
        if (BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0,
            reinterpret_cast<PUCHAR>(const_cast<char*>(Bytes.data())), uint32(Bytes.size()), Result, sizeof(Result)) != 0)
            return {};
#else
#error RidgeRide requires a platform SHA-256 implementation
#endif
        return BytesToHex(Result, sizeof(Result)).ToLower();
    }

    static bool Manifest(const std::string& Bytes, const Wire::Catalog& C)
    {
        FString Text, FileHash, Appearance, Equipment;
        TSharedPtr<FJsonObject> Info;
        const TSharedPtr<FJsonObject>* Files = nullptr;
        const TSharedPtr<FJsonObject>* Versions = nullptr;
        double Protocol = 0, Rules = 0;
        const FString Path = FPaths::RootDir()/TEXT("BuildInfo.json");
        return IFileManager::Get().FileSize(*Path) <= 4*1024*1024 && FFileHelper::LoadFileToString(Text, *Path) &&
            FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Info) && Info &&
            Info->TryGetObjectField(TEXT("Files"), Files) && Files && *Files &&
            (*Files)->TryGetStringField(TEXT("RidgeRide/Loadouts.pb"), FileHash) &&
            FileHash.Len() == 64 && FileHash.Equals(Digest(Bytes), ESearchCase::IgnoreCase) &&
            Info->TryGetObjectField(TEXT("Versions"), Versions) && Versions && *Versions &&
            (*Versions)->TryGetNumberField(TEXT("protocol"), Protocol) && Protocol == C.protocol() &&
            (*Versions)->TryGetNumberField(TEXT("rules"), Rules) && Rules == C.rules() &&
            (*Versions)->TryGetStringField(TEXT("equipment"), Equipment) && Equipment == UTF8_TO_TCHAR(C.equipment().c_str()) &&
            (*Versions)->TryGetStringField(TEXT("appearance"), Appearance) && Appearance == UTF8_TO_TCHAR(C.appearance().c_str());
    }

    static bool Identifier(const std::string& Id)
    {
        if (Id.empty() || Id.size() > 64 || !FChar::IsAlpha(TCHAR(uint8(Id.front())))) return false;
        for (unsigned char Ch : Id)
            if (Ch > 127 || (!FChar::IsAlnum(TCHAR(Ch)) && Ch != '_' && Ch != '-')) return false;
        return true;
    }

    static bool Define(const Wire::Definition& D, FRidgeItem& Item)
    {
        int32 K = 0;
        while (K < UE_ARRAY_COUNT(Strategies) && Strategies[K].Kind != D.kind()) ++K;
        if (K == UE_ARRAY_COUNT(Strategies)) return false;
        Item.Kind = ERidgeKind(K);
        Item.Id = UTF8_TO_TCHAR(D.id().c_str());
        const bool Rider = Item.Kind == ERidgeKind::Rider;
        const bool Bike = Item.Kind == ERidgeKind::Bike;
        if (D.has_rider() != Rider || ((Rider || Bike) ? D.is_default() && !D.shipping() : D.shipping())) return false;
        Item.bDisplayOnly = D.display_only();
        if (Item.bDisplayOnly)
            return Bike && !D.is_default() && D.contact().empty() && D.motion().empty() &&
                D.anchors().empty() && D.actions().empty();
        // Only validated implementations can reach the shared rig dispatch.
        if (D.contact() != Strategies[K].Contact || D.motion() != Strategies[K].Motion ||
            D.anchors() != D.kind()+"Proxy" || D.actions() != D.kind()+"Actions") return false;
        Item.Contact = UTF8_TO_TCHAR(D.contact().c_str());
        Item.Motion = UTF8_TO_TCHAR(D.motion().c_str());
        Item.Anchors = UTF8_TO_TCHAR(D.anchors().c_str());
        Item.Actions = UTF8_TO_TCHAR(D.actions().c_str());
        if (Rider)
        {
            const auto& P = D.rider();
            if (!(P.coast_rate() >= .05 && P.coast_rate() <= .25) ||
                !P.has_attack() || P.attack() > 300 || !P.has_defense() || P.defense() > 300 ||
                (P.signature() != "Standard" && P.signature() != "Alternate")) return false;
            Item.CoastRate = P.coast_rate();
            Item.bSpecial = P.signature() == "Alternate";
            Item.Attack = P.attack();
            Item.Defense = P.defense();
        }
        return true;
    }

    static bool Asset(const FString& Ref, const TCHAR* Folder, bool Installed)
    {
        FString Package, Name;
        if (Ref.Len() > 255 || !Ref.Split(TEXT("."), &Package, &Name) ||
            !Package.StartsWith(FString(TEXT("/Game/RidgeRide/"))+Folder, ESearchCase::CaseSensitive) ||
            !Package.EndsWith(TEXT("/")+Name, ESearchCase::CaseSensitive) || Name.IsEmpty() ||
            Package.Contains(TEXT("//"))) return false;
        for (TCHAR Ch : Package)
            if (Ch > 127 || (!FChar::IsAlnum(Ch) && Ch != '_' && Ch != '/')) return false;
        return !Installed || FPackageName::DoesPackageExist(Package);
    }

    static bool Display(const Wire::Display& V, FRidgeItem& Item, bool Default, bool Installed)
    {
        if (V.name().size() > 128 || V.size().size() > 48 || !V.has_card_slot() || V.card_slot() >= 69 ||
            V.values_size() != 6 || V.score() > 100 || (V.score() == 0) != Item.bDisplayOnly) return false;
        Item.CardSlot = V.card_slot();
        Item.Score = V.score();
        for (int32 I = 0; I < 6; ++I)
        {
            if (!(FMath::Abs(V.values(I)) <= 1000.)) return false;
            Item.Values[I] = V.values(I);
        }
        Item.Name = UTF8_TO_TCHAR(V.name().c_str());
        Item.Size = UTF8_TO_TCHAR(V.size().c_str());
        Item.Mesh = UTF8_TO_TCHAR(V.mesh().c_str());
        Item.Atlas = UTF8_TO_TCHAR(V.atlas().c_str());
        Item.Idle = UTF8_TO_TCHAR(V.idle().c_str());
        Item.IdleAccent = UTF8_TO_TCHAR(V.idle_accent().c_str());
        for (const auto* Field : {&V.name(), &V.size(), &V.mesh(), &V.atlas(), &V.idle(), &V.idle_accent()})
            for (unsigned char Ch : *Field) if (Ch < 32 || Ch == 127) return false;
        const bool Bike = Item.Kind == ERidgeKind::Bike;
        const bool Skis = Item.Kind == ERidgeKind::Skis;
        const bool Snow = Skis || Item.Kind == ERidgeKind::Board;
        const bool Rider = Item.Kind == ERidgeKind::Rider;
        const TCHAR* Folder = Strategies[int32(Item.Kind)].Folder;
        if (Item.Name.TrimStartAndEnd().IsEmpty() || Item.Size.TrimStartAndEnd().IsEmpty() == Bike ||
            !Asset(Item.Mesh, Folder, Installed) || ((Rider || (Bike && Default)) && Item.Atlas.IsEmpty()) ||
            (!Item.Atlas.IsEmpty() && !Asset(Item.Atlas, TEXT("UI/Selection/"), Installed))) return false;
        if (Rider)
        {
            if (!Asset(Item.Idle, Folder, Installed) || !Asset(Item.IdleAccent, Folder, Installed) ||
                Item.Mesh == Item.Idle || Item.Mesh == Item.IdleAccent || Item.Idle == Item.IdleAccent ||
                FPaths::GetPath(Item.Mesh) != FPaths::GetPath(Item.Idle) ||
                FPaths::GetPath(Item.Mesh) != FPaths::GetPath(Item.IdleAccent)) return false;
        }
        else if (!Item.Idle.IsEmpty() || !Item.IdleAccent.IsEmpty()) return false;
        Item.WheelbaseMm = V.wheelbase_mm();
        Item.LengthMm = V.length_mm();
        Item.SaddleY = V.saddle_y();
        Item.SaddleZ = V.saddle_z();
        Item.BootCenter = V.boot_center();
        Item.BootSole = V.boot_sole();
        return (Bike && !Item.bDisplayOnly ? Item.WheelbaseMm > 0 && Item.WheelbaseMm <= 3000 &&
                    FMath::Abs(Item.SaddleY) <= 200 && Item.SaddleZ > 0 && Item.SaddleZ <= 200 :
                    !Item.WheelbaseMm && !Item.SaddleY && !Item.SaddleZ) &&
            (Snow ? Item.LengthMm > 0 && Item.LengthMm <= 3000 : !Item.LengthMm) &&
            (Skis ? FMath::Abs(Item.BootCenter) <= 200 && Item.BootSole > 0 && Item.BootSole <= 100 :
                    !Item.BootCenter && !Item.BootSole);
    }

    static bool Read(FDirectory& Dir, FString& Reason)
    {
        const bool Cooked = FPlatformProperties::RequiresCookedData();
        const FString File = FPaths::ProjectDir() / (Cooked ? TEXT("Loadouts.pb") : TEXT("Saved/Maps/UnifiedPB/Loadouts.pb"));
        Reason = TEXT("missing or invalid Loadouts.pb");
        TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*File));
        if (!Reader || Reader->TotalSize() <= 0 || Reader->TotalSize() > 4*1024*1024) return false;
        std::string Bytes(size_t(Reader->TotalSize()), '\0');
        Reader->Serialize(Bytes.data(), Bytes.size());
        Wire::Catalog C;
        if (Reader->IsError() || !C.ParseFromString(Bytes)) return false;
        C.DiscardUnknownFields();
        Reason = TEXT("loadout protocol or rules");
        if (C.protocol() != 1 || C.rules() != 1 || C.SerializeAsString() != Bytes ||
            C.definitions().items_size() > 4096 || C.definitions().redirects_size() > 4096 ||
            C.presentation().items_size() != C.definitions().items_size()) return false;

        TMap<FString, const Wire::Definition*> Definitions;
        TSet<FString> Seen, Canonical;
        std::string Last;
        for (const auto& D : C.definitions().items())
        {
            Reason = TEXT("loadout duplicate, unsorted or invalid ID");
            if (!Identifier(D.id()) || D.id() <= Last) return false;
            Last = D.id();
            const FString Key = UTF8_TO_TCHAR(D.id().c_str());
            if (Seen.Contains(Key.ToLower())) return false;
            Seen.Add(Key.ToLower());
            Canonical.Add(Key);
            Definitions.Add(Key, &D);
        }
        Reason = TEXT("loadout missing cards");
        if (!FPackageName::DoesPackageExist(TEXT("/Game/RidgeRide/UI/Selection/Turntables/T_LoadoutCards"))) return false;
        bool Defaults[4]{};
        for (const auto& V : C.presentation().items())
        {
            Reason = TEXT("loadout invalid display reference");
            if (!Identifier(V.id())) return false;
            const FString Key = UTF8_TO_TCHAR(V.id().c_str());
            const Wire::Definition* D = nullptr;
            if (!Definitions.RemoveAndCopyValue(Key, D)) return false;
            FRidgeItem Item;
            Reason = TEXT("loadout missing or incompatible capabilities: ")+Key;
            if (!Define(*D, Item)) return false;
            const int32 Group = int32(Item.Kind);
            Reason = TEXT("loadout duplicate default: ")+Key;
            if (D->is_default() && Defaults[Group]) return false;
            Defaults[Group] |= D->is_default();
            const bool Installed = !UE_BUILD_SHIPPING || D->shipping();
            Reason = TEXT("loadout invalid presentation or missing resource: ")+Key;
            if (!Display(V, Item, D->is_default(), Installed)) return false;
            if (!Installed) continue;
            const int32 Offset = Dir.Groups[Group].Num();
            if (D->is_default()) Dir.Defaults[Group] = Offset;
            Dir.Lookup.Add(Key, {Item.Kind, Offset});
            Dir.Groups[Group].Add(MoveTemp(Item));
        }
        Reason = TEXT("loadout missing default");
        for (bool Found : Defaults) if (!Found) return false;
        for (const auto& R : C.definitions().redirects())
        {
            Reason = TEXT("loadout invalid redirect");
            if (!Identifier(R.old_id()) || !Identifier(R.target())) return false;
            const FString Old = UTF8_TO_TCHAR(R.old_id().c_str());
            const FString Target = UTF8_TO_TCHAR(R.target().c_str());
            if (Seen.Contains(Old.ToLower()) || !Canonical.Contains(Target)) return false;
            Seen.Add(Old.ToLower());
            if (const FLocation* Location = Dir.Lookup.Find(Target))
            {
                const FLocation Copy = *Location;
                Dir.Lookup.Add(Old, Copy);
            }
        }
        Reason = TEXT("loadout content version mismatch");
        Dir.Equipment = Digest(C.definitions().SerializeAsString());
        const FString Appearance = Digest(C.presentation().SerializeAsString());
        if (C.equipment().size() != 64 || C.appearance().size() != 64 ||
            Dir.Equipment != UTF8_TO_TCHAR(C.equipment().c_str()) ||
            Appearance != UTF8_TO_TCHAR(C.appearance().c_str())) return false;
        Reason = TEXT("loadout BuildInfo.json missing or mismatched");
        if (Cooked && !Manifest(Bytes, C)) return false;
        UE_LOG(LogTemp, Display, TEXT("RidgeCatalog protocol=%u rules=%u equipment=%s appearance=%s items=%d/%d/%d/%d"),
            C.protocol(), C.rules(), *Dir.Equipment, *Appearance, Dir.Groups[0].Num(), Dir.Groups[1].Num(),
            Dir.Groups[2].Num(), Dir.Groups[3].Num());
        return true;
    }

    static const FDirectory& Directory(FString* Error = nullptr)
    {
        // Function-local initialization publishes the complete table once, never a partial candidate.
        static FString Failure;
        static const FDirectory Data = []()
        {
            FDirectory Candidate;
            FString Reason;
            if (Read(Candidate, Reason)) return Candidate;
            Failure = MoveTemp(Reason);
            return FDirectory{};
        }();
        if (Error && !Failure.IsEmpty()) *Error = Failure;
        return Data;
    }

    bool Load(FString& Error) { return !Directory(&Error).Equipment.IsEmpty(); }
    const FString& EquipmentVersion() { return Directory().Equipment; }
    int32 Count(ERidgeKind Kind) { return Directory().Groups[int32(Kind)].Num(); }
    int32 DefaultIndex(ERidgeKind Kind) { return Directory().Defaults[int32(Kind)]; }
    int32 Index(const FRidgeItem& Item) { return Directory().Lookup.FindChecked(Item.Id).Offset; }
    const FRidgeItem& At(ERidgeKind Kind, int32 Offset) { return Directory().Groups[int32(Kind)][Offset]; }

    const FRidgeItem* Find(const FString& Id)
    {
        const FLocation* Location = Directory().Lookup.Find(Id);
        return Location ? &At(Location->Kind, Location->Offset) : nullptr;
    }
}
