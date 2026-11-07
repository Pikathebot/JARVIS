using Jarvis.Core.Models;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Animation;

namespace Jarvis_App.Views;

/// <summary>
/// Jarvis's presence (design system: Orb): two counter-rotating ring pairs around a glowing core,
/// calm at rest and livelier as <see cref="State"/> goes Idle, Thinking, Tool, Speaking. Only the
/// properties the compositor can run on its own are animated (rotation angle, scale, opacity), so
/// an orb that never stops costs the UI thread nothing and never goes through the glass renderer.
/// With Windows' "Show animations" off it stays still.
/// </summary>
public sealed partial class PresenceOrb : UserControl
{
    public static readonly DependencyProperty StateProperty = DependencyProperty.Register(
        nameof(State), typeof(PresenceState), typeof(PresenceOrb),
        new PropertyMetadata(PresenceState.Idle, (d, _) => ((PresenceOrb)d).Apply()));

    /// <summary>True for the orb that lives in the main window: it stands still while that window is
    /// minimized or hidden. The HUD's orb leaves this off, since the HUD is used with the main window away.</summary>
    public bool PauseWithMainWindow { get; set; }

    private Storyboard? _board;
    private bool _loaded;

    public PresenceOrb()
    {
        InitializeComponent();
        Loaded += (_, _) => { _loaded = true; Services.MotionSettings.Changed += Apply; Apply(); };
        Unloaded += (_, _) => { _loaded = false; Services.MotionSettings.Changed -= Apply; Stop(); };
    }

    public PresenceState State
    {
        get => (PresenceState)GetValue(StateProperty);
        set => SetValue(StateProperty, value);
    }

    private void Stop()
    {
        _board?.Stop();
        _board = null;
    }

    private void Apply()
    {
        Stop();
        if (!_loaded) return;
        Breath.ScaleX = Breath.ScaleY = 1;
        Ripple.Opacity = 0;
        if (Services.MotionSettings.Reduced || (PauseWithMainWindow && Services.MotionSettings.Hidden))
        {
            Glow.Opacity = State == PresenceState.Idle ? 0.2 : 0.4;
            return;
        }

        var board = new Storyboard();
        // Cycle length in seconds (design system: 7 idle, 1.8 thinking, 1.2 tool, 0.9 speaking).
        var (cycle, outer, inner) = State switch
        {
            PresenceState.Thinking => (1.8, 2.16, -1.62),
            PresenceState.Tool => (1.2, -1.0, 0.8),
            PresenceState.Speaking => (0.9, 2.6, -2.0),
            _ => (7.0, 8.4, -6.3),
        };

        Spin(board, OuterSpin, outer);
        Spin(board, InnerSpin, inner);
        Pulse(board, Glow, "Opacity", State == PresenceState.Idle ? 0.16 : 0.28, State == PresenceState.Idle ? 0.26 : 0.5, cycle / 2);

        if (State == PresenceState.Speaking)
        {
            // An uneven pulse, like a voice: out, in, further out, rest.
            foreach (var axis in new[] { "ScaleX", "ScaleY" })
            {
                // Keyframes are XAML objects with one parent, so each axis builds its own.
                var frames = new DoubleAnimationUsingKeyFrames { RepeatBehavior = RepeatBehavior.Forever };
                foreach (var (t, v) in new[] { (0.0, 1.0), (0.18, 1.14), (0.45, 0.97), (0.7, 1.2), (0.9, 1.0) })
                {
                    frames.KeyFrames.Add(new EasingDoubleKeyFrame { KeyTime = TimeSpan.FromSeconds(t), Value = v });
                }
                Storyboard.SetTarget(frames, Breath);
                Storyboard.SetTargetProperty(frames, axis);
                board.Children.Add(frames);
            }
        }
        else
        {
            var to = State == PresenceState.Idle ? 1.06 : 1.08;
            Pulse(board, Breath, "ScaleX", 1, to, cycle / 2);
            Pulse(board, Breath, "ScaleY", 1, to, cycle / 2);
        }

        if (State != PresenceState.Idle) Ripples(board, cycle);

        _board = board;
        board.Begin();
    }

    private static void Spin(Storyboard board, RotateTransform target, double seconds)
    {
        var turn = new DoubleAnimation
        {
            From = 0,
            To = seconds < 0 ? -360 : 360,
            Duration = TimeSpan.FromSeconds(Math.Abs(seconds)),
            RepeatBehavior = RepeatBehavior.Forever,
        };
        Storyboard.SetTarget(turn, target);
        Storyboard.SetTargetProperty(turn, "Angle");
        board.Children.Add(turn);
    }

    private static void Pulse(Storyboard board, DependencyObject target, string property, double from, double to, double halfCycle)
    {
        var pulse = new DoubleAnimation
        {
            From = from,
            To = to,
            Duration = TimeSpan.FromSeconds(halfCycle),
            AutoReverse = true,
            RepeatBehavior = RepeatBehavior.Forever,
            EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut },
        };
        Storyboard.SetTarget(pulse, target);
        Storyboard.SetTargetProperty(pulse, property);
        board.Children.Add(pulse);
    }

    /// <summary>A ring leaves the orb once a cycle and fades out.</summary>
    private void Ripples(Storyboard board, double cycle)
    {
        var duration = TimeSpan.FromSeconds(cycle);
        foreach (var axis in new[] { "ScaleX", "ScaleY" })
        {
            var grow = new DoubleAnimation { From = 1, To = 1.8, Duration = duration, RepeatBehavior = RepeatBehavior.Forever };
            Storyboard.SetTarget(grow, RippleScale);
            Storyboard.SetTargetProperty(grow, axis);
            board.Children.Add(grow);
        }
        var fade = new DoubleAnimation { From = 0.7, To = 0, Duration = duration, RepeatBehavior = RepeatBehavior.Forever };
        Storyboard.SetTarget(fade, Ripple);
        Storyboard.SetTargetProperty(fade, "Opacity");
        board.Children.Add(fade);
    }
}
