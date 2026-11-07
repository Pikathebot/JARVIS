using Jarvis.Core.Models;

namespace Jarvis.Core.Tests;

public class PresenceTests
{
    private static ChatMessage Streaming(string content = "") =>
        new() { Role = MessageRole.Assistant, IsStreaming = true, Content = content };

    [Fact]
    public void NoTurn_IsIdle() =>
        Assert.Equal(PresenceState.Idle, Presence.For(null, VoiceState.Idle));

    [Fact]
    public void StreamingWithNoTextYet_IsThinking() =>
        Assert.Equal(PresenceState.Thinking, Presence.For(Streaming(), VoiceState.Idle));

    [Fact]
    public void StreamingText_IsSpeaking() =>
        Assert.Equal(PresenceState.Speaking, Presence.For(Streaming("Hello"), VoiceState.Idle));

    [Fact]
    public void RunningTool_IsTool_EvenWithText()
    {
        var message = Streaming("Let me check");
        message.StartToolStep(new ToolStep { Tool = "web_search", Status = ToolStatus.Running });
        Assert.Equal(PresenceState.Tool, Presence.For(message, VoiceState.Idle));
    }

    [Fact]
    public void FinishedTool_GoesBackToThinking()
    {
        var message = Streaming();
        message.StartToolStep(new ToolStep { Tool = "web_search", Status = ToolStatus.Running });
        message.EndToolStep("web_search", "success", "ok");
        Assert.Equal(PresenceState.Thinking, Presence.For(message, VoiceState.Idle));
    }

    [Fact]
    public void ConfirmationEndsTheStream_SoTheRunningToolDoesNotKeepTheOrbSpinning()
    {
        var message = Streaming();
        message.StartToolStep(new ToolStep { Tool = "execute_command", Status = ToolStatus.Running });
        message.IsStreaming = false; // confirmation_required: the stream ends without "done"
        Assert.Equal(PresenceState.Idle, Presence.For(message, VoiceState.Idle));
    }

    [Theory]
    [InlineData(VoiceState.Speaking, PresenceState.Speaking)]
    [InlineData(VoiceState.Thinking, PresenceState.Thinking)]
    public void VoiceWinsOverTheChatTurn(VoiceState voice, PresenceState expected) =>
        Assert.Equal(expected, Presence.For(Streaming("text"), voice));
}
