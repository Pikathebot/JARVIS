using Jarvis.Core.Models;
using Jarvis.Core.Text;
using Jarvis_App.Rendering;
using Jarvis_App.ViewModels;
using Microsoft.UI.Input;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Windows.ApplicationModel.DataTransfer;

namespace Jarvis_App.Views;

/// <summary>
/// The right-hand pane (design system: ArtifactPanel): the artifact Jarvis made, its versions, a
/// Rendered | Source | Changes switch and four actions. Everything it draws in code takes its brushes
/// at creation, so it is rebuilt when the theme changes.
/// </summary>
public sealed partial class ArtifactPanel : UserControl
{
    private const int Rendered = 0, Source = 1, Changes = 2;

    private RightPanelViewModel? _vm;
    private nint _hwnd;
    private int _view = Rendered;
    private bool _syncing;
    private bool _hasChangesSegment;
    private double _widthAtPress;

    /// <summary>The close button was pressed.</summary>
    public event Action? CloseRequested;

    /// <summary>"Ask Jarvis to edit it": the text to put in the composer.</summary>
    public event Action<string>? EditRequested;

    /// <summary>The pane edge is being dragged: the width the user is asking for, in DIPs.</summary>
    public event Action<double>? ResizeRequested;

    /// <summary>The drag ended: the width can be saved.</summary>
    public event Action? ResizeFinished;

    public ArtifactPanel()
    {
        InitializeComponent();
        Grip.Pressed += () => _widthAtPress = ActualWidth;
        Grip.DeltaChanged += delta => ResizeRequested?.Invoke(_widthAtPress - delta);
        Grip.Finished += () => ResizeFinished?.Invoke();
        Loaded += (_, _) => Themes.JarvisTheme.Applied += OnThemeApplied;
        Unloaded += (_, _) => Themes.JarvisTheme.Applied -= OnThemeApplied;
    }

    public void Attach(RightPanelViewModel viewModel, nint windowHandle)
    {
        _vm = viewModel;
        _hwnd = windowHandle;
        _vm.ViewChanged += () => DispatcherQueue.TryEnqueue(Render);
        Render();
    }

    private void OnThemeApplied() => DispatcherQueue.TryEnqueue(Render);

    // ------------------------------------------------------------------ drawing

    private void Render()
    {
        if (_vm is null) return;
        var artifact = _vm.SelectedArtifact;
        TitleText.Text = artifact?.Name ?? "";
        TypeText.Text = artifact is null ? "" : TypeLabel(artifact);
        BuildPicker();
        BuildVersions();
        SyncViewSwitch();
        BuildContent();
        if (artifact is not null) UpdateOpenEnabled(Extension(artifact));
        SyncPin();
    }

    // The pin is on: accent, as a lit toolbar button is (MainWindow's panel and ephemeral icons).
    private void SyncPin()
    {
        var pinned = _vm?.IsPinned == true;
        PinIcon.Foreground = Themes.JarvisTheme.Brush(pinned ? "Accent" : "LabelSecondary");
        ToolTipService.SetToolTip(PinButton, pinned ? "Pinned: stays open in chats without artifacts" : "Keep open in chats without artifacts");
    }

    private void Pin_Click(object sender, RoutedEventArgs e)
    {
        if (_vm is null) return;
        _vm.IsPinned = !_vm.IsPinned;
        SyncPin();
    }

    private void BuildPicker()
    {
        PickerHost.Children.Clear();
        var artifacts = _vm!.Artifacts;
        PickerScroll.Visibility = artifacts.Count > 1 ? Visibility.Visible : Visibility.Collapsed;
        foreach (var artifact in artifacts)
        {
            var selected = artifact.Id == _vm.SelectedArtifact?.Id;
            var row = new Grid
            {
                Padding = new Thickness(8, 5, 8, 5),
                CornerRadius = new CornerRadius(8),
                Background = selected ? Themes.JarvisTheme.Brush("FillSecondary") : new SolidColorBrush(Microsoft.UI.Colors.Transparent),
                ColumnDefinitions = { new ColumnDefinition(), new ColumnDefinition { Width = GridLength.Auto } },
            };
            row.Children.Add(new TextBlock { Text = artifact.Name, Style = Themes.JarvisTheme.Style("BodyText"), TextTrimming = TextTrimming.CharacterEllipsis });
            var type = new TextBlock
            {
                Text = TypeLabel(artifact),
                Style = Themes.JarvisTheme.Style("CaptionText"),
                Foreground = Themes.JarvisTheme.Brush("LabelSecondary"),
                VerticalAlignment = VerticalAlignment.Center,
            };
            Grid.SetColumn(type, 1);
            row.Children.Add(type);
            row.Tapped += async (_, _) => await _vm.SelectArtifactAsync(artifact);
            PickerHost.Children.Add(row);
        }
    }

    private void BuildVersions()
    {
        var artifact = _vm!.SelectedArtifact;
        VersionPill.Visibility = artifact is null ? Visibility.Collapsed : Visibility.Visible;
        VersionPill.IsEnabled = _vm.Versions.Count > 1;
        VersionText.Text = artifact is null ? "" : $"Version {_vm.ShownVersionNumber} of {artifact.Version}";

        var older = artifact is not null && _vm.ShownVersion != 0;
        OlderNote.Visibility = older ? Visibility.Visible : Visibility.Collapsed;
        OlderText.Text = older ? $"Viewing version {_vm.ShownVersion}." : "";

        VersionHost.Children.Clear();
        foreach (var version in _vm.Versions.OrderByDescending(v => v.Version))
        {
            var shown = version.Version == _vm.ShownVersionNumber;
            var stack = new StackPanel();
            stack.Children.Add(new TextBlock
            {
                Text = $"Version {version.Version} · {When(version.CreatedAt)}",
                Style = Themes.JarvisTheme.Style("FootnoteText"),
            });
            if (!string.IsNullOrWhiteSpace(version.Summary))
            {
                stack.Children.Add(new TextBlock
                {
                    Text = version.Summary,
                    Style = Themes.JarvisTheme.Style("CaptionText"),
                    Foreground = Themes.JarvisTheme.Brush("LabelSecondary"),
                    TextTrimming = TextTrimming.CharacterEllipsis,
                });
            }
            var row = new Grid
            {
                Padding = new Thickness(8, 5, 8, 5),
                CornerRadius = new CornerRadius(8),
                Background = shown ? Themes.JarvisTheme.Brush("FillSecondary") : new SolidColorBrush(Microsoft.UI.Colors.Transparent),
                Children = { stack },
            };
            row.Tapped += (_, _) =>
            {
                VersionListBox.Visibility = Visibility.Collapsed;
                _vm.SelectVersion(version);
            };
            VersionHost.Children.Add(row);
        }
        if (_vm.Versions.Count <= 1) VersionListBox.Visibility = Visibility.Collapsed;
    }

    /// <summary>The Changes segment exists only when there is a version before the one shown.</summary>
    private void SyncViewSwitch()
    {
        var hasPrevious = _vm!.SelectedArtifact is not null && _vm.PreviousContent is not null;
        if (!hasPrevious && _view == Changes) _view = Rendered;
        _syncing = true;
        if (hasPrevious != _hasChangesSegment)
        {
            _hasChangesSegment = hasPrevious;
            ViewSwitch.Items = hasPrevious ? "Rendered|Source|Changes" : "Rendered|Source";
        }
        ViewSwitch.SelectedIndex = _view;
        _syncing = false;
    }

    private void BuildContent()
    {
        var artifact = _vm!.SelectedArtifact;
        if (artifact is null)
        {
            ContentHost.Content = new TextBlock
            {
                Text = "Artifacts Jarvis makes appear here.",
                Style = Themes.JarvisTheme.Style("BodyText"),
                Foreground = Themes.JarvisTheme.Brush("LabelSecondary"),
                TextWrapping = TextWrapping.Wrap,
            };
            return;
        }

        var content = _vm.SelectedContent;
        ContentHost.Content = _view switch
        {
            Source => BuildSource(content),
            Changes when _vm.PreviousContent is { } previous => BuildChanges(previous, content),
            _ => BuildRendered(artifact, content),
        };
    }

    private static FrameworkElement BuildRendered(Artifact artifact, string content) =>
        IsMarkdown(artifact)
            ? MarkdownRenderer.Render(content, isStreaming: false)
            : MarkdownRenderer.Render(Fence(content, FenceLanguage(artifact)), isStreaming: false);

    private static FrameworkElement BuildSource(string content)
    {
        var lines = content.Replace("\r\n", "\n").Split('\n');
        var grid = new Grid
        {
            ColumnDefinitions = { new ColumnDefinition { Width = GridLength.Auto }, new ColumnDefinition() },
            ColumnSpacing = 12,
        };
        grid.Children.Add(new TextBlock
        {
            Text = string.Join("\n", Enumerable.Range(1, lines.Length)),
            Style = Themes.JarvisTheme.Style("CodeBlockText"),
            Foreground = Themes.JarvisTheme.Brush("LabelTertiary"),
            TextAlignment = Microsoft.UI.Xaml.TextAlignment.Right,
            IsHitTestVisible = false,
        });
        var text = new TextBlock
        {
            Text = content,
            Style = Themes.JarvisTheme.Style("CodeBlockText"),
            IsTextSelectionEnabled = true,
        };
        Grid.SetColumn(text, 1);
        grid.Children.Add(text);
        return grid;
    }

    private static FrameworkElement BuildChanges(string before, string after)
    {
        var diff = LineDiff.Compare(before, after);
        var stack = new StackPanel();
        if (!LineDiff.HasChanges(diff))
        {
            stack.Children.Add(new TextBlock
            {
                Text = "No changes from the previous version.",
                Style = Themes.JarvisTheme.Style("BodyText"),
                Foreground = Themes.JarvisTheme.Brush("LabelSecondary"),
            });
            return stack;
        }

        var colours = Themes.JarvisTheme.Colors;
        foreach (var line in diff)
        {
            if (line.Kind == DiffKind.Folded)
            {
                stack.Children.Add(new TextBlock
                {
                    Text = $"{line.Count} unchanged lines",
                    Style = Themes.JarvisTheme.Style("CaptionText"),
                    Foreground = Themes.JarvisTheme.Brush("LabelTertiary"),
                    HorizontalAlignment = HorizontalAlignment.Center,
                    Margin = new Thickness(0, 4, 0, 4),
                });
                continue;
            }

            var row = new Grid
            {
                ColumnDefinitions = { new ColumnDefinition { Width = new GridLength(18) }, new ColumnDefinition() },
                Padding = new Thickness(4, 0, 4, 0),
            };
            var gutter = new TextBlock
            {
                Text = line.Kind switch { DiffKind.Added => "+", DiffKind.Removed => "−", _ => "" },
                Style = Themes.JarvisTheme.Style("CodeBlockText"),
                Foreground = Themes.JarvisTheme.Brush("LabelTertiary"),
            };
            var text = new TextBlock
            {
                Text = line.Text.Length == 0 ? " " : line.Text,
                Style = Themes.JarvisTheme.Style("CodeBlockText"),
                TextDecorations = line.Kind == DiffKind.Removed ? global::Windows.UI.Text.TextDecorations.Strikethrough : global::Windows.UI.Text.TextDecorations.None,
            };
            Grid.SetColumn(text, 1);
            row.Children.Add(gutter);
            row.Children.Add(text);
            if (line.Kind == DiffKind.Added) row.Background = Themes.JarvisTheme.Tinted(colours.StatusSuccess, 0.14);
            if (line.Kind == DiffKind.Removed) row.Background = Themes.JarvisTheme.Tinted(colours.StatusError, 0.14);
            stack.Children.Add(row);
        }
        return stack;
    }

    // ------------------------------------------------------------------ what kind of artifact

    private static bool IsMarkdown(Artifact artifact)
    {
        var extension = Path.GetExtension(artifact.Name).ToLowerInvariant();
        return extension is ".md" or ".markdown"
            || (extension.Length == 0 && artifact.Type is "markdown" or "document");
    }

    private static string FenceLanguage(Artifact artifact)
    {
        var extension = Path.GetExtension(artifact.Name).TrimStart('.').ToLowerInvariant();
        if (extension.Length == 0)
        {
            return artifact.Type switch { "python" => "python", "json" => "json", "html" => "html", "svg" => "xml", _ => "" };
        }
        return extension switch
        {
            "py" => "python", "js" => "javascript", "ts" => "typescript", "cs" => "csharp", "htm" => "html",
            "svg" => "xml", "sh" => "bash", "ps1" => "powershell", "csv" or "txt" => "", _ => extension,
        };
    }

    /// <summary>The content in a fenced block, with a fence longer than any run of backticks inside it.</summary>
    private static string Fence(string content, string language)
    {
        var longest = 0;
        var run = 0;
        foreach (var c in content)
        {
            run = c == '`' ? run + 1 : 0;
            longest = Math.Max(longest, run);
        }
        var fence = new string('`', Math.Max(3, longest + 1));
        return $"{fence}{language}\n{content}\n{fence}";
    }

    private static string TypeLabel(Artifact artifact) => artifact.Type switch
    {
        "" => "Text",
        "csv" or "json" or "html" or "svg" => artifact.Type.ToUpperInvariant(),
        _ => char.ToUpperInvariant(artifact.Type[0]) + artifact.Type[1..],
    };

    private static string Extension(Artifact artifact)
    {
        var extension = Path.GetExtension(artifact.Name);
        if (extension.Length > 0) return extension;
        return artifact.Type switch
        {
            "markdown" or "document" => ".md", "python" => ".py", "json" => ".json", "html" => ".html",
            "svg" => ".svg", "csv" => ".csv", _ => ".txt",
        };
    }

    private static string FileName(Artifact artifact)
    {
        var stem = Path.GetFileNameWithoutExtension(artifact.Name);
        foreach (var bad in Path.GetInvalidFileNameChars()) stem = stem.Replace(bad, '_');
        return (stem.Length == 0 ? "artifact" : stem) + Extension(artifact);
    }

    private static string When(string iso) =>
        DateTimeOffset.TryParse(iso, out var at) ? at.ToLocalTime().ToString("MMM d, HH:mm") : "";

    // ------------------------------------------------------------------ events

    private void Close_Click(object sender, RoutedEventArgs e) => CloseRequested?.Invoke();

    private void VersionPill_Click(object sender, RoutedEventArgs e) =>
        VersionListBox.Visibility = VersionListBox.Visibility == Visibility.Visible ? Visibility.Collapsed : Visibility.Visible;

    private void BackToLatest_Click(object sender, RoutedEventArgs e)
    {
        var latest = _vm?.Versions.OrderByDescending(v => v.Version).FirstOrDefault();
        if (latest is not null) _vm!.SelectVersion(latest);
    }

    private void ViewSwitch_SelectionChanged(object sender, RoutedEventArgs e)
    {
        if (_syncing || _vm is null) return;
        _view = Math.Clamp(ViewSwitch.SelectedIndex, 0, 2);
        BuildContent();
    }

    private void Copy_Click(object sender, RoutedEventArgs e)
    {
        if (_vm?.SelectedArtifact is null) return;
        var package = new DataPackage();
        package.SetText(_vm.SelectedContent);
        Clipboard.SetContent(package);

        // The icon turns to a check for a second.
        CopyIcon.Glyph = "";
        var timer = DispatcherQueue.CreateTimer();
        timer.Interval = TimeSpan.FromSeconds(1);
        timer.IsRepeating = false;
        timer.Tick += (_, _) => CopyIcon.Glyph = "";
        timer.Start();
    }

    private async void Save_Click(object sender, RoutedEventArgs e)
    {
        if (_vm?.SelectedArtifact is not { } artifact) return;
        try
        {
            var name = FileName(artifact);
            var picker = new global::Windows.Storage.Pickers.FileSavePicker
            {
                SuggestedFileName = Path.GetFileNameWithoutExtension(name),
                SuggestedStartLocation = global::Windows.Storage.Pickers.PickerLocationId.DocumentsLibrary,
            };
            var extension = Path.GetExtension(name);
            picker.FileTypeChoices.Add($"{extension.TrimStart('.').ToUpperInvariant()} file", new List<string> { extension });
            WinRT.Interop.InitializeWithWindow.Initialize(picker, _hwnd);
            var file = await picker.PickSaveFileAsync();
            if (file is null) return; // cancelled
            await global::Windows.Storage.FileIO.WriteTextAsync(file, _vm.SelectedContent);
        }
        catch (Exception ex)
        {
            ShowNote($"Could not save: {ex.Message}");
        }
    }

    private async void Open_Click(object sender, RoutedEventArgs e)
    {
        if (_vm?.SelectedArtifact is not { } artifact) return;
        try
        {
            var folder = Path.Combine(Path.GetTempPath(), "Jarvis", "artifacts");
            Directory.CreateDirectory(folder);
            var path = Path.Combine(folder, FileName(artifact));
            await File.WriteAllTextAsync(path, _vm.SelectedContent);
            var file = await global::Windows.Storage.StorageFile.GetFileFromPathAsync(path);
            await global::Windows.System.Launcher.LaunchFileAsync(file);
        }
        catch (Exception ex)
        {
            ShowNote($"Could not open: {ex.Message}");
        }
    }

    private void Edit_Click(object sender, RoutedEventArgs e)
    {
        if (_vm?.SelectedArtifact is { } artifact) EditRequested?.Invoke($"Change the artifact “{artifact.Name}”: ");
    }

    /// <summary>Open in default app is off for types Windows has no app for.</summary>
    private async void UpdateOpenEnabled(string extension)
    {
        try
        {
            var handlers = await global::Windows.System.Launcher.FindFileHandlersAsync(extension);
            OpenButton.IsEnabled = handlers.Count > 0;
        }
        catch
        {
            OpenButton.IsEnabled = true; // cannot tell; let the attempt report it
        }
    }

    private void ShowNote(string text)
    {
        OlderText.Text = text;
        OlderNote.Visibility = Visibility.Visible;
    }
}

/// <summary>A strip on a pane's edge that reports how far it was dragged. Taps and drags are separated by
/// the press/release pair; the state is read before the capture is released (which raises
/// PointerCaptureLost synchronously).</summary>
public sealed class ResizeGrip : Grid
{
    private bool _dragging;
    private double _startX;

    /// <summary>Distance moved since the press, in DIPs; negative means dragged to the left.</summary>
    public event Action<double>? DeltaChanged;

    public event Action? Finished;

    public event Action? Pressed;

    public ResizeGrip()
    {
        ProtectedCursor = InputSystemCursor.Create(InputSystemCursorShape.SizeWestEast);
        PointerPressed += (_, e) =>
        {
            Pressed?.Invoke();
            _dragging = true;
            _startX = e.GetCurrentPoint(null).Position.X;
            CapturePointer(e.Pointer);
            e.Handled = true;
        };
        PointerMoved += (_, e) =>
        {
            if (_dragging) DeltaChanged?.Invoke(e.GetCurrentPoint(null).Position.X - _startX);
        };
        PointerReleased += (_, e) => End(e.Pointer);
        PointerCaptureLost += (_, _) => End(null);
    }

    private void End(Pointer? pointer)
    {
        if (!_dragging) return;
        _dragging = false;
        Finished?.Invoke();
        if (pointer is not null) ReleasePointerCapture(pointer);
    }
}
