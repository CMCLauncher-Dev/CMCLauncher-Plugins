using System.Buffers.Binary;
using System.Globalization;
using System.IO.Compression;
using System.Numerics;
using System.Security.Cryptography;

namespace NbtEditor.Core;

public sealed class NbtDocument
{
    private const int Limit = 32 * 1024 * 1024;
    private readonly byte[] raw;
    private readonly byte[] fileHash;
    private readonly Compression compression;
    private readonly Dictionary<Tag, byte[]> edits = new();

    private NbtDocument(string path, byte[] raw, byte[] original, Compression compression)
    {
        Path = path;
        this.raw = raw;
        fileHash = SHA256.HashData(original);
        this.compression = compression;
        Root = new Reader(raw).ReadRoot();
    }

    private enum Compression { Raw, Gzip, Zlib }

    public string Path { get; }
    public Tag Root { get; }
    public bool HasChanges => edits.Count != 0;

    public static NbtDocument Open(string path)
    {
        if (System.IO.Path.GetExtension(path).Equals(".mca", StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Open a Java NBT file such as level.dat or a player .dat file.");
        using var file = File.OpenRead(path);
        var original = ReadBounded(file);
        var mode = original.Length >= 2 && original[0] == 0x1f && original[1] == 0x8b ? Compression.Gzip
            : original.Length >= 2 && (original[0] & 15) == 8 && (original[0] * 256 + original[1]) % 31 == 0
                ? Compression.Zlib : Compression.Raw;
        using var input = new MemoryStream(original);
        using Stream decoded = mode switch
        {
            Compression.Gzip => new GZipStream(input, CompressionMode.Decompress),
            Compression.Zlib => new ZLibStream(input, CompressionMode.Decompress),
            _ => input
        };
        return new NbtDocument(path, mode == Compression.Raw ? original : ReadBounded(decoded), original, mode);
    }

    private static byte[] ReadBounded(Stream stream)
    {
        using var buffer = new MemoryStream();
        var chunk = new byte[81920];
        for (int count; (count = stream.Read(chunk)) > 0;)
        {
            if (buffer.Length + count > Limit)
                throw new InvalidDataException("NBT file exceeds the 32 MiB limit.");
            buffer.Write(chunk, 0, count);
        }
        return buffer.ToArray();
    }

    public string ValueOf(Tag tag) => Format(tag.Type, edits.TryGetValue(tag, out var encoded)
        ? encoded : raw.AsSpan(tag.Start, tag.Length));

    public int? ArrayLength(Tag tag) => tag.Type is 7 or 11 or 12
        ? BinaryPrimitives.ReadInt32BigEndian(raw.AsSpan(tag.Start, tag.Length))
        : null;

    public void Edit(Tag tag, string text)
    {
        if (!tag.Editable)
            throw new InvalidOperationException("Select an editable value.");
        var value = Encode(tag.Type, text);
        if (raw.AsSpan(tag.Start, tag.Length).SequenceEqual(value))
            edits.Remove(tag);
        else
            edits[tag] = value;
    }

    public string Save()
    {
        if (!HasChanges)
            throw new InvalidOperationException("No changes to save.");
        using var original = File.OpenRead(Path);
        var source = ReadBounded(original);
        if (!SHA256.HashData(source).AsSpan().SequenceEqual(fileHash))
            throw new NbtFileChangedException();
        original.Dispose();

        using var data = new MemoryStream();
        var cursor = 0;
        foreach (var (tag, value) in edits.OrderBy(item => item.Key.Start))
        {
            data.Write(raw.AsSpan(cursor, tag.Start - cursor));
            data.Write(value);
            cursor = tag.Start + tag.Length;
        }
        data.Write(raw.AsSpan(cursor));
        if (data.Length > Limit)
            throw new InvalidDataException("Edited NBT exceeds the 32 MiB limit.");
        _ = new Reader(data.ToArray()).ReadRoot();

        var temp = Path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        var backup = Path + "." + DateTime.UtcNow.ToString("yyyyMMdd-HHmmss", CultureInfo.InvariantCulture)
            + "." + Guid.NewGuid().ToString("N")[..8] + ".bak";
        try
        {
            using (var output = new FileStream(temp, FileMode.CreateNew))
            {
                if (compression == Compression.Raw)
                    data.WriteTo(output);
                else
                {
                    using Stream encoder = compression == Compression.Gzip
                        ? new GZipStream(output, CompressionLevel.Optimal, leaveOpen: true)
                        : new ZLibStream(output, CompressionLevel.Optimal, leaveOpen: true);
                    data.WriteTo(encoder);
                }
                if (output.Length > Limit)
                    throw new InvalidDataException("Encoded NBT exceeds the 32 MiB limit.");
                output.Flush(flushToDisk: true);
            }
            using (var output = new FileStream(backup, FileMode.CreateNew))
            {
                output.Write(source);
                output.Flush(flushToDisk: true);
            }
            if (!OperatingSystem.IsWindows())
            {
                var mode = File.GetUnixFileMode(Path);
                File.SetUnixFileMode(temp, mode);
                File.SetUnixFileMode(backup, mode);
            }
            using (var current = File.OpenRead(Path))
                if (!SHA256.HashData(ReadBounded(current)).AsSpan().SequenceEqual(fileHash))
                    throw new NbtFileChangedException();
            File.Move(temp, Path, overwrite: true);
            return backup;
        }
        finally
        {
            File.Delete(temp);
        }
    }

    public sealed class Tag
    {
        internal Tag(string name, byte type, int start, int length, IReadOnlyList<Tag>? children)
        {
            Name = name;
            Type = type;
            Start = start;
            Length = length;
            Children = children;
        }

        public string Name { get; }
        internal byte Type { get; }
        internal int Start { get; }
        internal int Length { get; }
        public IReadOnlyList<Tag>? Children { get; }
        public bool Editable => Type is >= 1 and <= 6 or 8;
        public int KindId => Type;
        public string Kind => TagNames[Type];
        public override string ToString() => $"{Name}  [{Kind}]";
    }

    private static readonly string[] TagNames = ["End", "Byte", "Short", "Int", "Long", "Float",
        "Double", "Byte array", "String", "List", "Compound", "Int array", "Long array"];

    private sealed class Reader(byte[] bytes)
    {
        private int offset;
        private int tags;

        private ReadOnlySpan<byte> Take(int size)
        {
            if (size < 0 || size > bytes.Length - offset)
                throw new InvalidDataException("Truncated or invalid NBT value.");
            var result = bytes.AsSpan(offset, size);
            offset += size;
            return result;
        }

        private byte Byte() => Take(1)[0];
        private int Int() => BinaryPrimitives.ReadInt32BigEndian(Take(4));
        private string ReadString() => ModifiedUtf8.Decode(Take(BinaryPrimitives.ReadUInt16BigEndian(Take(2))));

        public Tag ReadRoot()
        {
            if (Byte() != 10)
                throw new InvalidDataException("Expected a named Java NBT compound at the root.");
            var root = ReadTag(10, ReadString(), 0);
            if (offset != bytes.Length)
                throw new InvalidDataException("Unexpected data after the root tag.");
            return root;
        }

        private Tag ReadTag(byte type, string name, int depth)
        {
            if (depth > 128 || ++tags > 250000 || type is < 1 or > 12)
                throw new InvalidDataException("NBT tag, depth or count is out of bounds.");
            int start = offset;
            List<Tag>? children = null;
            switch (type)
            {
                case 1: Take(1); break;
                case 2: Take(2); break;
                case 3 or 5: Take(4); break;
                case 4 or 6: Take(8); break;
                case 8: ReadString(); break;
                case 7 or 11 or 12:
                    var count = Int();
                    var width = type == 7 ? 1 : type == 11 ? 4 : 8;
                    if (count < 0 || count > (bytes.Length - offset) / width)
                        throw new InvalidDataException("Invalid NBT array length.");
                    Take(count * width);
                    break;
                case 9:
                    byte element = Byte();
                    int length = Int();
                    if (element > 12 || length > 250000 - tags || (element == 0 && length > 0))
                        throw new InvalidDataException("Invalid NBT list.");
                    children = new List<Tag>();
                    for (int i = 0; i < length; i++)
                        children.Add(ReadTag(element, $"[{i}]", depth + 1));
                    break;
                case 10:
                    children = new List<Tag>();
                    for (byte child; (child = Byte()) != 0;)
                        children.Add(ReadTag(child, ReadString(), depth + 1));
                    break;
            }
            return new Tag(name, type, start, offset - start, children);
        }
    }

    private static string Format(byte type, ReadOnlySpan<byte> data) => type switch
    {
        1 => unchecked((sbyte)data[0]).ToString(CultureInfo.InvariantCulture),
        2 => BinaryPrimitives.ReadInt16BigEndian(data).ToString(CultureInfo.InvariantCulture),
        3 => BinaryPrimitives.ReadInt32BigEndian(data).ToString(CultureInfo.InvariantCulture),
        4 => BinaryPrimitives.ReadInt64BigEndian(data).ToString(CultureInfo.InvariantCulture),
        5 => BinaryPrimitives.ReadSingleBigEndian(data).ToString("R", CultureInfo.InvariantCulture),
        6 => BinaryPrimitives.ReadDoubleBigEndian(data).ToString("R", CultureInfo.InvariantCulture),
        8 => ModifiedUtf8.Decode(data[2..]),
        7 or 11 or 12 => $"{BinaryPrimitives.ReadInt32BigEndian(data)} elements (read-only)",
        _ => ""
    };

    private static byte[] Encode(byte type, string text)
    {
        var culture = CultureInfo.InvariantCulture;
        var data = new byte[type switch { 1 => 1, 2 => 2, 3 or 5 => 4, 4 or 6 => 8, _ => 0 }];
        switch (type)
        {
            case 1: data[0] = unchecked((byte)sbyte.Parse(text, culture)); break;
            case 2: BinaryPrimitives.WriteInt16BigEndian(data, short.Parse(text, culture)); break;
            case 3: BinaryPrimitives.WriteInt32BigEndian(data, int.Parse(text, culture)); break;
            case 4: BinaryPrimitives.WriteInt64BigEndian(data, long.Parse(text, culture)); break;
            case 5: BinaryPrimitives.WriteSingleBigEndian(data, ParseFinite<float>(text)); break;
            case 6: BinaryPrimitives.WriteDoubleBigEndian(data, ParseFinite<double>(text)); break;
            case 8: return ModifiedUtf8.Encode(text);
            default: throw new InvalidOperationException("This tag is read-only.");
        }
        return data;
    }

    private static T ParseFinite<T>(string text) where T : IFloatingPointIeee754<T>
    {
        var value = T.Parse(text, NumberStyles.Float, CultureInfo.InvariantCulture);
        if (!T.IsFinite(value))
            throw new OverflowException("Enter a finite number within the selected tag's range.");
        return value;
    }
}

public sealed class NbtFileChangedException() : IOException("The NBT file changed after it was opened.");
