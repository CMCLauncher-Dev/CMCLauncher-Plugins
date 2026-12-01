#if NBT_WINUI
using Microsoft.UI.Xaml.Controls;
#else
using Avalonia.Controls;
using Avalonia.Layout;
#endif
using NbtEditor.Core;
#if CMC_PLUGIN_HOST
using CMCLauncher.Plugin;
#endif

#if NBT_WINUI
namespace NbtEditorWinUI.WinUI;
#else
namespace NbtEditor.Avalonia;
#endif

#if CMC_PLUGIN_HOST
public sealed class Plugin : IPluginPageFactory<Control>
{
    private IPluginHost? host;

    public ValueTask InitializeAsync(IPluginHost host, CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        this.host = host;
        return ValueTask.CompletedTask;
    }

    public ValueTask EnableAsync(CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        return ValueTask.CompletedTask;
    }

    public Control CreatePage(CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        var context = host ?? throw new InvalidOperationException("Plugin is not initialized.");
        return new EditorPage(context.Language, context is IPluginFilePicker picker ? token => picker.PickFileAsync(token) : null,
            context.ConfirmAsync);
    }

    public ValueTask DisableAsync(CancellationToken token) => ValueTask.CompletedTask;
    public ValueTask DisposeAsync() { host = null; return ValueTask.CompletedTask; }
}
#else
public sealed class Plugin
{
    public Control CreatePage() => new EditorPage(null, null, null);
}
#endif

public sealed class EditorPage : UserControl, IAsyncDisposable
#if CMC_PLUGIN_HOST
    , IPluginPage
#endif
{
    private readonly Func<CancellationToken, ValueTask<string?>>? pick;
    private readonly Func<string, string, CancellationToken, ValueTask<bool>>? confirm;
    private readonly CancellationTokenSource lifetime = new();
    private readonly ListBox tags = new() { Height = 260 };
    private readonly TextBlock location = new();
    private readonly TextBlock status = new()
    {
#if NBT_WINUI
        TextWrapping = Microsoft.UI.Xaml.TextWrapping.Wrap
#else
        TextWrapping = global::Avalonia.Media.TextWrapping.Wrap
#endif
    };
    private readonly TextBox value = new() { IsReadOnly = true };
    private readonly Button open = new();
    private readonly Button up = new();
    private readonly Button browse = new();
    private readonly Button apply = new();
    private readonly Button save = new();
    private readonly EditorStrings strings;
    private readonly Stack<NbtDocument.Tag> parents = new();
    private NbtDocument? document;
    private Task pending = Task.CompletedTask;
    private bool busy;

    public EditorPage(string? language, Func<CancellationToken, ValueTask<string?>>? pick,
        Func<string, string, CancellationToken, ValueTask<bool>>? confirm)
    {
        this.pick = pick;
        this.confirm = confirm;
        strings = new EditorStrings(language);
        location.Text = strings[TextKey.NoFile];
        open.Content = strings[TextKey.Open];
        up.Content = strings[TextKey.Parent];
        browse.Content = strings[TextKey.Browse];
        apply.Content = strings[TextKey.Apply];
        save.Content = strings[TextKey.Save];
        status.Text = strings[pick is null ? TextKey.NoPicker : TextKey.CloseGame];
        open.Click += (_, _) => Start(OpenAsync);
        save.Click += (_, _) => Start(SaveAsync);
        tags.SelectionChanged += (_, _) => Select();
        browse.Click += (_, _) =>
        {
            if (SelectedTag is { Children: not null } tag)
            {
                parents.Push(tag);
                ShowFolder();
            }
        };
        up.Click += (_, _) =>
        {
            if (parents.Count > 1)
            {
                parents.Pop();
                ShowFolder();
            }
        };
        apply.Click += (_, _) =>
        {
            if (document is null || SelectedTag is not { } tag)
                return;
            try
            {
                document.Edit(tag, value.Text ?? "");
                status.Text = strings[document.HasChanges ? TextKey.Unsaved : TextKey.NoChanges];
                RefreshControls();
            }
            catch (Exception error) when (error is FormatException or OverflowException or InvalidDataException)
            {
                status.Text = strings[error is FormatException ? TextKey.InvalidValue : TextKey.OutOfRange];
            }
        };

        Content = new ScrollViewer
        {
            Content = new StackPanel
            {
                Spacing = 8,
                Children =
                {
                    new TextBlock { Text = strings[TextKey.Title] },
                    new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8,
                        Children = { open, up, browse } },
                    location, tags, value,
                    new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8,
                        Children = { apply, save } },
                    status
                }
            }
        };
        RefreshControls();
    }

    private void Start(Func<CancellationToken, Task> operation)
    {
        if (busy || lifetime.IsCancellationRequested)
            return;
        busy = true;
        RefreshControls();
        pending = RunAsync(operation);
    }

    private async Task RunAsync(Func<CancellationToken, Task> operation)
    {
        try { await operation(lifetime.Token); }
        catch (OperationCanceledException) when (lifetime.IsCancellationRequested) { }
        catch (Exception error)
        {
            status.Text = strings[error switch
            {
                NbtFileChangedException => TextKey.ChangedFile,
                InvalidDataException => TextKey.InvalidFile,
                IOException or UnauthorizedAccessException => TextKey.FileError,
                _ => TextKey.Unexpected
            }];
        }
        finally { busy = false; RefreshControls(); }
    }

    private async Task OpenAsync(CancellationToken token)
    {
        if (pick is null)
            return;
        if (document?.HasChanges == true && (confirm is null || !await confirm(strings[TextKey.DiscardTitle],
                strings[TextKey.DiscardBody], token)))
            return;
        var path = await pick(token);
        if (path is null)
            return;
        var opened = await Task.Run(() => NbtDocument.Open(path), token);
        token.ThrowIfCancellationRequested();
        Load(opened);
        status.Text = strings[TextKey.Selected];
    }

    private async Task SaveAsync(CancellationToken token)
    {
        if (document is not { HasChanges: true } current || confirm is null)
            return;
        if (!await confirm(strings[TextKey.SaveTitle], strings[TextKey.SaveBody], token))
            return;
        var backup = await Task.Run(current.Save, token);
        document = null;
        parents.Clear();
        ShowFolder();
        status.Text = string.Format(strings[TextKey.Saved], backup);
        var reopened = await Task.Run(() => NbtDocument.Open(current.Path), token);
        token.ThrowIfCancellationRequested();
        Load(reopened);
    }

    private void Load(NbtDocument opened)
    {
        document = opened;
        parents.Clear();
        parents.Push(opened.Root);
        ShowFolder();
    }

    private void ShowFolder()
    {
        tags.ItemsSource = parents.TryPeek(out var folder)
            ? folder.Children?.Select(tag => new TagRow(tag, strings.TagKind(tag.KindId))).ToArray()
            : null;
        tags.SelectedIndex = -1;
        location.Text = document is null ? strings[TextKey.NoFile] : Path.GetFileName(document.Path) + " / "
            + string.Join(" / ", parents.Reverse().Skip(1).Select(tag => tag.Name));
        Select();
    }

    private void Select()
    {
        value.Text = document is not null && SelectedTag is { } tag
            ? document.ArrayLength(tag) is { } count
                ? string.Format(strings[TextKey.Array], count)
                : document.ValueOf(tag)
            : "";
        RefreshControls();
    }

    private void RefreshControls()
    {
        open.IsEnabled = !busy && pick is not null;
        tags.IsEnabled = !busy;
        up.IsEnabled = !busy && parents.Count > 1;
        browse.IsEnabled = !busy && SelectedTag is { Children: not null };
        apply.IsEnabled = !busy && SelectedTag is { Editable: true };
        value.IsReadOnly = !apply.IsEnabled;
        save.IsEnabled = !busy && confirm is not null && document?.HasChanges == true;
    }

#if CMC_PLUGIN_HOST
    public ValueTask EnterAsync(CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        return ValueTask.CompletedTask;
    }

    public async ValueTask LeaveAsync(CancellationToken token)
    {
        await lifetime.CancelAsync();
        await pending;
    }
#endif

    public async ValueTask DisposeAsync()
    {
        if (disposed)
            return;
        disposed = true;
        await lifetime.CancelAsync();
        await pending;
        lifetime.Dispose();
    }

    private bool disposed;

    private NbtDocument.Tag? SelectedTag => (tags.SelectedItem as TagRow)?.Tag;

    private sealed record TagRow(NbtDocument.Tag Tag, string Kind)
    {
        public override string ToString() => $"{Tag.Name}  [{Kind}]";
    }
}
