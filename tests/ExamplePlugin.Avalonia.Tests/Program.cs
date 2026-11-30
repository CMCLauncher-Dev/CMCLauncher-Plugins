using System.Runtime.Loader;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
#if CMC_PLUGIN_HOST
using CMCLauncher.Plugin;
#endif

AppBuilder.Configure<Application>().UseHeadless(new AvaloniaHeadlessPlatformOptions()).SetupWithoutStarting();
var path = Environment.GetEnvironmentVariable("CMC_DIRECT_DLL") is { } directDll
    ? Path.GetFullPath(directDll)
    : Path.Combine(AppContext.BaseDirectory, "ExamplePlugin.Avalonia.dll");
var assemblyName = Path.GetFileNameWithoutExtension(path);
var loadContext = new PreviewLoadContext(path);
var directory = Directory.CreateTempSubdirectory();
try
{
    var assembly = loadContext.LoadFromAssemblyPath(path);
    var entry = assembly.GetType($"{assemblyName}.Plugin", throwOnError: true)!;
    var host = new ContentControl();
#if CMC_PLUGIN_HOST
    var plugin = (IPluginPageFactory<Control>)Activator.CreateInstance(entry)!;
    plugin.InitializeAsync(new TestHost(directory.FullName), CancellationToken.None).GetAwaiter().GetResult();
    plugin.EnableAsync(CancellationToken.None).GetAwaiter().GetResult();
    var page = (UserControl)plugin.CreatePage(CancellationToken.None);
    host.Content = page;
    ((IPluginPage)page).EnterAsync(CancellationToken.None).GetAwaiter().GetResult();
#else
    var createPage = entry.GetMethod("CreatePage")!;
    var contextType = createPage.GetParameters()[0].ParameterType;
    if (AssemblyLoadContext.GetLoadContext(contextType.Assembly) != loadContext)
        throw new InvalidOperationException("Expected plugin-private Core assembly");
    var context = Activator.CreateInstance(contextType, directory.FullName, "0.1.0-alpha.1",
        (Action<string>)Console.WriteLine);
    var page = (UserControl)createPage.Invoke(Activator.CreateInstance(entry), [context])!;
    host.Content = page;
    var enter = (Task)page.GetType().GetMethod("EnterAsync")!.Invoke(page, [CancellationToken.None])!;
    enter.GetAwaiter().GetResult(); // No config exists, so this completes synchronously.
#endif
    var panel = (StackPanel)page.Content!;
    if (host.Content != page || (panel.Children[0] is not TextBlock heading || heading.Text?.EndsWith(" 0.1.0-alpha.1") != true)
        || panel.Children[1] is not TextBox)
        throw new InvalidOperationException("The preview page could not be embedded.");
    host.Content = null;
#if CMC_PLUGIN_HOST
    ((IPluginPage)page).LeaveAsync(CancellationToken.None).GetAwaiter().GetResult();
#endif
    ((IAsyncDisposable)page).DisposeAsync().AsTask().GetAwaiter().GetResult();
#if CMC_PLUGIN_HOST
    plugin.DisableAsync(CancellationToken.None).GetAwaiter().GetResult();
    plugin.DisposeAsync().GetAwaiter().GetResult();
    Console.WriteLine("Avalonia headless embedding through the local launcher contract passed");
#else
    Console.WriteLine("Avalonia dynamic load and headless embedding passed");
#endif
}
finally
{
    loadContext.Unload();
    directory.Delete(recursive: true);
}

sealed class PreviewLoadContext(string path) : AssemblyLoadContext(isCollectible: true)
{
    private readonly AssemblyDependencyResolver resolver = new(path);

    protected override System.Reflection.Assembly? Load(System.Reflection.AssemblyName name)
    {
        // The host owns UI types. Project-owned dependencies resolve inside the plugin context.
        if (name.Name == "CMCLauncher.Plugin.Abstractions"
            || name.Name?.StartsWith("Avalonia", StringComparison.Ordinal) == true)
            return null;
        var location = resolver.ResolveAssemblyToPath(name);
        return location is null ? null : LoadFromAssemblyPath(location);
    }
}

#if CMC_PLUGIN_HOST
sealed class TestHost(string dataDirectory) : IPluginHost
{
    public string PluginId => "example-plugin";
    public string PluginVersion => "0.1.0-alpha.1";
    public string DataDirectory => dataDirectory;
    public string LauncherVersion => "1.0.5";
    public string Language => "en-US";
    public string Theme => "Light";
    public event EventHandler? AppearanceChanged { add { } remove { } }
    public void Log(string message) => Console.WriteLine(message);
    public void GoBack() => throw new NotSupportedException();
    public void Notify(string message) => throw new NotSupportedException();
    public ValueTask<bool> ConfirmAsync(string title, string message, CancellationToken cancellationToken) =>
        throw new NotSupportedException();
}
#endif
