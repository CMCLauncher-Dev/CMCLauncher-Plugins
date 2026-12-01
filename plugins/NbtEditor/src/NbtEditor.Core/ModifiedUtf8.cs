using System.Buffers.Binary;
using System.Text;

namespace NbtEditor.Core;

internal static class ModifiedUtf8
{
    public static string Decode(ReadOnlySpan<byte> bytes)
    {
        var result = new StringBuilder(bytes.Length);
        int i = 0;
        while (i < bytes.Length)
        {
            byte head = bytes[i++];
            if (head <= 0x7f)
                result.Append((char)head);
            else if (head is >= 0xc0 and <= 0xdf)
                result.Append((char)(((head & 31) << 6) | Continuation(bytes, ref i)));
            else if (head is >= 0xe0 and <= 0xef)
                result.Append((char)(((head & 15) << 12) | (Continuation(bytes, ref i) << 6)
                    | Continuation(bytes, ref i)));
            else if (head is >= 0xf0 and <= 0xf4)
            {
                int scalar = ((head & 7) << 18) | (Continuation(bytes, ref i) << 12)
                    | (Continuation(bytes, ref i) << 6) | Continuation(bytes, ref i);
                if (scalar is < 0x10000 or > 0x10ffff)
                    throw new InvalidDataException("Invalid Unicode scalar in NBT text.");
                result.Append(char.ConvertFromUtf32(scalar));
            }
            else
                throw new InvalidDataException("Invalid NBT text encoding.");
        }
        return result.ToString();
    }

    private static int Continuation(ReadOnlySpan<byte> bytes, ref int index)
    {
        if (index >= bytes.Length || (bytes[index] & 0xc0) != 0x80)
            throw new InvalidDataException("Invalid NBT text encoding.");
        return bytes[index++] & 63;
    }

    public static byte[] Encode(string text)
    {
        using var stream = new MemoryStream();
        stream.WriteByte(0);
        stream.WriteByte(0);
        foreach (char c in text)
        {
            if (c is >= (char)1 and <= (char)0x7f)
                stream.WriteByte((byte)c);
            else if (c <= 0x7ff)
            {
                stream.WriteByte((byte)(0xc0 | (c >> 6)));
                stream.WriteByte((byte)(0x80 | (c & 63)));
            }
            else
            {
                stream.WriteByte((byte)(0xe0 | (c >> 12)));
                stream.WriteByte((byte)(0x80 | ((c >> 6) & 63)));
                stream.WriteByte((byte)(0x80 | (c & 63)));
            }
            if (stream.Length > ushort.MaxValue + 2)
                throw new InvalidDataException("NBT text exceeds 65535 encoded bytes.");
        }
        var value = stream.ToArray();
        BinaryPrimitives.WriteUInt16BigEndian(value, (ushort)(value.Length - 2));
        return value;
    }
}
