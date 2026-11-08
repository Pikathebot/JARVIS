using Jarvis.Core.Text;
using Xunit;

namespace Jarvis.Core.Tests;

public class LineDiffTests
{
    private static string Describe(IEnumerable<DiffLine> lines) =>
        string.Join("|", lines.Select(l => l.Kind switch
        {
            DiffKind.Added => "+" + l.Text,
            DiffKind.Removed => "-" + l.Text,
            DiffKind.Folded => $"~{l.Count}",
            _ => " " + l.Text,
        }));

    [Fact]
    public void A_changed_line_is_removed_then_added()
    {
        var diff = LineDiff.Compare("a\nb\nc", "a\nB\nc");
        Assert.Equal(" a|-b|+B| c", Describe(diff));
    }

    [Fact]
    public void An_added_line_in_the_middle_is_found()
    {
        var diff = LineDiff.Compare("a\nc", "a\nb\nc");
        Assert.Equal(" a|+b| c", Describe(diff));
    }

    [Fact]
    public void Identical_text_has_no_changes()
    {
        var diff = LineDiff.Compare("a\nb", "a\nb");
        Assert.False(LineDiff.HasChanges(diff));
    }

    [Fact]
    public void Long_unchanged_runs_fold_but_keep_context_next_to_a_change()
    {
        var common = string.Join("\n", Enumerable.Range(1, 20).Select(i => "line" + i));
        var diff = LineDiff.Compare(common + "\nold", common + "\nnew");
        // 20 unchanged lines: 2 of context before the change are kept, 18 fold.
        Assert.Equal("~18| line19| line20|-old|+new", Describe(diff));
    }

    [Fact]
    public void A_short_unchanged_run_is_not_folded()
    {
        var diff = LineDiff.Compare("1\n2\n3\n4\n5\n6\nx", "1\n2\n3\n4\n5\n6\ny");
        Assert.DoesNotContain(diff, l => l.Kind == DiffKind.Folded);
    }

    [Fact]
    public void Windows_line_endings_compare_equal_to_unix_ones()
    {
        Assert.False(LineDiff.HasChanges(LineDiff.Compare("a\r\nb", "a\nb")));
    }

    [Fact]
    public void An_empty_first_version_is_all_additions()
    {
        Assert.Equal("+a|+b", Describe(LineDiff.Compare("", "a\nb")));
    }
}
