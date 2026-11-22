using Jarvis.Core.Models;

namespace Jarvis.Core.Tests;

/// <summary>A call being written shows on the live thinking line (PLAN 4.36).</summary>
public class ToolDraftTests
{
    private static ChatMessage Streaming() => new() { Role = MessageRole.Assistant, IsStreaming = true };

    [Fact]
    public void DraftAfterThinking_SaysToolAndCharactersOnTheSameLine()
    {
        var message = Streaming();
        message.AppendThinking("Let me save the report.");
        message.AppendToolDraft("write_file", "{\"file_path\":");
        message.AppendToolDraft("write_file", "\"a.md\"");

        Assert.Single(message.Thinking);
        Assert.Equal("Writing write_file · 19 characters", message.Thinking[0].Status);
    }

    [Fact]
    public void DraftWithNoThinking_OpensALiveLine()
    {
        var message = Streaming();
        message.AppendToolDraft("write_file", "{}");

        Assert.True(message.Thinking[^1].IsActive);
        Assert.StartsWith("Writing write_file", message.Thinking[^1].Status);
    }

    [Fact]
    public void NarratorDoesNotOverwriteADraft_UntilTheCallStarts()
    {
        var message = Streaming();
        message.AppendThinking("hmm");
        message.AppendToolDraft("write_file", "{}");
        message.SetThinkingStatus("Weighing the wording");
        Assert.StartsWith("Writing", message.Thinking[0].Status);

        message.StartToolStep(new ToolStep { Tool = "write_file", Status = ToolStatus.Running });
        message.AppendThinking("next");
        message.SetThinkingStatus("Weighing the wording");
        Assert.Equal("Weighing the wording", message.Thinking[^1].Status);
    }
}
