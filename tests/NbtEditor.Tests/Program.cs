using System.IO.Compression;
using NbtEditor.Core;

var english = new EditorStrings("en_US");
var chinese = new EditorStrings("zh-CN");
var japanese = new EditorStrings("ja_jp");
var fallback = new EditorStrings("de-DE");
foreach (var key in Enum.GetValues<TextKey>())
{
    Assert(!string.IsNullOrWhiteSpace(english[key]) && !string.IsNullOrWhiteSpace(chinese[key])
        && !string.IsNullOrWhiteSpace(japanese[key]), $"translation for {key}");
    Assert(english[key] == fallback[key], $"English fallback for {key}");
}
Assert(chinese[TextKey.Open] == "打开 Java NBT…" && japanese[TextKey.Open] == "Java NBT を開く…",
    "select UI strings from the launcher language");
Assert(chinese.TagKind(10) == "复合标签" && japanese.TagKind(10) == "コンパウンド",
    "localized tag type");

var folder = Directory.CreateTempSubdirectory();
try
{
    var fixture = Convert.FromHexString("0A00000300074E756D626572730000002A0800044E616D6500036F6C640900044C6973740100000002FE020B00054172726179000000020000000100000002050005466C6F61743F80000000");
    foreach (var mode in new[] { "raw", "gzip", "zlib" })
    {
        var path = Path.Combine(folder.FullName, mode + ".dat");
        using (var file = File.Create(path))
        using (Stream output = mode switch
        {
            "gzip" => new GZipStream(file, CompressionMode.Compress),
            "zlib" => new ZLibStream(file, CompressionMode.Compress),
            _ => file
        })
            output.Write(fixture);

        var original = File.ReadAllBytes(path);
        var document = NbtDocument.Open(path);
        var nodes = document.Root.Children!;
        Assert(document.ValueOf(nodes[0]) == "42", "integer read");
        Assert(document.ValueOf(nodes[3]) == "2 elements (read-only)", "array browse");
        Reject<OverflowException>(() => document.Edit(nodes[0], "2147483648"));
        Reject<InvalidOperationException>(() => document.Edit(nodes[3], "10"));
        Reject<OverflowException>(() => document.Edit(nodes[4], "1e900"));
        document.Edit(nodes[0], "7");
        document.Edit(nodes[1], "世界 🌍" + (char)0);
        document.Edit(nodes[2].Children![0], "-14");
        Assert(document.HasChanges, "edits staged");
        string backup = document.Save();
        Assert(File.ReadAllBytes(backup).SequenceEqual(original), "backup matches original bytes");
        var changed = NbtDocument.Open(path);
        nodes = changed.Root.Children!;
        Assert(changed.ValueOf(nodes[0]) == "7" && changed.ValueOf(nodes[1]) == "世界 🌍" + (char)0,
            "scalars round trip");
        Assert(changed.ValueOf(nodes[2].Children![0]) == "-14", "list element round trip");
        Assert(changed.ValueOf(nodes[2].Children![1]) == "2", "untouched element preserved");
        var saved = File.ReadAllBytes(path);
        Assert(saved[0] == original[0] && saved[1] == original[1], "compression retained");

        changed.Edit(nodes[0], "8");
        File.WriteAllBytes(path, original);
        Reject<IOException>(() => changed.Save());
        Assert(File.ReadAllBytes(path).SequenceEqual(original), "external edits are not overwritten");
    }

    var invalid = Path.Combine(folder.FullName, "invalid.dat");
    File.WriteAllBytes(invalid, fixture[..^1]);
    Reject<InvalidDataException>(() => NbtDocument.Open(invalid));
    Console.WriteLine("NBT raw, gzip and zlib round trips, backup, change detection and validation passed.");
}
finally
{
    folder.Delete(recursive: true);
}

static void Assert(bool condition, string check)
{
    if (!condition)
        throw new InvalidOperationException($"Failed: {check}");
}

static void Reject<T>(Action action) where T : Exception
{
    try { action(); }
    catch (T) { return; }
    throw new InvalidOperationException($"Expected {typeof(T).Name}.");
}
