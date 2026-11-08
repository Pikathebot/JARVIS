using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Jarvis.Core.Api;
using Jarvis.Core.Models;
using Microsoft.UI.Dispatching;

namespace Jarvis_App.ViewModels;

/// <summary>
/// Port of the Artifacts + Files tabs from RightPanel.tsx (579 ln in the original — Context and
/// Activity tabs are not ported yet, see winui_migration_status memory). Artifacts: list, select,
/// version picker, view content. (Files moved to the project page, PLAN 4.18.)
/// </summary>
public partial class RightPanelViewModel : ObservableObject
{
    private readonly JarvisApiClient _api;
    private readonly DispatcherQueue _dispatcher;

    public ObservableCollection<Artifact> Artifacts { get; } = new();
    public ObservableCollection<ArtifactVersion> Versions { get; } = new();

    [ObservableProperty]
    public partial bool IsOpen { get; set; }

    [ObservableProperty]
    public partial string? ProjectId { get; set; }

    [ObservableProperty]
    public partial string? SessionId { get; set; }

    [ObservableProperty]
    public partial Artifact? SelectedArtifact { get; set; }

    [ObservableProperty]
    public partial string SelectedContent { get; set; } = "";

    /// <summary>The version being read; 0 means the latest.</summary>
    [ObservableProperty]
    public partial int ShownVersion { get; set; }

    /// <summary>The artifact, its version list or the shown version changed: the panel redraws.</summary>
    public event Action? ViewChanged;

    public RightPanelViewModel(JarvisApiClient api, DispatcherQueue dispatcher)
    {
        _api = api;
        _dispatcher = dispatcher;
    }

    [RelayCommand]
    public void Toggle() => IsOpen = !IsOpen;

    /// <summary>The version number being shown (the artifact's own when reading the latest).</summary>
    public int ShownVersionNumber => ShownVersion != 0 ? ShownVersion : SelectedArtifact?.Version ?? 0;

    /// <summary>The text of the version before the one shown, or null when this is the first.</summary>
    public string? PreviousContent =>
        Versions.Where(v => v.Version < ShownVersionNumber).OrderByDescending(v => v.Version).FirstOrDefault()?.Content;

    /// <summary>Pinned: the panel stays open in a chat with no artifacts (design system: ArtifactPanel, Opening).</summary>
    [ObservableProperty]
    public partial bool IsPinned { get; set; }

    /// <summary>Another chat is open: list its artifacts. The one refresh that may close the panel
    /// (unpinned, nothing to show); opening it by hand in an empty chat must not shut it again.</summary>
    public Task ShowChatAsync(string? sessionId)
    {
        SessionId = sessionId;
        return RefreshCoreAsync(closeIfEmpty: true);
    }

    [RelayCommand]
    public Task RefreshArtifactsAsync() => RefreshCoreAsync(closeIfEmpty: false);

    private async Task RefreshCoreAsync(bool closeIfEmpty)
    {
        try
        {
            var forSession = SessionId;
            var artifacts = await _api.FetchArtifactsAsync(forSession, ProjectId).ConfigureAwait(false);
            _dispatcher.TryEnqueue(async () =>
            {
                if (SessionId != forSession) return; // switched chats meanwhile: the newer fetch fills it
                Artifacts.Clear();
                foreach (var artifact in artifacts.OrderByDescending(a => a.UpdatedAt, StringComparer.Ordinal)) Artifacts.Add(artifact);

                // Keep reading the same artifact if it is still here (and re-read it when it gained a
                // version); otherwise show the newest one.
                var current = SelectedArtifact is null ? null : Artifacts.FirstOrDefault(a => a.Id == SelectedArtifact.Id);
                var target = current ?? Artifacts.FirstOrDefault();
                if (target is null)
                {
                    SelectedArtifact = null;
                    SelectedContent = "";
                    Versions.Clear();
                    ViewChanged?.Invoke();
                    if (closeIfEmpty && !IsPinned && IsOpen) IsOpen = false;
                }
                else if (SelectedArtifact?.Id != target.Id || SelectedArtifact.Version != target.Version)
                {
                    await SelectArtifactAsync(target);
                }
                else
                {
                    ViewChanged?.Invoke(); // the list itself may have changed
                }
            });
        }
        catch
        {
            // best-effort
        }
    }

    [RelayCommand]
    public async Task SelectArtifactAsync(Artifact artifact)
    {
        SelectedArtifact = artifact;
        SelectedContent = artifact.Content;
        ShownVersion = 0;
        Versions.Clear();
        ViewChanged?.Invoke();

        try
        {
            var versions = await _api.FetchArtifactVersionsAsync(artifact.Id).ConfigureAwait(false);
            _dispatcher.TryEnqueue(() =>
            {
                if (SelectedArtifact?.Id != artifact.Id) return; // another artifact was picked meanwhile
                Versions.Clear();
                foreach (var version in versions.OrderBy(v => v.Version)) Versions.Add(version);
                ViewChanged?.Invoke();
            });
        }
        catch
        {
            // an artifact with no versions listed is read as its one current text
        }
    }

    [RelayCommand]
    public void SelectVersion(ArtifactVersion version)
    {
        // The version list already carries each version's text, so this is local.
        SelectedContent = version.Content;
        ShownVersion = version.Version == SelectedArtifact?.Version ? 0 : version.Version;
        ViewChanged?.Invoke();
    }
}
