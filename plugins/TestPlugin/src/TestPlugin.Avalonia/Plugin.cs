using Avalonia.Controls;
using TestPlugin.Core;
#if CMC_PLUGIN_HOST
using CMCLauncher.Plugin;
#endif

namespace TestPlugin.Avalonia;

#if CMC_PLUGIN_HOST
public sealed class Plugin : IPluginPageFactory<Control>
{
    private PreviewContext? context;
    private bool enabled;

    public ValueTask InitializeAsync(IPluginHost host, CancellationToken cancellationToken)
    {
        cancellationToken.ThrowIfCancellationRequested();
        context = new PreviewContext(host.DataDirectory, host.PluginVersion, host.Log);
        return ValueTask.CompletedTask;
    }

    public ValueTask EnableAsync(CancellationToken cancellationToken)
    {
        cancellationToken.ThrowIfCancellationRequested();
        enabled = context is not null;
        if (!enabled)
            throw new InvalidOperationException("Initialize the plugin before enabling it.");
        return ValueTask.CompletedTask;
    }

    public Control CreatePage(CancellationToken cancellationToken)
    {
        cancellationToken.ThrowIfCancellationRequested();
        if (!enabled || context is null)
            throw new InvalidOperationException("Enable the plugin before creating a page.");
        return new PluginPage(context);
    }

    public ValueTask DisableAsync(CancellationToken cancellationToken)
    {
        enabled = false;
        return ValueTask.CompletedTask;
    }

    public ValueTask DisposeAsync()
    {
        enabled = false;
        context = null;
        return ValueTask.CompletedTask;
    }
}
#else
public sealed class Plugin
{
    public Control CreatePage(PreviewContext context) => new PluginPage(context);
}
#endif

public sealed class PluginPage : UserControl, IAsyncDisposable
#if CMC_PLUGIN_HOST
    , IPluginPage
#endif
{
    private readonly PageSession session;
    private readonly TextBox input = new() { Watermark = "Plugin configuration" };
    private readonly TextBlock status = new();

    public PluginPage(PreviewContext context)
    {
        session = new PageSession(context);
        var save = new Button { Content = "Save" };
        var run = new Button { Content = "Run async task" };
        var cancel = new Button { Content = "Cancel" };
        save.Click += async (_, _) => await session.SaveAsync(input.Text ?? "", ShowStatus);
        run.Click += async (_, _) => await session.RunAsync(ShowStatus);
        cancel.Click += (_, _) => session.Cancel();
        Content = new StackPanel
        {
            Spacing = 10,
            Children =
            {
                new TextBlock { Text = $"Test Plugin {context.Version}" },
                input, save, run, cancel, status, new TextBlock { Text = "Embedded test page loaded" }
            }
        };
    }

    public Task EnterAsync(CancellationToken cancellationToken = default) =>
        session.ReadAsync(value => input.Text = value, ShowStatus, cancellationToken);

#if CMC_PLUGIN_HOST
    ValueTask IPluginPage.EnterAsync(CancellationToken cancellationToken) => new(EnterAsync(cancellationToken));

    async ValueTask IPluginPage.LeaveAsync(CancellationToken cancellationToken)
    {
        await LeaveAsync();
        cancellationToken.ThrowIfCancellationRequested();
    }
#endif
    public Task LeaveAsync() => session.LeaveAsync();
    public ValueTask DisposeAsync() => session.DisposeAsync();

    private void ShowStatus(string message) => status.Text = message;
}
