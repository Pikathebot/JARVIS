using System.Net.Http.Json;
using System.Text.Json;
using Jarvis.Core.Json;
using Jarvis.Core.Models;

namespace Jarvis.Core.Api;

/// <summary>
/// Typed port of the retired Next.js client's src/lib/api.ts (879 lines, ~45 endpoints). One HttpClient against
/// http://127.0.0.1:18000, authenticated by the per-launch X-Jarvis-Token header. Every method
/// name/shape below mirrors its TS counterpart 1:1 so the mapping stays obvious on review.
/// </summary>
public sealed class JarvisApiClient
{
    public const string DefaultBaseUrl = "http://127.0.0.1:18000";

    /// <summary>Header carrying the per-launch token the backend requires on port 18000.</summary>
    public const string TokenHeader = "X-Jarvis-Token";

    private readonly HttpClient _http;

    public JarvisApiClient(HttpClient http)
    {
        _http = http;
        if (_http.BaseAddress is null)
        {
            _http.BaseAddress = new Uri(DefaultBaseUrl);
        }
    }

    /// <summary>Stores a new chat on the backend at once. The backend hands back an existing empty
    /// chat of the same space/project instead of adding another, so the id returned may differ.</summary>
    public Task<Session> CreateSessionAsync(string sessionId, string chatMode, string? projectId, CancellationToken ct = default) =>
        PostAsync<object, Session>("/sessions", new { session_id = sessionId, chat_mode = chatMode, project_id = projectId }, ct);

    public static string CreateNewSessionId()
    {
        var timestamp = ToBase36(DateTimeOffset.UtcNow.ToUnixTimeMilliseconds());
        var random = Guid.NewGuid().ToString("n")[..5];
        return $"session_{timestamp}_{random}";
    }

    /// <summary>.NET's Convert.ToString(long, toBase) only supports base 2/8/10/16, so base36
    /// (matching Date.now().toString(36) in createNewSessionId() in api.ts) needs a manual encode.</summary>
    private static string ToBase36(long value)
    {
        const string digits = "0123456789abcdefghijklmnopqrstuvwxyz";
        if (value == 0) return "0";
        var chars = new Stack<char>();
        var n = value;
        while (n > 0)
        {
            chars.Push(digits[(int)(n % 36)]);
            n /= 36;
        }
        return new string(chars.ToArray());
    }

    // ==========================================
    // Health / sessions / models / governor
    // ==========================================

    public Task<HealthResponse> FetchHealthAsync(CancellationToken ct = default) =>
        GetAsync<HealthResponse>("/health", ct);

    /// <summary>Most recent sessions first, at most <paramref name="limit"/> of them (the
    /// server caps at 50 by default; 0 = all). The sidebar must never ask for everything --
    /// every row it shows is a glass slab.</summary>
    /// <summary>Sessions of one space: <paramref name="chatMode"/> "FREEFORM" lists the Freeform
    /// space's (project ignored); anything else lists workspace sessions, optionally of one
    /// project. Ephemeral conversations are never listed.</summary>
    public Task<List<Session>> FetchSessionsAsync(string? projectId = null, string? chatMode = null, int limit = 50, CancellationToken ct = default)
    {
        var url = $"/sessions?limit={limit}";
        if (projectId is not null) url += $"&project_id={Uri.EscapeDataString(projectId)}";
        if (chatMode is not null) url += $"&chat_mode={Uri.EscapeDataString(chatMode)}";
        return GetAsync<List<Session>>(url, ct);
    }

    /// <summary>A session id for an ephemeral conversation. Plain characters only: the backend
    /// names the conversation's temporary upload folder after it.</summary>
    public static string CreateEphemeralSessionId() => "eph-" + Guid.NewGuid().ToString("n");

    /// <summary>The one continuing Freeform thread's fixed session (PLAN 4.18).</summary>
    public const string ThreadSessionId = "jarvis-thread";

    /// <summary>The thread's episodes, newest first (the sidebar's table of contents).</summary>
    public async Task<List<ThreadEpisode>> FetchThreadEpisodesAsync(int limit = 100, CancellationToken ct = default) =>
        (await GetAsync<ThreadEpisodesResponse>($"/api/thread/episodes?limit={limit}", ct).ConfigureAwait(false)).Episodes;

    /// <summary>The newest <paramref name="limit"/> thread messages older than
    /// <paramref name="beforeId"/> (all when null), oldest first.</summary>
    public Task<ThreadMessagePage> FetchThreadMessagesAsync(long? beforeId = null, int limit = 80, CancellationToken ct = default)
    {
        var url = $"/api/thread/messages?limit={limit}";
        if (beforeId is not null) url += $"&before_id={beforeId}";
        return GetAsync<ThreadMessagePage>(url, ct);
    }

    /// <summary>The thread's newest message id (0 when empty): checked while idle to pick up turns
    /// another device added (the phone, PLAN 4.19).</summary>
    public async Task<long> FetchThreadHeadAsync(CancellationToken ct = default) =>
        (await GetAsync<ThreadHead>("/api/thread/head", ct).ConfigureAwait(false)).LastMessageId;

    public async Task<List<Dictionary<string, object?>>> FetchSessionMessagesAsync(string sessionId, CancellationToken ct = default)
    {
        var response = await _http.GetAsync($"/sessions/{Uri.EscapeDataString(sessionId)}/messages", ct).ConfigureAwait(false);
        if (response.StatusCode == System.Net.HttpStatusCode.NotFound)
        {
            return new List<Dictionary<string, object?>>();
        }
        await EnsureSuccessAsync(response, "fetch session messages").ConfigureAwait(false);
        return await ReadAsync<List<Dictionary<string, object?>>>(response, ct).ConfigureAwait(false);
    }

    public async Task<bool> DeleteSessionAsync(string sessionId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/sessions/{Uri.EscapeDataString(sessionId)}", ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    /// <summary>Deletes a thread episode for good: its messages, record and search entries.</summary>
    public async Task<bool> DeleteThreadEpisodeAsync(long episodeId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/thread/episodes/{episodeId}", ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    public Task<UnloadResponse> UnloadModelsAsync(CancellationToken ct = default) =>
        PostAsync<object?, UnloadResponse>("/models/unload", null, ct);

    /// <summary>Start loading the chat model in the background (Load model, first keystroke).</summary>
    public Task<WarmModelResponse> WarmModelAsync(CancellationToken ct = default, bool startup = false) =>
        PostAsync<object?, WarmModelResponse>(startup ? "/models/warm?startup=true" : "/models/warm", null, ct);

    /// <summary>Every local GGUF, recommended (top-level) ones first — the backend's ordering is
    /// meaningful, so callers should preserve it rather than re-sorting.</summary>
    public Task<ModelCatalogResponse> FetchModelCatalogAsync(CancellationToken ct = default) =>
        GetAsync<ModelCatalogResponse>("/api/models", ct);

    /// <summary>Points a slot ("main" or "fast") at a model. With <paramref name="activate"/>,
    /// llama-server restarts onto it; the returned Error is non-null when the choice was saved
    /// but the model would not load.</summary>
    public Task<ModelSelectResponse> SelectModelAsync(string slot, string modelId, bool activate = true, CancellationToken ct = default) =>
        PostAsync<ModelSelectRequest, ModelSelectResponse>(
            "/api/models/select",
            new ModelSelectRequest { Slot = slot, ModelId = modelId, Activate = activate },
            ct);

    /// <summary>The models known to work on this laptop, with sizes and fit labels.</summary>
    public Task<CuratedModelsResponse> FetchCuratedModelsAsync(CancellationToken ct = default) =>
        GetAsync<CuratedModelsResponse>("/api/models/hub/curated", ct);

    public Task<HubSearchResponse> SearchHubAsync(string query, CancellationToken ct = default) =>
        GetAsync<HubSearchResponse>($"/api/models/hub/search?q={Uri.EscapeDataString(query)}", ct);

    /// <summary>A repo's GGUF files with fit labels. The first call for a repo reads one header
    /// from HuggingFace, ~5 s.</summary>
    public Task<HubFilesResponse> FetchHubFilesAsync(string repo, CancellationToken ct = default) =>
        GetAsync<HubFilesResponse>($"/api/models/hub/files?repo={Uri.EscapeDataString(repo)}", ct);

    public Task<ModelDownloadResponse> StartModelDownloadAsync(ModelDownloadRequest request, CancellationToken ct = default) =>
        PostAsync<ModelDownloadRequest, ModelDownloadResponse>("/api/models/download", request, ct);

    public Task<ModelDownloadsResponse> FetchModelDownloadsAsync(CancellationToken ct = default) =>
        GetAsync<ModelDownloadsResponse>("/api/models/downloads", ct);

    public async Task CancelModelDownloadAsync(string jobId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/models/downloads/{Uri.EscapeDataString(jobId)}", ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "cancel download").ConfigureAwait(false);
    }

    /// <summary>llama.cpp and the voice packages. <paramref name="check"/> asks GitHub and PyPI again (a few seconds).</summary>
    public Task<UpdatesStatus> FetchUpdatesAsync(bool check = false, CancellationToken ct = default) =>
        GetAsync<UpdatesStatus>($"/api/updates?check={(check ? "true" : "false")}", ct);

    /// <summary>Starts an update or roll back ("update" / "rollback"); poll <see cref="FetchUpdateJobAsync"/>.</summary>
    public Task<UpdateJobResponse> StartUpdateAsync(string toolId, string action, CancellationToken ct = default) =>
        PostAsync<UpdateStartRequest, UpdateJobResponse>($"/api/updates/{Uri.EscapeDataString(toolId)}",
            new UpdateStartRequest { Action = action }, ct);

    public Task<UpdateJobResponse> FetchUpdateJobAsync(CancellationToken ct = default) =>
        GetAsync<UpdateJobResponse>("/api/updates/job", ct);

    public async Task CancelUpdateDownloadAsync(CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync("/api/updates/job", ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "cancel update").ConfigureAwait(false);
    }

    public async Task CancelPendingUpdateAsync(string toolId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/updates/{Uri.EscapeDataString(toolId)}/pending", ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "cancel queued update").ConfigureAwait(false);
    }

    public async Task PauseGovernorAsync(string? reason = null, CancellationToken ct = default)
    {
        var body = new GovernorPauseRequest { Reason = reason ?? "User requested manual pause" };
        await _http.PostAsJsonAsync("/governor/pause", body, JarvisJson.Options, ct).ConfigureAwait(false);
    }

    public async Task ResumeGovernorAsync(CancellationToken ct = default)
    {
        await _http.PostAsync("/governor/resume", content: null, ct).ConfigureAwait(false);
    }

    /// <summary>The "Governor" switch: on = unload the model when another app needs the GPU; off =
    /// ignore load (chat never queues, nothing is unloaded for it).</summary>
    public async Task SetGovernorAutoAsync(bool enabled, CancellationToken ct = default)
    {
        var response = await _http.PostAsJsonAsync("/governor/auto", new { enabled }, JarvisJson.Options, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "switch the governor").ConfigureAwait(false);
    }

    /// <summary>Game mode on (unload the model, stop the sidecars) or off. On can take a few
    /// seconds: the backend waits for llama-server to exit.</summary>
    public async Task SetGameModeAsync(bool enabled, CancellationToken ct = default)
    {
        var response = await _http.PostAsJsonAsync("/api/game-mode", new { enabled }, JarvisJson.Options, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "switch game mode").ConfigureAwait(false);
    }

    /// <summary>Settings -> Developer -> Logs: source = backend | model | sidecars.</summary>
    public Task<LogsResponse> FetchLogsAsync(string source, int lines = 300, bool warningsOnly = false,
        string? search = null, CancellationToken ct = default)
    {
        var url = $"/api/logs?source={Uri.EscapeDataString(source)}&lines={lines}&quiet=true"
            + (warningsOnly ? "&level=warning" : "")
            + (string.IsNullOrWhiteSpace(search) ? "" : $"&search={Uri.EscapeDataString(search.Trim())}");
        return GetAsync<LogsResponse>(url, ct);
    }

    public Task<GovernorTelemetry> FetchGovernorStatusAsync(CancellationToken ct = default) =>
        GetAsync<GovernorTelemetry>("/governor/status", ct);

    // ==========================================
    // Confirmations
    // ==========================================

    /// <summary>Tells the backend the user declined a pending action, so it stops waiting for an
    /// answer and does not later announce that the confirmation timed out. A 404 (the ask already
    /// lapsed or was never registered) is not an error worth surfacing.</summary>
    public async Task DenyConfirmationAsync(string actionId, CancellationToken ct = default)
    {
        using var response = await _http.PostAsync(
            $"/api/confirmations/{Uri.EscapeDataString(actionId)}/deny", content: null, ct).ConfigureAwait(false);
        if (response.StatusCode != System.Net.HttpStatusCode.NotFound)
        {
            response.EnsureSuccessStatusCode();
        }
    }

    // ==========================================
    // In-app compare (PLAN 4.13 #8)
    // ==========================================

    /// <summary>The second take on a reply: status judging / writing (ask again), ready (with the
    /// alternative), none / failed (stop asking). Null when the backend no longer knows the id.</summary>
    public async Task<CompareState?> FetchCompareAsync(string compareId, CancellationToken ct = default)
    {
        using var response = await _http.GetAsync($"/api/compare/{Uri.EscapeDataString(compareId)}", ct).ConfigureAwait(false);
        if (response.StatusCode == System.Net.HttpStatusCode.NotFound) return null;
        return await ReadAsync<CompareState>(response, ct).ConfigureAwait(false);
    }

    /// <summary>choice: original / alternative / tie / dismiss. A 409 (already voted, or expired) is ignored.</summary>
    public async Task VoteCompareAsync(string compareId, string choice, CancellationToken ct = default)
    {
        using var response = await _http.PostAsJsonAsync($"/api/compare/{Uri.EscapeDataString(compareId)}/vote",
            new CompareVote { Choice = choice }, JarvisJson.Options, ct).ConfigureAwait(false);
        if (response.StatusCode != System.Net.HttpStatusCode.Conflict)
        {
            response.EnsureSuccessStatusCode();
        }
    }

    /// <summary>"Got it wrong" on a reply; sent again with <paramref name="meant"/> to add what was meant.
    /// False when the backend no longer knows the turn (too old, or from before a restart).</summary>
    public async Task<bool> FlagWrongAsync(string turnId, string meant = "", CancellationToken ct = default)
    {
        using var response = await _http.PostAsJsonAsync($"/api/feedback/{Uri.EscapeDataString(turnId)}/wrong",
            new WrongFlag { Meant = meant }, JarvisJson.Options, ct).ConfigureAwait(false);
        if (response.StatusCode == System.Net.HttpStatusCode.NotFound) return false;
        response.EnsureSuccessStatusCode();
        return true;
    }

    public async Task UnflagWrongAsync(string turnId, CancellationToken ct = default)
    {
        using var response = await _http.DeleteAsync($"/api/feedback/{Uri.EscapeDataString(turnId)}/wrong", ct)
            .ConfigureAwait(false);
        if (response.StatusCode != System.Net.HttpStatusCode.NotFound)
        {
            response.EnsureSuccessStatusCode();
        }
    }

    // ==========================================
    // Projects / workspaces
    // ==========================================

    public Task<List<Project>> FetchProjectsAsync(CancellationToken ct = default) =>
        GetAsync<List<Project>>("/api/projects", ct);

    public async Task<Project?> FetchActiveProjectAsync(CancellationToken ct = default)
    {
        var response = await _http.GetAsync("/api/projects/active/current", ct).ConfigureAwait(false);
        if (response.StatusCode == System.Net.HttpStatusCode.NotFound)
        {
            return null;
        }
        await EnsureSuccessAsync(response, "fetch active project").ConfigureAwait(false);
        return await ReadAsync<Project>(response, ct).ConfigureAwait(false);
    }

    public Task<Project> CreateProjectAsync(CreateProjectRequest data, CancellationToken ct = default) =>
        PostAsync<CreateProjectRequest, Project>("/api/projects", data, ct);

    public Task<Project> GetProjectAsync(string projectId, CancellationToken ct = default) =>
        GetAsync<Project>($"/api/projects/{Uri.EscapeDataString(projectId)}", ct);

    public async Task<Project> UpdateProjectAsync(string projectId, UpdateProjectRequest data, CancellationToken ct = default)
    {
        var response = await _http.PutAsJsonAsync($"/api/projects/{Uri.EscapeDataString(projectId)}", data, JarvisJson.Options, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "update project").ConfigureAwait(false);
        return await ReadAsync<Project>(response, ct).ConfigureAwait(false);
    }

    public async Task<bool> DeleteProjectAsync(string projectId, bool cleanFiles = true, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/projects/{Uri.EscapeDataString(projectId)}?clean_files={(cleanFiles ? "true" : "false")}", ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    public Task<Project> ActivateProjectAsync(string projectId, CancellationToken ct = default) =>
        PostAsync<object?, Project>($"/api/projects/{Uri.EscapeDataString(projectId)}/activate", null, ct);

    public Task<ProjectState> GetProjectStateAsync(string projectId, CancellationToken ct = default) =>
        GetAsync<ProjectState>($"/api/projects/{Uri.EscapeDataString(projectId)}/state", ct);

    public async Task<ProjectState> PutProjectStateAsync(string projectId, string content, CancellationToken ct = default)
    {
        var response = await _http.PutAsJsonAsync($"/api/projects/{Uri.EscapeDataString(projectId)}/state", new { content }, JarvisJson.Options, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "save project state").ConfigureAwait(false);
        return await ReadAsync<ProjectState>(response, ct).ConfigureAwait(false);
    }

    /// <summary>Starts a background re-index (or joins the one already running); returns at once.</summary>
    public Task<ProjectIndexStatus> ReindexProjectAsync(string projectId, CancellationToken ct = default) =>
        PostAsync<object?, ProjectIndexStatus>($"/api/projects/{Uri.EscapeDataString(projectId)}/index", null, ct);

    public Task<ProjectIndexStatus> GetIndexStatusAsync(string projectId, CancellationToken ct = default) =>
        GetAsync<ProjectIndexStatus>($"/api/projects/{Uri.EscapeDataString(projectId)}/index", ct);

    public async Task<List<ProjectFile>> FetchProjectFilesAsync(string projectId, CancellationToken ct = default)
    {
        var response = await _http.GetAsync($"/api/projects/{Uri.EscapeDataString(projectId)}/files", ct).ConfigureAwait(false);
        if (response.StatusCode == System.Net.HttpStatusCode.NotFound)
        {
            return new List<ProjectFile>();
        }
        await EnsureSuccessAsync(response, "fetch project files").ConfigureAwait(false);
        return await ReadAsync<List<ProjectFile>>(response, ct).ConfigureAwait(false);
    }

    // ==========================================
    // Attachments
    // ==========================================

    /// <param name="ephemeral">The file belongs to an ephemeral conversation: the backend keeps
    /// it in a temp folder deleted with the conversation and records nothing.</param>
    public async Task<Attachment> UploadAttachmentAsync(string filePath, string? sessionId = null, string? projectId = null, string? chatMode = null, bool ephemeral = false, CancellationToken ct = default)
    {
        using var content = new MultipartFormDataContent();
        await using var stream = File.OpenRead(filePath);
        using var fileContent = new StreamContent(stream);
        content.Add(fileContent, "file", Path.GetFileName(filePath));
        if (sessionId is not null) content.Add(new StringContent(sessionId), "session_id");
        if (projectId is not null) content.Add(new StringContent(projectId), "project_id");
        if (chatMode is not null) content.Add(new StringContent(chatMode), "chat_mode");
        if (ephemeral) content.Add(new StringContent("true"), "ephemeral");

        var response = await _http.PostAsync("/api/upload", content, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "upload attachment").ConfigureAwait(false);
        return await ReadAsync<Attachment>(response, ct).ConfigureAwait(false);
    }

    public Task<List<Attachment>> FetchAttachmentsAsync(string? sessionId = null, string? projectId = null, CancellationToken ct = default)
    {
        var query = BuildQuery(("session_id", sessionId), ("project_id", projectId));
        return GetAsync<List<Attachment>>($"/api/attachments{query}", ct);
    }

    public async Task<bool> DeleteAttachmentAsync(string attachmentId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/attachments/{Uri.EscapeDataString(attachmentId)}", ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    // ==========================================
    // Artifacts
    // ==========================================

    public Task<List<Artifact>> FetchArtifactsAsync(string? sessionId = null, string? projectId = null, CancellationToken ct = default)
    {
        var query = BuildQuery(("session_id", sessionId), ("project_id", projectId));
        return GetAsync<List<Artifact>>($"/api/artifacts{query}", ct);
    }

    public Task<Artifact> GetArtifactAsync(string artifactId, CancellationToken ct = default) =>
        GetAsync<Artifact>($"/api/artifacts/{Uri.EscapeDataString(artifactId)}", ct);

    public Task<Artifact> CreateArtifactAsync(CreateArtifactRequest data, CancellationToken ct = default) =>
        PostAsync<CreateArtifactRequest, Artifact>("/api/artifacts", data, ct);

    public async Task<Artifact> UpdateArtifactAsync(string artifactId, UpdateArtifactRequest data, CancellationToken ct = default)
    {
        var response = await _http.PutAsJsonAsync($"/api/artifacts/{Uri.EscapeDataString(artifactId)}", data, JarvisJson.Options, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "update artifact").ConfigureAwait(false);
        return await ReadAsync<Artifact>(response, ct).ConfigureAwait(false);
    }

    public async Task<bool> DeleteArtifactAsync(string artifactId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/artifacts/{Uri.EscapeDataString(artifactId)}", ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    public Task<List<ArtifactVersion>> FetchArtifactVersionsAsync(string artifactId, CancellationToken ct = default) =>
        GetAsync<List<ArtifactVersion>>($"/api/artifacts/{Uri.EscapeDataString(artifactId)}/versions", ct);

    public Task<ArtifactVersion> CreateArtifactVersionAsync(string artifactId, CreateArtifactVersionRequest data, CancellationToken ct = default) =>
        PostAsync<CreateArtifactVersionRequest, ArtifactVersion>($"/api/artifacts/{Uri.EscapeDataString(artifactId)}/versions", data, ct);

    public Task<Artifact> RestoreArtifactVersionAsync(string artifactId, int version, CancellationToken ct = default) =>
        PostAsync<object?, Artifact>($"/api/artifacts/{Uri.EscapeDataString(artifactId)}/restore/{version}", null, ct);

    // ==========================================
    // Memories
    // ==========================================

    public Task<List<MemoryItem>> FetchMemoriesAsync(string? query = null, string? category = null, string? projectId = null, int limit = 20, CancellationToken ct = default)
    {
        var q = BuildQuery(("query", query), ("category", category), ("project_id", projectId), ("limit", limit.ToString()));
        return GetAsync<List<MemoryItem>>($"/api/memories{q}", ct);
    }

    public Task<MemoryItem> CreateMemoryAsync(CreateMemoryRequest data, CancellationToken ct = default) =>
        PostAsync<CreateMemoryRequest, MemoryItem>("/api/memories", data, ct);

    public async Task<bool> DeleteMemoryAsync(string memoryId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/memories/{Uri.EscapeDataString(memoryId)}", ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    /// <summary>Undo on a "Remembered: ..." line: the memory goes to the bin (by the short id).</summary>
    public async Task<bool> UndoRememberAsync(string shortId, CancellationToken ct = default)
    {
        var response = await _http.PostAsync($"/api/memories/{Uri.EscapeDataString(shortId)}/undo-remember", null, ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    /// <summary>Undo on a "Forgot: ..." line: the memory comes back from the bin.</summary>
    public async Task<bool> RestoreForgottenMemoryAsync(string shortId, CancellationToken ct = default)
    {
        var response = await _http.PostAsync($"/api/memories/bin/{Uri.EscapeDataString(shortId)}/restore", null, ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    // ==========================================
    // Voice (status/output toggle; hands-free session lives below)
    // ==========================================

    public Task<VoiceStatusResponse> FetchVoiceStatusAsync(CancellationToken ct = default) =>
        GetAsync<VoiceStatusResponse>("/voice/status", ct);

    // ==========================================
    // Persona
    // ==========================================

    public Task<PersonaStatus> FetchPersonaAsync(CancellationToken ct = default) =>
        GetAsync<PersonaStatus>("/api/persona", ct);

    public async Task<PersonaStatus> SetPersonaAsync(string personaId, CancellationToken ct = default)
    {
        var response = await _http.PostAsJsonAsync("/api/persona", new { persona_id = personaId }, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "set persona").ConfigureAwait(false);
        return await ReadAsync<PersonaStatus>(response, ct).ConfigureAwait(false);
    }

    public async Task<PersonaStatus> SetPersonaOverridesAsync(PersonaOverrides overrides, CancellationToken ct = default)
    {
        using var request = new HttpRequestMessage(HttpMethod.Patch, "/api/persona/overrides")
        {
            Content = JsonContent.Create(overrides, options: JarvisJson.Options),
        };
        var response = await _http.SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "update persona overrides").ConfigureAwait(false);
        return await ReadAsync<PersonaStatus>(response, ct).ConfigureAwait(false);
    }

    public async Task<PersonaStatus> ClearPersonaOverridesAsync(CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync("/api/persona/overrides", ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "reset persona overrides").ConfigureAwait(false);
        return await ReadAsync<PersonaStatus>(response, ct).ConfigureAwait(false);
    }

    // ==========================================
    // Hands-free voice session
    // ==========================================

    public async Task<VoiceListenResult> ListenChunkAsync(Stream wavAudio, string sessionId, CancellationToken ct = default)
    {
        using var content = new MultipartFormDataContent();
        using var audioContent = new StreamContent(wavAudio);
        audioContent.Headers.ContentType = new System.Net.Http.Headers.MediaTypeHeaderValue("audio/wav");
        content.Add(audioContent, "file", "utterance.wav");
        content.Add(new StringContent(sessionId), "session_id");

        var response = await _http.PostAsync("/api/voice/listen", content, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "voice listen").ConfigureAwait(false);
        return await ReadAsync<VoiceListenResult>(response, ct).ConfigureAwait(false);
    }

    public Task<VoiceSayResult> SayAsync(string text, string sessionId, string? voiceId = null, CancellationToken ct = default) =>
        PostAsync<VoiceSayRequest, VoiceSayResult>("/api/voice/say", new VoiceSayRequest { Text = text, SessionId = sessionId, VoiceId = voiceId }, ct);

    public Task<VoiceSessionState> StartHandsFreeAsync(string sessionId, CancellationToken ct = default) =>
        VoiceSessionActionAsync(sessionId, "start", ct);

    public Task<VoiceSessionState> StopHandsFreeAsync(string sessionId, CancellationToken ct = default) =>
        VoiceSessionActionAsync(sessionId, "stop", ct);

    public Task<VoiceSessionState> ArmFollowUpAsync(string sessionId, CancellationToken ct = default) =>
        VoiceSessionActionAsync(sessionId, "arm", ct);

    private Task<VoiceSessionState> VoiceSessionActionAsync(string sessionId, string action, CancellationToken ct) =>
        PostAsync<object?, VoiceSessionState>($"/api/voice/session/{Uri.EscapeDataString(sessionId)}/{action}", null, ct);

    public Task<VoiceSessionState> SetVoiceStateAsync(string sessionId, VoiceState state, CancellationToken ct = default) =>
        PostAsync<VoiceStateRequest, VoiceSessionState>($"/api/voice/session/{Uri.EscapeDataString(sessionId)}/state", new VoiceStateRequest { State = state }, ct);

    public Task<HandsFreeStatus> FetchHandsFreeStatusAsync(CancellationToken ct = default) =>
        GetAsync<HandsFreeStatus>("/api/voice/hands-free", ct);

    public Task<VoiceModeStatus> FetchVoiceModeAsync(CancellationToken ct = default) =>
        GetAsync<VoiceModeStatus>("/api/voice/mode", ct);

    /// <summary>Voice mode on/off. Swaps the chat model (and starts/stops Laya): ~10-20 s.</summary>
    public Task<VoiceModeStatus> SetVoiceModeAsync(bool enabled, CancellationToken ct = default) =>
        PostAsync<Dictionary<string, bool>, VoiceModeStatus>("/api/voice/mode", new() { ["enabled"] = enabled }, ct);

    // ==========================================
    // Ambient awareness
    // ==========================================

    public Task<AwarenessStatus> FetchAwarenessStatusAsync(CancellationToken ct = default) =>
        GetAsync<AwarenessStatus>("/api/awareness/status", ct);

    public Task<ObservationsPage> FetchObservationsAsync(long sinceSeq = 0, int limit = 20, CancellationToken ct = default) =>
        GetAsync<ObservationsPage>($"/api/awareness/observations?since_seq={sinceSeq}&limit={limit}", ct);

    public async Task AcknowledgeObservationAsync(string observationId, CancellationToken ct = default)
    {
        var response = await _http.PostAsync($"/api/awareness/observations/{Uri.EscapeDataString(observationId)}/ack", content: null, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "acknowledge observation").ConfigureAwait(false);
    }

    public async Task SendTestNotificationAsync(CancellationToken ct = default)
    {
        var response = await _http.PostAsync("/api/awareness/test", content: null, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "send test notification").ConfigureAwait(false);
    }

    public Task<Briefing> FetchBriefingAsync(CancellationToken ct = default) =>
        GetAsync<Briefing>("/api/awareness/briefing", ct);

    public string AwarenessStreamUrl => "/api/awareness/stream";

    public async Task<AwarenessMonitorStatus> UpdateAwarenessConfigAsync(AwarenessConfigPatch patch, CancellationToken ct = default)
    {
        using var request = new HttpRequestMessage(HttpMethod.Patch, "/api/awareness/config")
        {
            Content = JsonContent.Create(patch, options: JarvisJson.Options),
        };
        var response = await _http.SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "update awareness config").ConfigureAwait(false);
        return await ReadAsync<AwarenessMonitorStatus>(response, ct).ConfigureAwait(false);
    }

    // ==========================================
    // Scheduled routines
    // ==========================================

    public Task<RoutinesResponse> FetchRoutinesAsync(CancellationToken ct = default) =>
        GetAsync<RoutinesResponse>("/api/routines", ct);

    public Task<Routine> CreateRoutineAsync(RoutineInput input, CancellationToken ct = default) =>
        PostAsync<RoutineInput, Routine>("/api/routines", input, ct);

    public async Task<Routine> UpdateRoutineAsync(string routineId, RoutineInput input, CancellationToken ct = default)
    {
        using var request = new HttpRequestMessage(HttpMethod.Patch, $"/api/routines/{Uri.EscapeDataString(routineId)}")
        {
            Content = JsonContent.Create(input, options: JarvisJson.Options),
        };
        var response = await _http.SendAsync(request, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "update routine").ConfigureAwait(false);
        return await ReadAsync<Routine>(response, ct).ConfigureAwait(false);
    }

    public async Task DeleteRoutineAsync(string routineId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/routines/{Uri.EscapeDataString(routineId)}", ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "delete routine").ConfigureAwait(false);
    }

    public Task<Observation> RunRoutineNowAsync(string routineId, CancellationToken ct = default) =>
        PostAsync<object?, Observation>($"/api/routines/{Uri.EscapeDataString(routineId)}/run", null, ct);

    // ==========================================
    // Google account (PLAN 4.16 phase B)
    // ==========================================

    public Task<GoogleStatus> FetchGoogleStatusAsync(CancellationToken ct = default) =>
        GetAsync<GoogleStatus>("/api/google/status", ct);

    /// <summary>Opens the user's browser at Google's sign-in; poll <see cref="FetchGoogleStatusAsync"/>
    /// until <c>SigningIn</c> is false. 409 when the client file is missing.</summary>
    public async Task StartGoogleSignInAsync(CancellationToken ct = default)
    {
        var response = await _http.PostAsync("/api/google/sign-in", content: null, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "start Google sign-in").ConfigureAwait(false);
    }

    public async Task GoogleSignOutAsync(CancellationToken ct = default)
    {
        var response = await _http.PostAsync("/api/google/sign-out", content: null, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, "sign out of Google").ConfigureAwait(false);
    }

    public Task<GoogleSyncResult> SyncGoogleNowAsync(CancellationToken ct = default) =>
        PostAsync<object?, GoogleSyncResult>("/api/google/sync", null, ct);

    // ==========================================
    // Remote: phone and iPad (PLAN 4.19)
    // ==========================================

    /// <summary>The live pairing code (a new one when none is live) with its QR and address.</summary>
    public Task<RemotePairing> FetchRemotePairingAsync(CancellationToken ct = default) =>
        GetAsync<RemotePairing>("/api/remote/pairing", ct);

    /// <summary>A fresh code; the previous one stops working.</summary>
    public Task<RemotePairing> NewRemotePairingAsync(CancellationToken ct = default) =>
        PostAsync<object?, RemotePairing>("/api/remote/pairing", null, ct);

    public Task<RemoteDeviceList> FetchRemoteDevicesAsync(CancellationToken ct = default) =>
        GetAsync<RemoteDeviceList>("/api/remote/devices", ct);

    /// <summary>Signs the device out at once.</summary>
    public async Task<bool> RemoveRemoteDeviceAsync(string deviceId, CancellationToken ct = default)
    {
        var response = await _http.DeleteAsync($"/api/remote/devices/{Uri.EscapeDataString(deviceId)}", ct).ConfigureAwait(false);
        return response.IsSuccessStatusCode;
    }

    // ==========================================
    // Non-streaming chat (HUD)
    // ==========================================

    public Task<ChatResponse> SendChatAsync(SendChatRequest data, CancellationToken ct = default) =>
        PostAsync<SendChatRequest, ChatResponse>("/chat", data, ct);

    // ==========================================
    // Helpers
    // ==========================================

    private async Task<T> GetAsync<T>(string url, CancellationToken ct)
    {
        var response = await _http.GetAsync(url, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, $"GET {url}").ConfigureAwait(false);
        return await ReadAsync<T>(response, ct).ConfigureAwait(false);
    }

    private async Task<TResponse> PostAsync<TRequest, TResponse>(string url, TRequest? body, CancellationToken ct)
    {
        var response = await _http.PostAsJsonAsync(url, body, JarvisJson.Options, ct).ConfigureAwait(false);
        await EnsureSuccessAsync(response, $"POST {url}").ConfigureAwait(false);
        return await ReadAsync<TResponse>(response, ct).ConfigureAwait(false);
    }

    private static async Task EnsureSuccessAsync(HttpResponseMessage response, string action)
    {
        if (response.IsSuccessStatusCode)
        {
            return;
        }

        string? detail = null;
        try
        {
            var text = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
            if (!string.IsNullOrWhiteSpace(text))
            {
                using var doc = JsonDocument.Parse(text);
                if (doc.RootElement.TryGetProperty("detail", out var detailProp))
                {
                    detail = detailProp.GetString();
                }
            }
        }
        catch
        {
            // best-effort only
        }

        throw new ApiException(detail ?? $"Failed to {action}: HTTP {(int)response.StatusCode}", (int)response.StatusCode);
    }

    private static async Task<T> ReadAsync<T>(HttpResponseMessage response, CancellationToken ct)
    {
        var result = await response.Content.ReadFromJsonAsync<T>(JarvisJson.Options, ct).ConfigureAwait(false);
        return result ?? throw new ApiException("Empty response body");
    }

    private static string BuildQuery(params (string Key, string? Value)[] parts)
    {
        var present = parts.Where(p => !string.IsNullOrEmpty(p.Value)).ToList();
        if (present.Count == 0)
        {
            return "";
        }
        var joined = string.Join('&', present.Select(p => $"{p.Key}={Uri.EscapeDataString(p.Value!)}"));
        return $"?{joined}";
    }
}
