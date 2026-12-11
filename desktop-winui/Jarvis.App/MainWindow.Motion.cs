using Jarvis_App.ViewModels;
using Jarvis_Glass;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Animation;

namespace Jarvis_App;

/// <summary>
/// The window's motion: the startup sequence, the spatial switch between the two spaces, and
/// sheets rising in. Everything moves through <see cref="GlassTransition"/> -- springs, not
/// eased curves, and only transforms, opacity and the glass's material, so nothing re-lays out
/// mid-flight -- which moves, fades and materialises each element's glass with its XAML.
///
/// Budget: every glass shape that moves re-renders its layer and every layer above it each
/// frame, and frost is the expensive pass. So the space switch moves only the two lists' item
/// panels (message bubbles and session rows, which sit inside their panels' clip), never the
/// panels; the startup hand-off is the one time the panels themselves move and condense.
/// </summary>
public sealed partial class MainWindow
{
    // Springs, as (response s, damping ratio). Entrances land with a whisper of overshoot
    // (0.86, SwiftUI's .snappy territory); exits are critically damped and quick. Condensing
    // (clear glass -> frosted) is slow and critically damped: frost that bounced would flicker.
    private static readonly GlassTransition.Spring CardArrive = new(0.55, 0.9);
    private static readonly GlassTransition.Spring Condense = new(0.8, 1.0);
    private static readonly GlassTransition.Spring CardDissolve = new(0.5, 1.0);
    private static readonly GlassTransition.Spring Evaporate = new(0.3, 1.0);
    private static readonly GlassTransition.Spring PanelIn = new(0.55, 0.86);
    private static readonly GlassTransition.Spring ProgressFill = new(0.5, 1.0);
    private static readonly GlassTransition.Spring PageOut = new(0.22, 1.0);
    private static readonly GlassTransition.Spring PageIn = new(0.42, 0.86);
    private static readonly GlassTransition.Spring SheetIn = new(0.45, 0.86);
    private static readonly GlassTransition.Spring SheetOut = new(0.26, 1.0);
    private static readonly GlassTransition.Spring Backdrop = new(0.3, 1.0);

    /// <summary>DIPs a panel rises through as it materialises.</summary>
    private const double RevealRise = 14;
    /// <summary>Scale a panel materialises from, and the card swells to as it dissolves.</summary>
    private const double PanelFromScale = 0.97;
    private const double CardSwell = 1.12;
    /// <summary>Delay between panels, so the window assembles in reading order.</summary>
    private static readonly TimeSpan PanelStagger = TimeSpan.FromMilliseconds(60);
    /// <summary>How long a panel is clear glass before its frost and tint come in.</summary>
    private static readonly TimeSpan CondenseLag = TimeSpan.FromMilliseconds(120);
    private static readonly TimeSpan StartupChatFadeDuration = TimeSpan.FromMilliseconds(180);
    /// <summary>DIPs a page slides on a space switch: a nudge toward where the space lives on the
    /// switch (Freeform left, Workspace right), not a full-width carousel.</summary>
    private const double PageShift = 36;
    /// <summary>DIPs a sheet rises through on open.</summary>
    private const double SheetRise = 28;

    private readonly Dictionary<UIElement, GlassTransition> _motions = new();

    /// <summary>One transition per element, so two animations on it retarget one spring instead
    /// of fighting over its Opacity and transform.</summary>
    private GlassTransition Motion(UIElement element, bool affectsGlass = true)
    {
        if (!_motions.TryGetValue(element, out var motion))
        {
            motion = new GlassTransition(element, affectsGlass);
            _motions[element] = motion;
        }
        return motion;
    }

    // ---- startup ------------------------------------------------------------------------------
    //
    // Materialise + staged assemble. The card arrives as clear glass (a lens over the wallpaper,
    // no frost or tint) and condenses; a line fills on real steps while the backend boots; then
    // the card swells and evaporates while the small panels materialise in reading order.
    // The chat glass appears fully formed so only its XAML content needs to fade in.

    private readonly long _launchedAt = System.Diagnostics.Stopwatch.GetTimestamp();
    private Storyboard? _startupBreathing;
    private Storyboard? _startupChatFade;
    private bool _revealed;
    private bool _startupPanelsSettled;
    private bool _startupBackendReady;
    private long _lastStartupFrame;
    private double _longestStartupFrameMs;
    private int _startupFrames;
    /// <summary>The session-list fetch the first ActiveProjectChanged started; the reveal waits
    /// for it so the sidebar doesn't fill in after the panels have landed.</summary>
    private Task? _sessionsRefresh;

    /// <summary>The panels in the order they materialise.</summary>
    private UIElement[] StartupPanels => new UIElement[] { SidebarSlab, SidebarCapsule, StatusCapsule, ToolsCapsule };

    /// <summary>Called from the constructor, before anything has published glass: the panels
    /// start invisible, clear and lowered, and the startup card arrives in their place.</summary>
    private void BeginStartup()
    {
        StartupCard.Layer = GlassLayers.Sheet; // over the panels while they arrive beneath it
        BodyGrid.IsHitTestVisible = false;      // invisible is not untouchable in XAML
        foreach (var panel in StartupPanels)
        {
            Motion(panel).Set(0, RevealRise, 0, PanelFromScale, material: 0);
        }
        Motion(MessagesSlab).Set(0, 0, 0);
        SurfaceContent.Opacity = 0;
        SurfaceContent.IsHitTestVisible = false;
        Motion(TitleBarRow, affectsGlass: false).Set(0, 0, 0);

        var card = Motion(StartupCard);
        card.Set(0, 0, 0, 0.94, material: 0);
        _ = card.AnimateTo(0, 0, 1, CardArrive);
        _ = CondenseAfterAsync(card, TimeSpan.FromMilliseconds(180));
        SetStartupStep(0.1, "Starting the backend");

        // The caption breathes while the backend boots. A plain XAML storyboard: the caption
        // has no glass, so this runs on the compositor and costs the glass renderer nothing.
        var breathe = new DoubleAnimation
        {
            From = 1.0,
            To = 0.4,
            Duration = new Duration(TimeSpan.FromSeconds(1.4)),
            AutoReverse = true,
            RepeatBehavior = RepeatBehavior.Forever,
            EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut },
        };
        Storyboard.SetTarget(breathe, StartupStatus);
        Storyboard.SetTargetProperty(breathe, "Opacity");
        _startupBreathing = new Storyboard();
        _startupBreathing.Children.Add(breathe);
        _startupBreathing.Begin();

        // BackendHost gives uvicorn 20 s; past that the app is still usable offline (the
        // governor pill says so), so it opens anyway rather than sit on the card.
        _ = RevealAfterAsync(TimeSpan.FromSeconds(25), "timed out waiting for the backend");
    }

    private static async Task CondenseAfterAsync(GlassTransition motion, TimeSpan lag)
    {
        await Task.Delay(lag);
        await motion.AnimateMaterial(1, Condense);
    }

    private async Task RevealAfterAsync(TimeSpan delay, string why)
    {
        await Task.Delay(delay);
        Reveal(why);
    }

    /// <summary>The backend answered: load projects (which scopes and fetches the sessions),
    /// then open the window onto them. Also runs after a backend restart, when it only
    /// refreshes.</summary>
    private async void OnBackendCameOnline()
    {
        _startupBackendReady = true;
        WarmAfterStartupReveal();
        if (!_revealed) App.LogStartup("window heard the backend");
        if (!_revealed) SetStartupStep(0.45, LoadSavedSpace() == ChatSpace.Freeform ? "Opening Freeform" : "Loading workspaces");
        await ProjectsViewModel.RefreshAsync();
        // Freeform opens onto the thread, whose first load ran before the backend was up.
        if (ChatViewModel.IsThread && ChatViewModel.Messages.Count == 0) await ChatViewModel.LoadThreadAsync();
        if (_revealed) return;
        SetStartupStep(0.75, "Loading sessions");
        // RefreshAsync returns once the UI update is queued; that update (ActiveProjectChanged)
        // starts the sessions fetch. Capped: a slow list fills in on screen rather than hold the
        // window shut.
        await Task.Yield();
        await Task.WhenAny(_sessionsRefresh ?? Task.CompletedTask, Task.Delay(1500));
        SetStartupStep(1.0, "Ready");
        Reveal("state loaded");
    }

    // ---- the progress line --------------------------------------------------------------------

    private double _progress, _progressVelocity, _progressTarget;
    private bool _progressRunning;
    private double _progressLast = double.NaN;

    /// <summary>Moves the line to <paramref name="fraction"/> on a spring (XAML only: a
    /// ScaleTransform on a fixed-width fill, so the card never re-lays out).</summary>
    private void SetStartupStep(double fraction, string caption)
    {
        StartupStatus.Text = caption;
        _progressTarget = Math.Max(_progressTarget, fraction);
        if (_progressRunning) return;
        _progressRunning = true;
        _progressLast = double.NaN;
        GlassMotion.Frame(StartupProgress, now =>
        {
            var dt = double.IsNaN(_progressLast) ? 0 : Math.Clamp(now - _progressLast, 0.001, 0.05);
            _progressLast = now;
            const double MaxStep = 1.0 / 240.0;
            var steps = Math.Max(1, (int)Math.Ceiling(dt / MaxStep));
            var h = dt / steps;
            for (var i = 0; i < steps && dt > 0; i++)
            {
                var accel = (_progressTarget - _progress) * ProgressFill.Stiffness - _progressVelocity * ProgressFill.Damping;
                _progressVelocity += accel * h;
                _progress += _progressVelocity * h;
            }
            var settled = Math.Abs(_progressTarget - _progress) < 0.002 && Math.Abs(_progressVelocity) < 0.02;
            if (settled) _progress = _progressTarget;
            StartupProgressScale.ScaleX = Math.Clamp(_progress, 0, 1);
            if (settled) _progressRunning = false;
            return !settled;
        });
    }

    // ---- the hand-off ---------------------------------------------------------------------------

    private async void Reveal(string why)
    {
        if (_revealed) return;
        _revealed = true;
        // Realizing stored bubbles also builds their Markdown and runs text layout. Finish
        // that work under the startup card and anchor to the newest row before moving the panels.
        var layoutStarted = System.Diagnostics.Stopwatch.GetTimestamp();
        ScrollChatToEnd();
        App.Log($"startup: initial chat layout {System.Diagnostics.Stopwatch.GetElapsedTime(layoutStarted).TotalMilliseconds:F0} ms");
        App.Log($"startup: revealing ({why}) after {System.Diagnostics.Stopwatch.GetElapsedTime(_launchedAt).TotalMilliseconds:F0} ms");
        App.LogStartup("reveal");

        // Let the card finish condensing and the line finish filling if the backend beat them
        // (an already-running backend answers well inside the card's entrance), so the sequence
        // never reads as a flicker.
        var shown = System.Diagnostics.Stopwatch.GetElapsedTime(_launchedAt);
        var minimum = TimeSpan.FromMilliseconds(1100);
        if (shown < minimum) await Task.Delay(minimum - shown);
        if (_progressRunning) await Task.Delay(250);

        App.LogStartup("panel motion started");
        _lastStartupFrame = System.Diagnostics.Stopwatch.GetTimestamp();
        CompositionTarget.Rendering += CountStartupFrame;
        BodyGrid.IsHitTestVisible = true;
        var animations = new List<Task>
        {
            DissolveStartupCardAsync(),
            Motion(TitleBarRow, affectsGlass: false).AnimateTo(0, 0, 1, PanelIn, catchUpAfterStall: true),
        };
        var panels = StartupPanels;
        for (var i = 0; i < panels.Length; i++)
        {
            animations.Add(MaterialisePanelAsync(panels[i], PanelStagger * i));
        }
        var chatStart = PanelStagger * panels.Length;
        animations.Add(RevealChatAsync(chatStart));
        _ = FinishRevealAfterAnimationsAsync(Task.WhenAll(animations));
        _ = SettleRevealAtDeadlineAsync(chatStart + TimeSpan.FromSeconds(2));
    }

    private void CountStartupFrame(object? sender, object args)
    {
        var now = System.Diagnostics.Stopwatch.GetTimestamp();
        _longestStartupFrameMs = Math.Max(_longestStartupFrameMs,
            System.Diagnostics.Stopwatch.GetElapsedTime(_lastStartupFrame, now).TotalMilliseconds);
        _lastStartupFrame = now;
        _startupFrames++;
    }

    private async Task FinishRevealAfterAnimationsAsync(Task animations)
    {
        try
        {
            await animations;
            FinishStartupReveal(useFallback: false);
        }
        catch (Exception failure)
        {
            App.Log($"startup: panel animation failed: {failure.GetBaseException().Message}");
            FinishStartupReveal(useFallback: true);
        }
    }

    private async Task SettleRevealAtDeadlineAsync(TimeSpan delay)
    {
        // Use a high-priority callback so a stalled animation cannot keep the startup card
        // behind the work that stalled it.
        await Task.Delay(delay).ConfigureAwait(false);
        DispatcherQueue.TryEnqueue(DispatcherQueuePriority.High, () => FinishStartupReveal(useFallback: true));
    }

    private void FinishStartupReveal(bool useFallback)
    {
        if (_startupPanelsSettled) return;
        _startupPanelsSettled = true;
        CompositionTarget.Rendering -= CountStartupFrame;
        if (StartupOverlay.Visibility == Visibility.Visible)
        {
            Motion(StartupCard).Set(0, 0, 0);
            _startupBreathing?.Stop();
            _startupBreathing = null;
            StartupOverlay.Visibility = Visibility.Collapsed;
        }
        // Not while a sheet is open: it dims the toolbar on purpose.
        if (SettingsHost.Visibility != Visibility.Visible && TitleBarRow.Opacity < 0.99)
            Motion(TitleBarRow, affectsGlass: false).Set(0, 0, 1);
        foreach (var panel in StartupPanels)
        {
            if (useFallback || panel.Opacity < 0.99) Motion(panel).Set(0, 0, 1);
        }
        if (MessagesSlab.Opacity < 0.99)
        {
            Motion(MessagesSlab).Set(0, 0, 1);
            SurfaceContent.Opacity = 1;
        }
        _startupChatFade?.Stop();
        _startupChatFade = null;
        SurfaceContent.IsHitTestVisible = true;
        App.LogStartup("panels settled");
        App.Log($"startup: panel frames {_startupFrames}, longest gap {_longestStartupFrameMs:F0} ms, fallback {useFallback}");
        WarmAfterStartupReveal();
    }

    /// <summary>Opening a session animates nothing, so a list a switch left hidden would hide
    /// every chat opened after it. Unless a switch is in flight, put the lists back.</summary>
    private void ShowPagesIfIdle()
    {
        if (_pendingSpace is not null) return;
        foreach (var page in SpacePages())
        {
            if (page.Opacity < 0.99) Motion(page).Set(0, 0, 1);
        }
    }

    private async Task RevealChatAsync(TimeSpan delay)
    {
        await Task.Delay(delay);
        if (_startupPanelsSettled) return;

        // Publish the chat glass once. XAML opacity runs on the compositor, without publishing
        // the slab or its controls to the glass renderer on every step of the fade.
        Motion(MessagesSlab).Set(0, 0, 1);
        var opacity = new DoubleAnimation
        {
            From = 0,
            To = 1,
            Duration = new Duration(StartupChatFadeDuration),
            EnableDependentAnimation = false,
        };
        Storyboard.SetTarget(opacity, SurfaceContent);
        Storyboard.SetTargetProperty(opacity, nameof(UIElement.Opacity));
        _startupChatFade = new Storyboard { FillBehavior = FillBehavior.Stop };
        _startupChatFade.Children.Add(opacity);
        SurfaceContent.Opacity = 1;
        _startupChatFade.Begin();
        SurfaceContent.IsHitTestVisible = true;
        App.LogStartup("stationary chat revealed");
        await Task.Delay(StartupChatFadeDuration);
    }

    /// <summary>Clear glass rising into place, then its frost and tint condensing onto it.</summary>
    private async Task MaterialisePanelAsync(UIElement panel, TimeSpan startDelay)
    {
        if (startDelay > TimeSpan.Zero) await Task.Delay(startDelay);
        if (_startupPanelsSettled) return;
        var motion = Motion(panel);
        _ = motion.AnimateTo(0, 0, 1, PanelIn, catchUpAfterStall: true);
        await Task.Delay(CondenseLag);
        if (!_startupPanelsSettled) await motion.AnimateMaterial(1, Condense, catchUpAfterStall: true);
    }

    /// <summary>The card swells and evaporates: its frost goes first, then the lens itself.</summary>
    private async Task DissolveStartupCardAsync()
    {
        var card = Motion(StartupCard);
        _ = card.AnimateMaterial(0, Evaporate, catchUpAfterStall: true);
        await card.AnimateTo(0, 0, 0, CardDissolve, CardSwell, catchUpAfterStall: true);
        _startupBreathing?.Stop();
        _startupBreathing = null;
        StartupOverlay.Visibility = Visibility.Collapsed; // and its glass leaves the scene
    }

    // ---- switching spaces -----------------------------------------------------------------------

    /// <summary>Bumped per switch: a switch overtaken by a newer one mid-flight bows out and
    /// leaves the swap and the entrance to the newer one.</summary>
    private int _spaceTransition;
    /// <summary>Where the switch in flight is going, before the view model has moved there.</summary>
    private ChatSpace? _pendingSpace;

    /// <summary>
    /// The switch as a spatial move: the pages slide out toward the space being left, the
    /// transcript and session list swap while nothing is visible, and the new pages slide in from
    /// the side the new space sits on. Only the lists' item panels move -- their panels stay put
    /// and clip them, which is also what keeps the bubbles' glass inside the chat slab.
    /// </summary>
    private async Task SwitchSpaceAnimatedAsync(ChatSpace target)
    {
        if (target == (_pendingSpace ?? ChatViewModel.Space)) return;
        _pendingSpace = target;
        var id = ++_spaceTransition;
        SetWorkspaceDropdownOpen(false);
        SaveSpace(target);

        // +1: moving right (to Workspace), so content leaves to the left and arrives from the right.
        var direction = target == ChatSpace.Workspace ? 1 : -1;
        var pages = SpacePages();
        _hiddenPages.UnionWith(pages);
        // Capped: an exit that never reports settled (no frames while the window is occluded)
        // must not hold the switch -- the pages only need to be out of sight, and Set below
        // puts them wherever they are anyway.
        await Task.WhenAny(Task.WhenAll(pages.Select(p => Motion(p).AnimateTo(-direction * PageShift, 0, 0, PageOut))),
                           Task.Delay(400));
        if (id != _spaceTransition) return;

        SessionsViewModel.Space = target;
        SessionsViewModel.Sessions.Clear(); // don't show the other space's list while it loads
        var load = Task.WhenAll(ChatViewModel.SwitchSpaceAsync(target), SessionsViewModel.RefreshAsync());
        // Capped like the reveal: a slow fetch fills in on screen rather than hold the page blank.
        await Task.WhenAny(load, Task.Delay(600));
        if (id != _spaceTransition) return;
        _pendingSpace = null;

        // Re-read: a list can rebuild its panel while its items are replaced -- and can report
        // no panel for a moment while it does. Bring back every page that was sent out too:
        // one left at opacity 0 kept every chat opened afterwards invisible ("history doesn't
        // load", the user, 2026-10-01), since opening a session animates nothing.
        var back = SpacePages();
        foreach (var page in _hiddenPages)
            if (!back.Contains(page)) back.Add(page);
        _hiddenPages.Clear();
        foreach (var page in back)
        {
            var motion = Motion(page);
            motion.Set(direction * PageShift, 0, 0);
            _ = motion.AnimateTo(0, 0, 1, PageIn);
        }
        _ = EnsurePagesShownAsync(id);
    }

    /// <summary>Pages faded out by a space switch and not yet brought back.</summary>
    private readonly HashSet<UIElement> _hiddenPages = new();

    /// <summary>Safety net after a switch: whatever happened to the entrance (no frames, a list
    /// that swapped panels mid-flight), the lists end up visible and in place.</summary>
    private async Task EnsurePagesShownAsync(int id)
    {
        await Task.Delay(1200);
        if (id != _spaceTransition) return; // a newer switch owns the pages now
        foreach (var page in SpacePages())
        {
            if (page.Opacity < 0.99) Motion(page).Set(0, 0, 1);
        }
    }

    /// <summary>What moves on a space switch: the two lists' item panels, once realised.</summary>
    private List<UIElement> SpacePages()
    {
        var pages = new List<UIElement>(2);
        pages.Add(MessageList); // an ItemsRepeater is its own panel
        if (SessionsList.ItemsPanelRoot is { } sessions) pages.Add(sessions);
        return pages;
    }

    // ---- sheets -----------------------------------------------------------------------------

    /// <summary>What the window's own content fades to while a sheet is open.</summary>
    private const double SheetBackdropOpacity = 0.08;

    /// <summary>
    /// Presents a sheet (Settings, New workspace) in <see cref="SettingsHost"/>: the host fades up
    /// -- scrim, sheet glass and controls together -- while the sheet itself rises into place,
    /// and the window's text fades back (see <see cref="SetSheetOpen"/>).
    /// </summary>
    private void OpenSheet(UserControl pane, UIElement surface)
    {
        SettingsHost.Children.Add(pane);
        SettingsHost.Visibility = Visibility.Visible;
        Motion(SettingsHost).Set(0, 0, 0);
        Motion(surface).Set(0, SheetRise, 1);
        _ = Motion(SettingsHost).AnimateTo(0, 0, 1, SheetIn);
        _ = Motion(surface).AnimateTo(0, 0, 1, SheetIn);
        SetSheetOpen(true);
    }

    private bool _sheetClosing;

    private async void CloseSheet(UIElement surface)
    {
        if (_sheetClosing) return;
        _sheetClosing = true;
        try
        {
            SetSheetOpen(false);
            _ = Motion(surface).AnimateTo(0, SheetRise * 0.5, 1, SheetOut);
            await Motion(SettingsHost).AnimateTo(0, 0, 0, SheetOut);
            SettingsHost.Children.Clear();
            SettingsHost.Visibility = Visibility.Collapsed;
            _motions.Remove(surface); // the pane is gone; a new one gets its own
        }
        finally
        {
            _sheetClosing = false;
        }
    }

    /// <summary>
    /// A sheet in <see cref="SettingsHost"/> is a glass slab, and glass is drawn in the swapchain
    /// *behind* the whole XAML tree -- so the sheet's frost and tint fall on the wallpaper and on
    /// the panels' glass, and never on the window's own text, which paints on top of them. No
    /// amount of tint can stop the chat and sidebar labels reading through a sheet; only taking
    /// them out of the XAML layer can, which is what this does. XAML opacity only (the
    /// transitions don't touch glass): every panel's glass stays exactly where it was, for the
    /// sheet to frost, and only the text that was competing with the sheet's goes.
    /// </summary>
    private void SetSheetOpen(bool open)
    {
        var to = open ? SheetBackdropOpacity : 1.0;
        _ = Motion(TitleBarRow, affectsGlass: false).AnimateTo(0, 0, to, Backdrop);
        _ = Motion(BodyGrid, affectsGlass: false).AnimateTo(0, 0, to, Backdrop);
    }
}
