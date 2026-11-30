namespace ExamplePluginWinUI.Core;

// Called on the UI thread by both preview adapters.
public sealed class PageSession(PreviewContext context) : IAsyncDisposable
{
    private readonly Session session = new(context);
    private CancellationTokenSource? operation;
    private Task pending = Task.CompletedTask;
    private bool disposed;

    public Task ReadAsync(Action<string> showValue, Action<string> showStatus,
        CancellationToken cancellationToken = default) =>
        StartAsync(async token => showValue(await session.ReadAsync(token)), showStatus, cancellationToken);

    public Task SaveAsync(string text, Action<string> showStatus) =>
        StartAsync(token => session.SaveAsync(text, token), showStatus);

    public Task RunAsync(Action<string> showStatus) =>
        StartAsync(session.RunAsync, showStatus);

    public void Cancel() => operation?.Cancel();

    public async Task LeaveAsync()
    {
        Cancel();
        await pending;
    }

    private Task StartAsync(Func<CancellationToken, Task> action, Action<string> showStatus,
        CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        if (disposed || !pending.IsCompleted)
            return Task.CompletedTask;

        pending = ExecuteAsync(action, showStatus, cancellationToken);
        return pending;
    }

    private async Task ExecuteAsync(Func<CancellationToken, Task> action, Action<string> showStatus,
        CancellationToken cancellationToken)
    {
        using var request = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        operation = request;
        showStatus("Working…");
        try
        {
            await action(request.Token);
            showStatus("Done");
        }
        catch (OperationCanceledException) when (request.IsCancellationRequested)
        {
            showStatus("Canceled");
        }
        catch (Exception error)
        {
            context.Log($"ExamplePluginWinUI operation failed ({error.GetType().Name}).");
            showStatus("Operation failed");
        }
        finally
        {
            operation = null;
        }
    }

    public async ValueTask DisposeAsync()
    {
        if (disposed)
            return;
        disposed = true;
        await LeaveAsync();
        await session.DisposeAsync();
    }
}
