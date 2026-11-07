using Jarvis.Core.Models;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media.Animation;

namespace Jarvis_App;

/// <summary>
/// The presence orb in the sidebar header and the glow line on the composer edge (design system:
/// Orb). The state comes from the streaming message and the voice session, never from events, so
/// every way a turn ends lands on Idle (see <see cref="Presence.For"/>). Both only animate opacity,
/// scale and rotation, so they run on the compositor and stay off the glass renderer's frame loop.
/// </summary>
public sealed partial class MainWindow
{
    private PresenceState? _presence;
    private Storyboard? _composerGlowBoard;

    private void InitPresence()
    {
        ChatViewModel.PresenceInputsChanged += () => DispatcherQueue.TryEnqueue(UpdatePresence);
        VoiceViewModel.PropertyChanged += (_, args) =>
        {
            if (args.PropertyName == nameof(ViewModels.VoiceViewModel.State)) DispatcherQueue.TryEnqueue(UpdatePresence);
        };
        Services.MotionSettings.Changed += () => DispatcherQueue.TryEnqueue(() => ApplyComposerGlow(_presence ?? PresenceState.Idle));
        // Nobody sees the orb while the window is minimized or hidden to the tray, so stop its animations.
        _appWindow.Changed += (_, e) =>
        {
            if (e.DidPresenterChange || e.DidVisibilityChange)
            {
                Services.MotionSettings.Hidden = !_appWindow.IsVisible
                    || _appWindow.Presenter is OverlappedPresenter { State: OverlappedPresenterState.Minimized };
            }
        };
        UpdatePresence();
    }

    // A tool often finishes in well under a second; without a hold the Tool look would flash past unseen.
    private static readonly TimeSpan ToolHold = TimeSpan.FromSeconds(1.2);
    private DateTime _toolSince;
    private DispatcherQueueTimer? _holdTimer;

    private void UpdatePresence()
    {
        var state = Presence.For(ChatViewModel.PresenceSource, VoiceViewModel.State);
        if (_presence == PresenceState.Tool && state is PresenceState.Thinking or PresenceState.Speaking
            && DateTime.UtcNow - _toolSince < ToolHold)
        {
            _holdTimer ??= DispatcherQueue.CreateTimer();
            _holdTimer.Stop();
            _holdTimer.Interval = ToolHold - (DateTime.UtcNow - _toolSince);
            _holdTimer.IsRepeating = false;
            _holdTimer.Tick -= HoldTick;
            _holdTimer.Tick += HoldTick;
            _holdTimer.Start();
            return;
        }
        if (state == _presence) return; // tokens arrive ten times a second; only a change matters
        if (state == PresenceState.Tool) _toolSince = DateTime.UtcNow;
        _presence = state;
        SidebarOrb.State = state;
        ApplyComposerGlow(state);
    }

    private void HoldTick(DispatcherQueueTimer timer, object args) => UpdatePresence();

    /// <summary>At rest the edge is a faint accent line; while Jarvis works it breathes, quicker the
    /// busier the state (the same half-cycles as the orb's pulse).</summary>
    private void ApplyComposerGlow(PresenceState state)
    {
        _composerGlowBoard?.Stop();
        _composerGlowBoard = null;
        ComposerGlow.Opacity = 0.35;
        if (state == PresenceState.Idle || Services.MotionSettings.Still) return;

        var pulse = new DoubleAnimation
        {
            From = 0.35,
            To = 0.95,
            Duration = TimeSpan.FromSeconds(state switch { PresenceState.Thinking => 0.9, PresenceState.Tool => 0.6, _ => 0.45 }),
            AutoReverse = true,
            RepeatBehavior = RepeatBehavior.Forever,
            EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut },
        };
        Storyboard.SetTarget(pulse, ComposerGlow);
        Storyboard.SetTargetProperty(pulse, "Opacity");
        _composerGlowBoard = new Storyboard();
        _composerGlowBoard.Children.Add(pulse);
        _composerGlowBoard.Begin();
    }
}
