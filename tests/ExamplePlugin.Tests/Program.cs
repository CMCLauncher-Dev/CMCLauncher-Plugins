using ExamplePlugin.Core;

var directory = Directory.CreateTempSubdirectory();
try
{
    var logs = new List<string>();
    var context = new PreviewContext(directory.FullName, "0.1.0-alpha.1", logs.Add);
    await using (var writer = new Session(context))
    {
        Assert(await writer.ReadAsync() == "", "missing config");
        await writer.SaveAsync("example");
        using var cancellation = new CancellationTokenSource(TimeSpan.FromMilliseconds(10));
        try
        {
            await writer.RunAsync(cancellation.Token);
            throw new InvalidOperationException("Task ignored cancellation");
        }
        catch (OperationCanceledException) when (cancellation.IsCancellationRequested) { }
    }
    await using (var reader = new Session(context))
        Assert(await reader.ReadAsync() == "example", "config persisted across sessions");

    var page = new PageSession(context);
    var status = "";
    var pending = page.RunAsync(message => status = message);
    await page.DisposeAsync();
    Assert(pending.IsCompletedSuccessfully && status == "Canceled", "disposal canceled and drained");
    Assert(logs.Count == 1 && !logs[0].Contains("example", StringComparison.Ordinal),
        "only saved-config log, without input");
    Console.WriteLine("Core preview tests passed");
}
finally
{
    directory.Delete(recursive: true);
}

static void Assert(bool condition, string name)
{
    if (!condition)
        throw new InvalidOperationException($"Failed: {name}");
}
