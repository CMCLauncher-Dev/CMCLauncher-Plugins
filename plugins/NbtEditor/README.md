# Java NBT Editor

Avalonia plugin for browsing and editing Java Edition NBT files. The [WinUI variant](../NbtEditorWinUI/) uses the same editor logic.

The editor uses the launcher language when the page opens. It supports English, Simplified Chinese, and Japanese, with English as the fallback. Reopen the plugin after changing the launcher language.

1. Load the DLL into a compatible CMCLauncher host that implements Plugin API 0.1 and provides the optional file picker.
2. Close Minecraft or the server. Open the plugin and select a Java NBT file such as `level.dat` or `playerdata/<uuid>.dat`.
3. Select a compound or list and open it to navigate. Select a scalar, edit it, and apply the value. Numeric values use a decimal point.
4. Click **Save with backup** and confirm. The editor checks for external changes, validates the result and keeps the original bytes in a timestamped `.bak` file beside the save.

Supports raw, gzip and zlib Java NBT with a 32 MiB limit. Byte, short, int, long, float, double and string values can be edited, including scalar list items. Arrays are displayed read-only and the editor preserves tag structure. Region containers (`.mca`), Bedrock NBT and SNBT are outside the scope of this editor. The editor validates NBT types and structure. Minecraft-specific gameplay constraints vary by tag and version.
