#pragma once

#if WITH_DEV_AUTOMATION_TESTS
#include "HAL/FileManager.h"
#include "Misc/DateTime.h"
#include "Misc/Guid.h"
#include "Misc/Paths.h"

namespace RidgeTestOutput
{
    // Scripted runs read results relative to their isolated -UserDir.
    // Only redirect tests that would otherwise write loose files into the editor's Saved.
    inline const FString& Directory()
    {
        static const FString Path = []() -> FString
        {
            FString Saved = FPaths::ProjectSavedDir();
#if WITH_EDITOR
            FPaths::NormalizeDirectoryName(Saved);
            if (FPaths::IsSamePath(Saved, FPaths::ProjectDir() / TEXT("Saved")))
            {
                const FString Batch = FDateTime::UtcNow().ToString(TEXT("%Y%m%d-%H%M%S-")) + FGuid::NewGuid().ToString();
                const FString Report = Saved / TEXT("Reports/Tests/Editor") / Batch;
                if (!IFileManager::Get().MakeDirectory(*Report, true))
                {
                    UE_LOG(LogTemp, Error, TEXT("Cannot create test report directory %s"), *Report);
                }
                return Report;
            }
#endif
            return Saved;
        }();
        return Path;
    }
}
#endif
