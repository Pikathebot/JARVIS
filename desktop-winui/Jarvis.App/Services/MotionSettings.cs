namespace Jarvis_App.Services;

/// <summary>
/// "Reduce motion" for the presence orb and the composer glow line. Off by default (the orb
/// animates); this is Jarvis's own switch because Windows' "Animation effects" is commonly off
/// on a machine tuned for performance, which would leave the orb permanently still.
/// </summary>
public static class MotionSettings
{
    private const string Key = "ReduceMotion";
    private static bool _reduced = Load();

    private static bool _hidden;

    public static event Action? Changed;

    /// <summary>True while the main window is minimized or hidden to the tray: nobody can see the orb.</summary>
    public static bool Hidden
    {
        get => _hidden;
        set
        {
            if (_hidden == value) return;
            _hidden = value;
            Changed?.Invoke();
        }
    }

    /// <summary>What the orb and glow line check: the user's switch, or nothing to see.</summary>
    public static bool Still => _reduced || _hidden;

    public static bool Reduced
    {
        get => _reduced;
        set
        {
            if (_reduced == value) return;
            _reduced = value;
            try { global::Windows.Storage.ApplicationData.Current.LocalSettings.Values[Key] = value; }
            catch { /* unpackaged runs have no LocalSettings; the choice then lasts for this session */ }
            Changed?.Invoke();
        }
    }

    private static bool Load()
    {
        try { return global::Windows.Storage.ApplicationData.Current.LocalSettings.Values[Key] is true; }
        catch { return false; }
    }
}
