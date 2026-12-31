#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "HttpModule.h"
#include "Interfaces/IHttpRequest.h"
#include "Interfaces/IHttpResponse.h"
#include "HAL/FileManager.h"
#include "Misc/CoreDelegates.h"
#include "Misc/FileHelper.h"
#include "Misc/Guid.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonWriter.h"
#include "Policies/CondensedJsonPrintPolicy.h"
#include "Serialization/JsonSerializer.h"
#include "ShaderPipelineCache.h"
#include "StudioTelemetrySubsystem.generated.h"

// WHY(invariant): `telemetry_envelope.schema.json` sets additionalProperties false, so PSO counts live inside the perf.frame.window payload.
// WHY(perf): Unreal background-entry spooling must finish inside the < 1 s console PLM suspend budget.
UCLASS()
class UStudioTelemetrySubsystem : public UGameInstanceSubsystem
{
    GENERATED_BODY()

public:
    enum class EConsentMode : uint8 {
        OptedOut = 0,
        StrictlyNecessaryOnly = 1,
        ConsentedAnalytics = 2
    };

    virtual void Initialize(FSubsystemCollectionBase& Collection) override {
        Super::Initialize(Collection);
        PendingLines.Reserve(256);
        PlatformName = DetectPlatformName();
        RotateSessionOnBootOrWake();
        TWeakObjectPtr<UStudioTelemetrySubsystem> WeakBg(this);
        BgHandle = FCoreDelegates::ApplicationWillEnterBackgroundDelegate.AddLambda([WeakBg]() {
            if (WeakBg.IsValid()) {
                WeakBg->FlushSpoolSync();
            }
        });
        TWeakObjectPtr<UStudioTelemetrySubsystem> WeakWake(this);
        WakeHandle = FCoreDelegates::ApplicationHasReactivatedDelegate.AddLambda([WeakWake]() {
            if (!WeakWake.IsValid()) return;
            UStudioTelemetrySubsystem* Self = WeakWake.Get();
            // WHY(platform): Xbox Quick Resume and OS wake invalidate the JWT and monotonic clock, so both rotate before resuming.
            Self->BearerToken.Reset();
            Self->RotateSessionOnBootOrWake();
            Self->EmitEvent(TEXT("session.resume"), TEXT("{\"reason\":\"quick_resume_or_os_wake\"}"), 0, true);
            if (Self->ConsentMode != EConsentMode::OptedOut && !Self->CollectorBaseUrl.IsEmpty()) {
                Self->RequestSessionAsync(Self->CollectorBaseUrl);
            }
        });
    }

    virtual void Deinitialize() override {
        FlushSpoolSync();
        FCoreDelegates::ApplicationWillEnterBackgroundDelegate.Remove(BgHandle);
        FCoreDelegates::ApplicationHasReactivatedDelegate.Remove(WakeHandle);
        Super::Deinitialize();
    }

    void Configure(const FString& InCollectorUrl, const FString& InBuildSha, const FString& InRulesetRev = TEXT("0.1.0")) {
        CollectorBaseUrl = InCollectorUrl;
        CollectorBaseUrl.RemoveFromEnd(TEXT("/"));
        BuildSha = InBuildSha;
        RulesetRev = InRulesetRev;
    }

    void SetConsent(EConsentMode NewMode, const FString& InBearerToken = FString()) {
        if (NewMode == EConsentMode::StrictlyNecessaryOnly && ConsentMode == EConsentMode::ConsentedAnalytics) {
            ++Downgrade;
            PendingLines.RemoveAll([](const FString& Line) { return !Necessary(Line); });
        }
        ConsentMode = NewMode;
        BearerToken = InBearerToken;
        if (ConsentMode == EConsentMode::OptedOut) {
            PendingLines.Reset();
            ++Revocation;
            BearerToken.Reset();
            return;
        }
        if (BearerToken.IsEmpty() && !CollectorBaseUrl.IsEmpty()) {
            RequestSessionAsync(CollectorBaseUrl);
        }
    }

    void RequestSessionAsync(const FString& InCollectorUrl) {
        if (ConsentMode == EConsentMode::OptedOut || bSessionRequestInFlight || InCollectorUrl.IsEmpty()) return;
        CollectorBaseUrl = InCollectorUrl;
        CollectorBaseUrl.RemoveFromEnd(TEXT("/"));
        bSessionRequestInFlight = true;
        TSharedRef<IHttpRequest, ESPMode::ThreadSafe> Req = FHttpModule::Get().CreateRequest();
        Req->SetURL(CollectorBaseUrl + TEXT("/v1/telemetry/session"));
        Req->SetVerb(TEXT("POST"));
        Req->SetHeader(TEXT("Content-Type"), TEXT("application/json"));
        Req->SetContentAsString(FString::Printf(
            TEXT("{\"build_sha\":\"%s\",\"platform\":\"%s\"}"),
            *EscapeJson(BuildSha), *EscapeJson(PlatformName)));
        TWeakObjectPtr<UStudioTelemetrySubsystem> WeakThis(this);
        Req->OnProcessRequestComplete().BindLambda([WeakThis, Generation = Revocation](FHttpRequestPtr, FHttpResponsePtr Resp, bool bOk) {
            if (!WeakThis.IsValid()) return;
            UStudioTelemetrySubsystem* Self = WeakThis.Get();
            Self->bSessionRequestInFlight = false;
            if (Generation != Self->Revocation || Self->ConsentMode == EConsentMode::OptedOut) return;
            if (!bOk || !Resp.IsValid() || Resp->GetResponseCode() < 200 || Resp->GetResponseCode() >= 300) return;
            TSharedPtr<FJsonObject> JsonObj;
            TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Resp->GetContentAsString());
            if (FJsonSerializer::Deserialize(Reader, JsonObj) && JsonObj.IsValid()) {
                FString NewToken, NewSid, NewHash;
                if (JsonObj->TryGetStringField(TEXT("token"), NewToken) && !NewToken.IsEmpty()) {
                    Self->BearerToken = NewToken;
                }
                if (JsonObj->TryGetStringField(TEXT("session_id"), NewSid) && !NewSid.IsEmpty()) {
                    Self->SessionId = NewSid;
                }
                if (JsonObj->TryGetStringField(TEXT("player_hash"), NewHash) && !NewHash.IsEmpty()) {
                    Self->PlayerHash = NewHash;
                }
                Self->DrainNextSpoolAsync();
            }
        });
        Req->ProcessRequest();
    }

    void EmitEvent(const FString& EventName, const FString& PayloadJsonObject, int32 Priority = 1, bool bStrictlyNecessary = false) {
        if (ConsentMode == EConsentMode::OptedOut) return;
        if (ConsentMode == EConsentMode::StrictlyNecessaryOnly && !bStrictlyNecessary) return;
        if (PendingLines.Num() >= 2048 || (PendingLines.Num() >= 1638 && Priority >= 2)) {
            ++DroppedEventsTotal;
            return;
        }
        const int64 MonoMs = FMath::Max<int64>(0, static_cast<int64>((FPlatformTime::Seconds() - SessionAnchorSeconds) * 1000.0));
        static const int64 UnixEpochTicks = FDateTime(1970, 1, 1).GetTicks();
        const int64 ClientTsMs = (FDateTime::UtcNow().GetTicks() - UnixEpochTicks) / ETimespan::TicksPerMillisecond;
        const FString ConsentStr = bStrictlyNecessary ? TEXT("strictly_necessary") : TEXT("consented_analytics");
        FString SafePayload;
        if (!CompactObject(PayloadJsonObject, SafePayload)) {
            ++DroppedEventsTotal;
            return;
        }
        PendingLines.Add(FString::Printf(
            TEXT("{\"schema_version\":\"1.0.0\",\"event_id\":\"%s\",\"event_name\":\"%s\","
                 "\"session_id\":\"%s\",\"player_hash\":\"%s\",\"event_seq\":%d,"
                 "\"session_mono_ms\":%lld,\"client_ts_ms\":%lld,"
                 "\"build_sha\":\"%s\",\"platform\":\"%s\",\"engine\":\"unreal5\","
                 "\"ruleset_rev\":\"%s\",\"consent_tier\":\"%s\",\"source_trust\":\"c2s_unattested\","
                 "\"priority\":%d,\"client_dropped_events_total\":%d,\"payload\":%s}"),
            *FGuid::NewGuid().ToString(EGuidFormats::DigitsWithHyphensLower),
            *EscapeJson(EventName), *SessionId, *PlayerHash, EventSeq++,
            MonoMs, ClientTsMs, *EscapeJson(BuildSha), *PlatformName, *EscapeJson(RulesetRev), *ConsentStr,
            FMath::Clamp(Priority, 0, 2), DroppedEventsTotal, *SafePayload));
        if (Utf8Bytes(PendingLines.Last()) + 48 > MaxRawBytes) {
            PendingLines.Pop();
            ++DroppedEventsTotal;
        }
    }

    void EmitFrameWindow(float WindowSec, int32 FrameCount, float P50Ms, float P95Ms, float P99Ms, int32 HitchGt33Ms) {
        const uint32 PsoPending = FShaderPipelineCache::NumPrecompilesRemaining();
        const FString Payload = FString::Printf(
            TEXT("{\"window_s\":%.2f,\"frame_count\":%d,\"p50_ms\":%.2f,\"p95_ms\":%.2f,"
                 "\"p99_ms\":%.2f,\"hitch_gt_33ms\":%d,\"pso_pending\":%u}"),
            WindowSec, FrameCount, P50Ms, P95Ms, P99Ms, HitchGt33Ms, PsoPending);
        EmitEvent(TEXT("perf.frame.window"), Payload, 2, false);
    }

    void FlushAsync(const FString& InCollectorUrl) {
        if (ConsentMode == EConsentMode::OptedOut || bBatchInFlight) return;
        if (!InCollectorUrl.IsEmpty()) {
            CollectorBaseUrl = InCollectorUrl;
            CollectorBaseUrl.RemoveFromEnd(TEXT("/"));
        }
        if (CollectorBaseUrl.IsEmpty()) return;
        if (BearerToken.IsEmpty()) return RequestSessionAsync(CollectorBaseUrl);
        if (PendingLines.Num() == 0) return DrainNextSpoolAsync();
        bBatchInFlight = true;
        const int64 BatchMonoMs = FMath::Max<int64>(0, static_cast<int64>((FPlatformTime::Seconds() - SessionAnchorSeconds) * 1000.0));
        FString BatchBody;
        const FString Metadata = FString::Printf(TEXT(",\"batch_sent_mono_ms\":%lld}\n"), BatchMonoMs);
        const int32 Count = Prefix(PendingLines, Metadata, BatchBody);
        TArray<FString> Removed;
        Removed.Append(PendingLines.GetData(), Count);
        PendingLines.RemoveAt(0, Count);
        auto Req = CreateUploadRequest();
        Req->SetContentAsString(BatchBody);
        TWeakObjectPtr<UStudioTelemetrySubsystem> WeakThis(this);
        Req->OnProcessRequestComplete().BindLambda([WeakThis, BatchBody, Removed, Generation = Revocation, Tier = Downgrade](FHttpRequestPtr, FHttpResponsePtr Resp, bool bOk) {
            if (!WeakThis.IsValid()) return;
            UStudioTelemetrySubsystem* Self = WeakThis.Get();
            Self->bBatchInFlight = false;
            if (Generation != Self->Revocation || Self->ConsentMode == EConsentMode::OptedOut) return;
            const int32 Code = (bOk && Resp.IsValid()) ? Resp->GetResponseCode() : 0;
            if (Code >= 200 && Code < 300) {
                Self->DrainNextSpoolAsync();
                return;
            }
            if (Code == 400 || Code == 413 || Code == 422) return;
            Self->Retry(BatchBody, Removed, Tier);
            if (Code == 401) {
                Self->BearerToken.Reset();
                Self->RequestSessionAsync(Self->CollectorBaseUrl);
            }
        });
        if (!Req->ProcessRequest() && bBatchInFlight) {
            bBatchInFlight = false;
            Retry(BatchBody, Removed, Downgrade);
        }
    }

    void DrainNextSpoolAsync() {
        if (ConsentMode == EConsentMode::OptedOut || bBatchInFlight || BearerToken.IsEmpty() || CollectorBaseUrl.IsEmpty()) return;
        const FString SpoolDir = GetSpoolDir();
        TArray<FString> Files;
        IFileManager::Get().FindFiles(Files, *(SpoolDir / TEXT("seg_*.jsonl")), true, false);
        if (Files.Num() == 0) return;
        Files.Sort();
        const FString SegPath = SpoolDir / Files[0];
        FString Content;
        if (!FFileHelper::LoadFileToString(Content, *SegPath)) return;
        TArray<FString> Lines;
        Content.ParseIntoArrayLines(Lines, true);
        Lines.RemoveAll([this](const FString& Line) {
            if (ConsentMode == EConsentMode::StrictlyNecessaryOnly && !Necessary(Line)) return true;
            if (Utf8Bytes(Line) + 1 <= MaxRawBytes) return false;
            ++DroppedEventsTotal;
            return true;
        });
        if (Lines.Num() == 0) {
            IFileManager::Get().Delete(*SegPath, false, true);
            return;
        }
        FString SpoolBody;
        const int32 Count = Prefix(Lines, FString(), SpoolBody);
        FString Tail;
        for (int32 i = Count; i < Lines.Num(); ++i) Tail += Lines[i] + TEXT("\n");
        bBatchInFlight = true;
        auto Req = CreateUploadRequest();
        Req->SetContentAsString(SpoolBody);
        TWeakObjectPtr<UStudioTelemetrySubsystem> WeakThis(this);
        Req->OnProcessRequestComplete().BindLambda([WeakThis, SegPath, Tail, Generation = Revocation](FHttpRequestPtr, FHttpResponsePtr Resp, bool bOk) {
            if (!WeakThis.IsValid()) return;
            UStudioTelemetrySubsystem* Self = WeakThis.Get();
            Self->bBatchInFlight = false;
            if (Generation != Self->Revocation || Self->ConsentMode == EConsentMode::OptedOut) return;
            const int32 Code = (bOk && Resp.IsValid()) ? Resp->GetResponseCode() : 0;
            if ((Code >= 200 && Code < 300) || Code == 400 || Code == 413 || Code == 422) {
                if (Tail.IsEmpty()) IFileManager::Get().Delete(*SegPath, false, true);
                else Publish(SegPath, Tail, true);
            } else if (Code == 401 && Self->ConsentMode != EConsentMode::OptedOut) {
                Self->BearerToken.Reset();
                Self->RequestSessionAsync(Self->CollectorBaseUrl);
            }
        });
        if (!Req->ProcessRequest()) bBatchInFlight = false;
    }

    void FlushSpoolSync() {
        if (ConsentMode == EConsentMode::OptedOut) return;
        while (PendingLines.Num() > 0) {
            FString SpoolBody;
            const int32 Count = Prefix(PendingLines, TEXT(",\"persisted_session_flag\":true}\n"), SpoolBody);
            if (!WriteSpoolString(SpoolBody)) return;
            PendingLines.RemoveAt(0, Count);
        }
    }

private:
    static constexpr int32 MaxSpoolSegments = 8;
    static constexpr int32 MaxRawBytes = 524288;

    TSharedRef<IHttpRequest, ESPMode::ThreadSafe> CreateUploadRequest() const {
        TSharedRef<IHttpRequest, ESPMode::ThreadSafe> Req = FHttpModule::Get().CreateRequest();
        Req->SetURL(CollectorBaseUrl + TEXT("/v1/telemetry/batch"));
        Req->SetVerb(TEXT("POST"));
        Req->SetHeader(TEXT("Authorization"), TEXT("Bearer ") + BearerToken);
        Req->SetHeader(TEXT("Content-Type"), TEXT("application/x-ndjson"));
        return Req;
    }

    static int32 Utf8Bytes(const FString& Text) { return FTCHARToUTF8(*Text).Length(); }

    static bool CompactObject(const FString& Text, FString& Out) {
        if (Text.IsEmpty()) { Out = TEXT("{}"); return true; }
        TSharedPtr<FJsonObject> Obj;
        auto Reader = TJsonReaderFactory<>::Create(Text);
        if (!FJsonSerializer::Deserialize(Reader, Obj) || !Obj.IsValid()) return false;
        auto Writer = TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&Out);
        return FJsonSerializer::Serialize(Obj.ToSharedRef(), Writer);
    }

    static bool Necessary(const FString& Line) {
        TSharedPtr<FJsonObject> Obj;
        auto Reader = TJsonReaderFactory<>::Create(Line);
        FString Tier;
        return FJsonSerializer::Deserialize(Reader, Obj) && Obj.IsValid()
            && Obj->TryGetStringField(TEXT("consent_tier"), Tier) && Tier == TEXT("strictly_necessary");
    }

    static int32 Prefix(const TArray<FString>& Lines, const FString& Metadata, FString& Out) {
        int32 Bytes = 0;
        int32 Count = 0;
        for (const FString& Line : Lines) {
            const FString Row = Metadata.IsEmpty() ? Line + TEXT("\n") : Line.LeftChop(1) + Metadata;
            Bytes += Utf8Bytes(Row);
            if (Bytes > MaxRawBytes) break;
            Out += Row;
            ++Count;
        }
        return Count;
    }

    void Retry(const FString& Body, const TArray<FString>& Removed, uint64 Tier) {
        if (ConsentMode == EConsentMode::OptedOut) return;
        if (Tier == Downgrade && WriteSpoolString(Body)) return;
        int32 At = 0;
        for (const FString& Line : Removed) {
            if (Tier != Downgrade && !Necessary(Line)) continue;
            if (PendingLines.Num() < 2048) PendingLines.Insert(Line, At++);
            else ++DroppedEventsTotal;
        }
    }

    static FString GetSpoolDir() {
        return FPaths::ProjectSavedDir() / TEXT("TelemetrySpool");
    }

    static FString EscapeJson(const FString& Input) {
        FString Out;
        Out.Reserve(Input.Len() + 8);
        for (TCHAR Ch : Input) {
            switch (Ch) {
            case TEXT('\\'): Out += TEXT("\\\\"); break;
            case TEXT('"'):  Out += TEXT("\\\""); break;
            case TEXT('\n'): Out += TEXT("\\n"); break;
            case TEXT('\r'): Out += TEXT("\\r"); break;
            case TEXT('\t'): Out += TEXT("\\t"); break;
            default: Out.AppendChar(Ch); break;
            }
        }
        return Out;
    }

    static bool Publish(const FString& Path, const FString& Payload, bool bReplace) {
        const FString Temp = Path + TEXT(".") + FGuid::NewGuid().ToString(EGuidFormats::DigitsLower) + TEXT(".tmp");
        auto& Files = IFileManager::Get();
        if (FFileHelper::SaveStringToFile(Payload, *Temp, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
            && Files.FileSize(*Temp) == Utf8Bytes(Payload) && Files.Move(*Path, *Temp, bReplace)) return true;
        Files.Delete(*Temp, false, true);
        return false;
    }

    bool WriteSpoolString(const FString& Payload) {
        if (ConsentMode == EConsentMode::OptedOut || Payload.IsEmpty() || Utf8Bytes(Payload) > MaxRawBytes) return false;
        const FString SpoolDir = GetSpoolDir();
        IFileManager::Get().MakeDirectory(*SpoolDir, true);
        TArray<FString> Existing;
        IFileManager::Get().FindFiles(Existing, *(SpoolDir / TEXT("seg_*.jsonl")), true, false);
        const FString SegPath = SpoolDir / FString::Printf(
            TEXT("seg_%lld_%s.jsonl"),
            FDateTime::UtcNow().ToUnixTimestamp(),
            *FGuid::NewGuid().ToString(EGuidFormats::DigitsLower));
        if (!Publish(SegPath, Payload, false)) return false;
        Existing.Sort();
        for (int32 i = 0; i <= Existing.Num() - MaxSpoolSegments; ++i) {
            IFileManager::Get().Delete(*(SpoolDir / Existing[i]), false, true);
        }
        return true;
    }

    static FString DetectPlatformName() {
#if defined(PLATFORM_PS5) && PLATFORM_PS5
        return TEXT("ps5");
#elif (defined(PLATFORM_XSX) && PLATFORM_XSX) || (defined(PLATFORM_XBOXONE) && PLATFORM_XBOXONE)
        return TEXT("xbox_gdk");
#elif defined(PLATFORM_SWITCH) && PLATFORM_SWITCH
        return TEXT("switch");
#elif defined(PLATFORM_IOS) && PLATFORM_IOS
        return TEXT("ios");
#elif defined(PLATFORM_ANDROID) && PLATFORM_ANDROID
        return TEXT("android");
#elif defined(PLATFORM_MAC) && PLATFORM_MAC
        return TEXT("macos");
#elif defined(PLATFORM_LINUX) && PLATFORM_LINUX
        return TEXT("linux");
#else
        return TEXT("windows");
#endif
    }

    void RotateSessionOnBootOrWake() {
        SessionId = TEXT("s_") + FGuid::NewGuid().ToString(EGuidFormats::DigitsLower).Left(24);
        PlayerHash = TEXT("anon_session:") + SessionId;
        SessionAnchorSeconds = FPlatformTime::Seconds();
        EventSeq = 0;
    }

    EConsentMode ConsentMode = EConsentMode::OptedOut;
    FString CollectorBaseUrl = TEXT("http://127.0.0.1:8787");
    FString BuildSha = TEXT("dev-local");
    FString RulesetRev = TEXT("0.1.0");
    FString PlatformName = TEXT("windows");
    FString SessionId;
    FString PlayerHash;
    FString BearerToken;
    TArray<FString> PendingLines;
    double SessionAnchorSeconds = 0.0;
    int32 EventSeq = 0;
    uint64 Revocation = 0, Downgrade = 0;
    int32 DroppedEventsTotal = 0;
    bool bBatchInFlight = false;
    bool bSessionRequestInFlight = false;
    FDelegateHandle BgHandle;
    FDelegateHandle WakeHandle;
};
