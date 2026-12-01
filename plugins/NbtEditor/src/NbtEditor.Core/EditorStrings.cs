namespace NbtEditor.Core;

public enum TextKey
{
    Title,
    NoFile,
    Open,
    Parent,
    Browse,
    Apply,
    Save,
    NoPicker,
    CloseGame,
    Unsaved,
    NoChanges,
    DiscardTitle,
    DiscardBody,
    Selected,
    SaveTitle,
    SaveBody,
    Saved,
    InvalidValue,
    OutOfRange,
    InvalidFile,
    ChangedFile,
    FileError,
    Unexpected,
    Array,
}

public sealed class EditorStrings
{
    private readonly string[] text;
    private readonly string[] tagKinds;

    public EditorStrings(string? language)
    {
        var primary = language?.Split(['-', '_'], 2)[0].ToLowerInvariant();
        (text, tagKinds) = primary switch
        {
            "zh" => (Chinese, ChineseKinds),
            "ja" => (Japanese, JapaneseKinds),
            _ => (English, EnglishKinds)
        };
    }

    public string this[TextKey key] => text[(int)key];
    public string TagKind(int kind) => tagKinds[kind];

    private static readonly string[] English =
    [
        "Java NBT Editor",
        "No file open",
        "Open Java NBT…",
        "Parent",
        "Open selected tag",
        "Apply value",
        "Save with backup",
        "This host does not provide a file picker.",
        "Close Minecraft or the server before editing a save file.",
        "Unsaved changes.",
        "No changes.",
        "Discard changes?",
        "Opening another file discards unsaved edits.",
        "Select a tag to inspect or edit its value.",
        "Save NBT changes?",
        "Close Minecraft or the server before saving. A backup will be created alongside this file.",
        "Saved. Backup: {0}",
        "Enter a valid value for this tag.",
        "The value exceeds the range or size of this tag.",
        "Unsupported, invalid, or oversized Java NBT data.",
        "The file changed on disk. Reopen it before saving.",
        "Could not access the file. Check permissions and whether it is in use.",
        "The NBT operation failed.",
        "{0} elements (read-only)",
    ];

    private static readonly string[] EnglishKinds =
    [
        "End", "Byte", "Short", "Int", "Long", "Float", "Double", "Byte array", "String", "List", "Compound", "Int array", "Long array"
    ];

    private static readonly string[] Chinese =
    [
        "Java NBT 编辑器",
        "尚未打开文件",
        "打开 Java NBT…",
        "上一级",
        "打开所选标签",
        "应用值",
        "保存并备份",
        "当前宿主不提供文件选择器。",
        "编辑存档前，请关闭 Minecraft 或服务器。",
        "有未保存的更改。",
        "没有更改。",
        "放弃更改？",
        "打开其他文件会放弃未保存的更改。",
        "选择标签以查看或编辑其值。",
        "保存 NBT 更改？",
        "保存前请关闭 Minecraft 或服务器。备份将写入同一目录。",
        "已保存。备份：{0}",
        "请输入符合此标签类型的值。",
        "值超出此标签的范围或长度限制。",
        "Java NBT 数据不受支持、已损坏或超过大小限制。",
        "磁盘上的文件已更改，请重新打开再保存。",
        "无法访问文件。请检查权限以及文件是否被占用。",
        "NBT 操作失败。",
        "{0} 个元素（只读）",
    ];

    private static readonly string[] ChineseKinds =
    [
        "结束", "字节", "短整数", "整数", "长整数", "单精度", "双精度", "字节数组", "字符串", "列表", "复合标签", "整数数组", "长整数数组"
    ];

    private static readonly string[] Japanese =
    [
        "Java NBT エディター",
        "ファイルが開かれていません",
        "Java NBT を開く…",
        "上の階層",
        "選択したタグを開く",
        "値を適用",
        "バックアップして保存",
        "このランチャーではファイル選択を利用できません。",
        "セーブデータを編集する前に Minecraft またはサーバーを終了してください。",
        "未保存の変更があります。",
        "変更はありません。",
        "変更を破棄しますか？",
        "別のファイルを開くと未保存の変更が破棄されます。",
        "値を確認または編集するタグを選択してください。",
        "NBT の変更を保存しますか？",
        "保存前に Minecraft またはサーバーを終了してください。バックアップは同じフォルダーに作成されます。",
        "保存しました。バックアップ：{0}",
        "タグの種類に合った値を入力してください。",
        "タグの値が範囲または長さの上限を超えています。",
        "Java NBT データが未対応、破損、またはサイズ制限を超えています。",
        "ファイルが変更されました。開き直してから保存してください。",
        "ファイルにアクセスできません。権限と使用状況を確認してください。",
        "NBT の操作に失敗しました。",
        "{0} 要素（読み取り専用）",
    ];

    private static readonly string[] JapaneseKinds =
    [
        "終端", "バイト", "短整数", "整数", "長整数", "単精度", "倍精度", "バイト配列", "文字列", "リスト", "コンパウンド", "整数配列", "長整数配列"
    ];
}
