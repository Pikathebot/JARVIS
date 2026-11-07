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

    public static event Action? Changed;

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
