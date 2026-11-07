namespace Jarvis.Core.Models;

/// <summary>What the presence orb and the composer glow show (design system: Orb).</summary>
public enum PresenceState
{
    Idle,
    Thinking,
    /// <summary>A tool is running: the orb's rings turn the other way, faster.</summary>
    Tool,
    Speaking,
}

public static class Presence
{
    /// <summary>
    /// The state for the turn in progress. Derived from the streaming message rather than from
    /// events, so every way a turn ends (done, error, Stop, a confirmation card that ends the
    /// stream without done) lands on Idle as soon as <c>IsStreaming</c> turns false.
    /// A voice reply being thought or spoken wins over the chat turn.
    /// </summary>
    public static PresenceState For(ChatMessage? streaming, VoiceState voice)
    {
        if (voice == VoiceState.Speaking) return PresenceState.Speaking;
        if (voice == VoiceState.Thinking) return PresenceState.Thinking;
        if (streaming is not { IsStreaming: true }) return PresenceState.Idle;
        if (streaming.ToolSteps.Any(s => s.Status == ToolStatus.Running)) return PresenceState.Tool;
        return string.IsNullOrEmpty(streaming.Content) ? PresenceState.Thinking : PresenceState.Speaking;
    }
}
