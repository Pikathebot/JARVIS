namespace Jarvis.Core.Text;

public enum DiffKind
{
    Same,
    Added,
    Removed,
    /// <summary>A run of unchanged lines folded away; <see cref="DiffLine.Count"/> says how many.</summary>
    Folded,
}

public readonly record struct DiffLine(DiffKind Kind, string Text, int Count = 0);

/// <summary>
/// A line diff between two versions of an artifact (design system: ArtifactPanel, Changes view).
/// Trims the common head and tail, then runs a longest-common-subsequence over what is left.
/// </summary>
public static class LineDiff
{
    /// <summary>Unchanged runs longer than this fold away (design system: six lines).</summary>
    public const int FoldAbove = 6;

    /// <summary>Unchanged lines kept on each side of a change when a run is folded.</summary>
    public const int Context = 2;

    // shortcut: the LCS table is O(n*m); past this many cells the middle is shown as removed + added,
    // which is still correct, only coarser. Upgrade to Myers if artifacts of thousands of lines matter.
    private const long MaxCells = 4_000_000;

    public static List<DiffLine> Compare(string before, string after)
    {
        var a = Split(before);
        var b = Split(after);

        var head = 0;
        while (head < a.Length && head < b.Length && a[head] == b[head]) head++;
        var tail = 0;
        while (tail < a.Length - head && tail < b.Length - head && a[a.Length - 1 - tail] == b[b.Length - 1 - tail]) tail++;

        var result = new List<DiffLine>();
        for (var i = 0; i < head; i++) result.Add(new DiffLine(DiffKind.Same, a[i]));

        var midA = a.AsSpan(head, a.Length - head - tail).ToArray();
        var midB = b.AsSpan(head, b.Length - head - tail).ToArray();
        result.AddRange(Middle(midA, midB));

        for (var i = a.Length - tail; i < a.Length; i++) result.Add(new DiffLine(DiffKind.Same, a[i]));
        return Fold(result);
    }

    /// <summary>True when there is at least one added or removed line.</summary>
    public static bool HasChanges(IEnumerable<DiffLine> lines) =>
        lines.Any(l => l.Kind is DiffKind.Added or DiffKind.Removed);

    private static string[] Split(string text) =>
        text.Length == 0 ? [] : text.Replace("\r\n", "\n").Split('\n');

    private static IEnumerable<DiffLine> Middle(string[] a, string[] b)
    {
        if (a.Length == 0 || b.Length == 0 || (long)a.Length * b.Length > MaxCells)
        {
            foreach (var line in a) yield return new DiffLine(DiffKind.Removed, line);
            foreach (var line in b) yield return new DiffLine(DiffKind.Added, line);
            yield break;
        }

        // lcs[i, j] = length of the common subsequence of a[i..] and b[j..].
        var lcs = new int[a.Length + 1, b.Length + 1];
        for (var i = a.Length - 1; i >= 0; i--)
        {
            for (var j = b.Length - 1; j >= 0; j--)
            {
                lcs[i, j] = a[i] == b[j] ? lcs[i + 1, j + 1] + 1 : Math.Max(lcs[i + 1, j], lcs[i, j + 1]);
            }
        }

        int x = 0, y = 0;
        while (x < a.Length && y < b.Length)
        {
            if (a[x] == b[y])
            {
                yield return new DiffLine(DiffKind.Same, a[x]);
                x++;
                y++;
            }
            else if (lcs[x + 1, y] >= lcs[x, y + 1])
            {
                yield return new DiffLine(DiffKind.Removed, a[x++]);
            }
            else
            {
                yield return new DiffLine(DiffKind.Added, b[y++]);
            }
        }
        while (x < a.Length) yield return new DiffLine(DiffKind.Removed, a[x++]);
        while (y < b.Length) yield return new DiffLine(DiffKind.Added, b[y++]);
    }

    private static List<DiffLine> Fold(List<DiffLine> lines)
    {
        var folded = new List<DiffLine>();
        var i = 0;
        while (i < lines.Count)
        {
            if (lines[i].Kind != DiffKind.Same)
            {
                folded.Add(lines[i++]);
                continue;
            }

            var end = i;
            while (end < lines.Count && lines[end].Kind == DiffKind.Same) end++;
            var run = end - i;
            if (run <= FoldAbove)
            {
                folded.AddRange(lines.GetRange(i, run));
            }
            else
            {
                // Keep context only on the side that touches a change.
                var keepBefore = i > 0 ? Context : 0;
                var keepAfter = end < lines.Count ? Context : 0;
                folded.AddRange(lines.GetRange(i, keepBefore));
                folded.Add(new DiffLine(DiffKind.Folded, "", run - keepBefore - keepAfter));
                folded.AddRange(lines.GetRange(end - keepAfter, keepAfter));
            }
            i = end;
        }
        return folded;
    }
}
