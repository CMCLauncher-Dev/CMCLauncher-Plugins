using System.Text.Json;

namespace ExamplePluginWinUI.Core;

// Repository-local adapter used by the preview and tests.
public sealed record PreviewContext(string DataDirectory, string Version, Action<string> Log);

public sealed class Session(PreviewContext context) : IAsyncDisposable
{
    private readonly CancellationTokenSource lifetime = new();
    private readonly SemaphoreSlim storage = new(1);
    private string ConfigPath => Path.Combine(context.DataDirectory, "config.json");
    public string Version => context.Version;

    public async Task<string> ReadAsync(CancellationToken cancellationToken = default)
    {
        using var linked = CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token, cancellationToken);
        await storage.WaitAsync(linked.Token);
        try
        {
            if (!File.Exists(ConfigPath))
                return "";
            await using var stream = File.OpenRead(ConfigPath);
            return await JsonSerializer.DeserializeAsync<string>(stream, cancellationToken: linked.Token) ?? "";
        }
        finally
        {
            storage.Release();
        }
    }

    public async Task SaveAsync(string value, CancellationToken cancellationToken = default)
    {
        using var linked = CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token, cancellationToken);
        await storage.WaitAsync(linked.Token);
        var temp = ConfigPath + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            Directory.CreateDirectory(context.DataDirectory);
            await using (var stream = File.Create(temp))
                await JsonSerializer.SerializeAsync(stream, value, cancellationToken: linked.Token);
            linked.Token.ThrowIfCancellationRequested();
            File.Move(temp, ConfigPath, overwrite: true);
            context.Log("ExamplePluginWinUI saved configuration.");
        }
        finally
        {
            try { File.Delete(temp); }
            finally { storage.Release(); }
        }
    }

    public async Task RunAsync(CancellationToken cancellationToken)
    {
        using var linked = CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token, cancellationToken);
        await Task.Delay(TimeSpan.FromSeconds(3), linked.Token);
        context.Log("ExamplePluginWinUI completed its background operation.");
    }

    // The page adapter drains outstanding operations before disposing the session.
    public async ValueTask DisposeAsync()
    {
        await lifetime.CancelAsync();
        lifetime.Dispose();
        storage.Dispose();
    }
}
