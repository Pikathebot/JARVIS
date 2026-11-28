using System.Text.Json.Serialization;

namespace Jarvis.Core.Models;

public sealed class Project
{
    public string Id { get; set; } = "";
    public string Name { get; set; } = "";
    public string? Description { get; set; }
    public string? Instructions { get; set; }

    [JsonPropertyName("workspace_path")]
    public string? WorkspacePath { get; set; }

    [JsonPropertyName("is_external")]
    public bool IsExternal { get; set; }

    [JsonPropertyName("local_folders")]
    public List<string> LocalFolders { get; set; } = new();

    [JsonPropertyName("is_active")]
    public bool IsActive { get; set; }

    [JsonPropertyName("created_at")]
    public string CreatedAt { get; set; } = "";

    [JsonPropertyName("updated_at")]
    public string UpdatedAt { get; set; } = "";
}

public sealed class Session
{
    [JsonPropertyName("session_id")]
    public string SessionId { get; set; } = "";

    [JsonPropertyName("project_id")]
    public string? ProjectId { get; set; }

    [JsonPropertyName("title")]
    public string? Title { get; set; }

    [JsonPropertyName("chat_mode")]
    public string? ChatMode { get; set; }

    // Unix timestamps (float seconds) on the wire -- typed as strings these failed to
    // deserialize and the sidebar's session list silently stayed empty.
    [JsonPropertyName("created_at")]
    public double? CreatedAt { get; set; }

    [JsonPropertyName("updated_at")]
    public double? UpdatedAt { get; set; }

    [JsonPropertyName("message_count")]
    public int? MessageCount { get; set; }

    [JsonPropertyName("last_message")]
    public string? LastMessage { get; set; }
}

public sealed class Attachment
{
    public string Id { get; set; } = "";

    [JsonPropertyName("session_id")]
    public string? SessionId { get; set; }

    [JsonPropertyName("project_id")]
    public string? ProjectId { get; set; }

    public string Filename { get; set; } = "";
    public string Path { get; set; } = "";

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }

    [JsonPropertyName("content_type")]
    public string? ContentType { get; set; }

    [JsonPropertyName("created_at")]
    public string CreatedAt { get; set; } = "";
}

public sealed class ArtifactVersion
{
    public string Id { get; set; } = "";

    [JsonPropertyName("artifact_id")]
    public string ArtifactId { get; set; } = "";

    public int Version { get; set; }
    public string Content { get; set; } = "";
    public string? Summary { get; set; }

    [JsonPropertyName("created_at")]
    public string CreatedAt { get; set; } = "";
}

public sealed class Artifact
{
    public string Id { get; set; } = "";

    [JsonPropertyName("project_id")]
    public string? ProjectId { get; set; }

    [JsonPropertyName("session_id")]
    public string? SessionId { get; set; }

    public string Name { get; set; } = "";
    public string Type { get; set; } = "";
    public string Content { get; set; } = "";
    public int Version { get; set; }

    [JsonPropertyName("created_at")]
    public string CreatedAt { get; set; } = "";

    [JsonPropertyName("updated_at")]
    public string UpdatedAt { get; set; } = "";
}

/// <summary>A project's index run (<c>/api/projects/{id}/index</c>): State is idle, running, done or
/// error; files are counted as the indexer walks the folder, unchanged ones included.</summary>
public sealed class ProjectIndexStatus
{
    public string State { get; set; } = "idle";

    [JsonPropertyName("total_files")]
    public int TotalFiles { get; set; }

    [JsonPropertyName("processed_files")]
    public int ProcessedFiles { get; set; }

    [JsonPropertyName("indexed_files")]
    public int IndexedFiles { get; set; }

    [JsonPropertyName("total_chunks")]
    public int TotalChunks { get; set; }

    public string? Error { get; set; }

    [JsonPropertyName("finished_at")]
    public double? FinishedAt { get; set; }

    public bool Running => State == "running";

    /// <summary>0-100, or 0 until the folder has been counted.</summary>
    public int Percent => TotalFiles > 0 ? (int)(100L * ProcessedFiles / TotalFiles) : 0;
}

/// <summary>A project's PROJECT.md (<c>/api/projects/{id}/state</c>): where it lives, its text and the size cap.</summary>
public sealed class ProjectState
{
    public string Path { get; set; } = "";
    public string Content { get; set; } = "";

    [JsonPropertyName("max_chars")]
    public int MaxChars { get; set; }
}

public sealed class ProjectFile
{
    public string Name { get; set; } = "";
    public string Path { get; set; } = "";

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }

    [JsonPropertyName("is_dir")]
    public bool IsDir { get; set; }

    [JsonPropertyName("updated_at")]
    public double? UpdatedAt { get; set; }

    /// <summary>A file: 1 when it is in the project's index; a folder: how many files under it are.</summary>
    public int Indexed { get; set; }

    /// <summary>False for a file the indexer never reads (images, PDFs...).</summary>
    public bool Indexable { get; set; } = true;
}

public sealed class MemoryItem
{
    public string Id { get; set; } = "";

    [JsonPropertyName("project_id")]
    public string? ProjectId { get; set; }

    public string Category { get; set; } = "";
    public string Content { get; set; } = "";

    [JsonPropertyName("source_session_id")]
    public string? SourceSessionId { get; set; }

    public double Confidence { get; set; }
    public bool Pinned { get; set; }
    public double? Score { get; set; }

    [JsonPropertyName("created_at")]
    public string? CreatedAt { get; set; }

    [JsonPropertyName("updated_at")]
    public string? UpdatedAt { get; set; }
}
