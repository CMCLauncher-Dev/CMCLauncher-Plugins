#if WINUI
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using VisualElement = Microsoft.UI.Xaml.FrameworkElement;
using Automation = Microsoft.UI.Xaml.Automation.AutomationProperties;
using FontWeights = Microsoft.UI.Text.FontWeights;
#else
using Avalonia;
using Avalonia.Controls;
using VisualElement = Avalonia.Controls.Control;
using Avalonia.Layout;
using Automation = Avalonia.Automation.AutomationProperties;

#endif
using System.Runtime.CompilerServices;
using System.Text.Json;
using CMCLauncher.Plugin;

namespace AiLogAnalysis;

public sealed class Plugin : IPluginPageFactory<Control>
{
    private IPluginHost host = null!;

    public ValueTask InitializeAsync(IPluginHost host, CancellationToken cancellationToken)
    {
        this.host = host;
        return ValueTask.CompletedTask;
    }
    public ValueTask EnableAsync(CancellationToken cancellationToken) => ValueTask.CompletedTask;
    public ValueTask DisableAsync(CancellationToken cancellationToken) => ValueTask.CompletedTask;
    public ValueTask DisposeAsync() => ValueTask.CompletedTask;

    public Control CreatePage(CancellationToken cancellationToken) =>
        typeof(IPlugin).Assembly.GetType("CMCLauncher.Plugin.IPluginCrashLogPage") is null
            ? new AnalysisPage(host)
            : CreateCrashPage();

    // Keep the newer optional interface out of the factory method's JIT dependencies.
    [MethodImpl(MethodImplOptions.NoInlining)]
    private Control CreateCrashPage() => new CrashAnalysisPage(host);

    private sealed class CrashAnalysisPage(IPluginHost host) : AnalysisPage(host), IPluginCrashLogPage;
}

internal class AnalysisPage : UserControl, IPluginPage
{
    private readonly IPluginHost host;
    private readonly bool chinese;
    private readonly string configDirectory;
    private readonly TextBox endpoint = new();
    private readonly TextBox model = new();
#if WINUI
    private readonly PasswordBox key = new();
    private string KeyText { get => key.Password; set => key.Password = value; }
#else
    private readonly TextBox key = new() { PasswordChar = '●' };
    private string KeyText { get => key.Text ?? ""; set => key.Text = value; }
#endif
    private readonly TextBox log = new() { AcceptsReturn = true, Height = 210 };
    private readonly TextBox result = new() { AcceptsReturn = true, IsReadOnly = true, MinHeight = 120, MaxHeight = 420 };
    private readonly TextBlock status = new();
    private readonly TextBlock sourceInfo = new();
    private readonly TextBlock lengthInfo = new();
    private readonly TextBlock providerInfo = new();
    private readonly TextBlock resultHint = new();
    private readonly Button clearLog = new();
    private string? sourceName;
    private string? sourceText;
    private string? analyzedText;
    private readonly TextBlock settingsStatus = new();
    private readonly TextBlock pageTitle = new();
    private readonly Button settingsButton = new();
    private readonly Button saveSettings = new();
    private readonly Button testConnection = new();
    private readonly Button cancelSettings = new();
    private readonly StackPanel settings = new() { Spacing = 12 };
    private readonly StackPanel workspace = new() { Spacing = 18 };
    private bool settingsOpen;
    private readonly StackPanel resultSection = new() { Spacing = 10 };
    private readonly ProgressBar progress = new() { Height = 4, IsIndeterminate = true };
    private readonly Button import = new();
    private readonly Button analyze = new();
    private readonly Button cancel = new();
    private CancellationTokenSource? operation;
    private bool leaving;

    private sealed record ProviderSettings(string Endpoint, string Model);

    public AnalysisPage(IPluginHost host)
    {
        this.host = host;
        chinese = host.Language.StartsWith("zh", StringComparison.OrdinalIgnoreCase);
        configDirectory = Path.Combine(host.DataDirectory, "config");
        var settingsPath = Path.Combine(configDirectory, "provider.json");
        try
        {
            if (File.Exists(settingsPath) &&
                JsonSerializer.Deserialize<ProviderSettings>(File.ReadAllText(settingsPath)) is { } savedProvider)
            {
                endpoint.Text = savedProvider.Endpoint;
                model.Text = savedProvider.Model;
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException)
        {
            Status("无法读取已保存的服务设置。", "Could not read saved provider settings.");
        }

        endpoint.MaxLength = 2048;
        model.MaxLength = 256;
        key.MaxLength = 2048;
#if WINUI
        log.TextWrapping = result.TextWrapping = settingsStatus.TextWrapping = status.TextWrapping = TextWrapping.Wrap;
        endpoint.PlaceholderText = "https://provider.example/v1/chat/completions";
#else
        log.TextWrapping = result.TextWrapping = settingsStatus.TextWrapping = status.TextWrapping = global::Avalonia.Media.TextWrapping.Wrap;
        endpoint.Watermark = "https://provider.example/v1/chat/completions";
#endif

        sourceInfo.TextWrapping = lengthInfo.TextWrapping = providerInfo.TextWrapping =
            resultHint.TextWrapping = status.TextWrapping;
        sourceInfo.FontSize = lengthInfo.FontSize = providerInfo.FontSize = resultHint.FontSize = 13;

        var panel = new StackPanel { Spacing = 18, Margin = new Thickness(16, 12, 16, 24), MaxWidth = 980 };

        panel.Children.Add(SectionHeader(pageTitle, settingsButton));
        settingsButton.Click += (_, _) => ShowSettings(!settingsOpen);
        settings.Children.Add(Field(L("服务地址", "Provider URL"), endpoint));
        settings.Children.Add(Note(L("填写兼容 Chat Completions 的完整接口地址。",
            "Enter the full Chat Completions endpoint.")));
        var credentials = new Grid();
        credentials.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        credentials.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        var modelField = Field(L("模型 ID", "Model ID"), model);
        modelField.Margin = new Thickness(0, 0, 6, 0);
        var keyField = Field(L("API 密钥（可选）", "API key (optional)"), key);
        keyField.Margin = new Thickness(6, 0, 0, 0);
        Grid.SetColumn(keyField, 1);
        credentials.Children.Add(modelField);
        credentials.Children.Add(keyField);
        settings.Children.Add(credentials);
        settings.Children.Add(Note(L("密钥仅在当前页面会话中保留。", "The key is kept for this page only.")));

        var marker = Path.Combine(configDirectory, "prompt-on-crash");
        if (typeof(IPlugin).Assembly.GetType("CMCLauncher.Plugin.IPluginCrashLogPage") is not null)
        {
            var prompt = new CheckBox
            {
                Content = L("游戏崩溃后提示打开分析", "Offer to open analysis after a game crash"),
                IsChecked = File.Exists(marker),
            };
            var restoring = false;
            void SavePrompt(bool enabled)
            {
                if (restoring)
                    return;
                try
                {
                    if (enabled)
                    {
                        Directory.CreateDirectory(configDirectory);
                        using var file = File.Open(marker, FileMode.OpenOrCreate, FileAccess.Write);
                    }
                    else
                    {
                        if (File.Exists(marker))
                            File.Delete(marker);
                    }
                    Status("已保存崩溃提示设置。", "Crash prompt setting saved.");
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                {
                    restoring = true;
                    prompt.IsChecked = File.Exists(marker);
                    restoring = false;
                    Status("无法保存崩溃提示设置。", "Could not save the crash prompt setting.");
                }
            }
#if WINUI
            prompt.Checked += (_, _) => SavePrompt(true);
            prompt.Unchecked += (_, _) => SavePrompt(false);
#else
            prompt.IsCheckedChanged += (_, _) => SavePrompt(prompt.IsChecked == true);
#endif
            settings.Children.Add(prompt);
        }
        saveSettings.Content = L("保存设置", "Save settings");
        saveSettings.HorizontalAlignment = HorizontalAlignment.Left;
        saveSettings.Click += async (_, _) => await SaveSettingsAsync(settingsPath);
        testConnection.Content = L("测试连接", "Test connection");
        testConnection.Click += async (_, _) => await TestConnectionAsync();
        cancelSettings.Content = L("取消", "Cancel");
        cancelSettings.Click += (_, _) => operation?.Cancel();
        SetVisible(cancelSettings, false);
        var settingsActions = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        settingsActions.Children.Add(saveSettings);
        settingsActions.Children.Add(testConnection);
        settingsActions.Children.Add(cancelSettings);
        settings.Children.Add(settingsActions);
        settings.Children.Add(Note(L("测试会向所选模型发送一条固定消息。", "The test sends a fixed message to the selected model.")));
        settings.Children.Add(settingsStatus);
        SetVisible(settingsStatus, false);
        panel.Children.Add(settings);

        var review = new StackPanel { Spacing = 10 };
        import.Content = L("导入文件", "Import file");
        import.Click += async (_, _) => await ImportAsync();
        clearLog.Content = L("清空", "Clear");
        clearLog.Click += (_, _) =>
        {
            SetLog("", null);
            SetVisible(status, false);
            FocusField(log);
        };
        var logActions = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        logActions.Children.Add(import);
        logActions.Children.Add(clearLog);
        review.Children.Add(SectionHeader(L("日志预览", "Log preview"), logActions));
        review.Children.Add(Note(L("粘贴日志，或导入 .log、.txt 和 CMCLauncher 错误报告 ZIP。",
            "Paste a log or import a .log, .txt, or CMCLauncher report ZIP.")));
        Automation.SetName(log, L("日志预览", "Log preview"));
        review.Children.Add(sourceInfo);
        review.Children.Add(log);
        review.Children.Add(lengthInfo);
        review.Children.Add(providerInfo);
#if WINUI
        log.TextChanged += (_, _) => UpdateLogInfo();
#else
        log.PropertyChanged += (_, change) =>
        {
            if (change.Property == TextBox.TextProperty)
                UpdateLogInfo();
        };
#endif
        review.Children.Add(Note(L("发送前请检查预览并移除隐私信息。日志将发送到所配置的 AI 服务。",
            "Review the preview and remove private details before sending it to the configured AI provider.")));

        var actions = new StackPanel { Spacing = 8, Orientation = Orientation.Horizontal };
        analyze.Content = L("发送并分析", "Send and analyze");
        analyze.Click += async (_, _) => await AnalyzeAsync(settingsPath);
#if WINUI
        if (Application.Current.Resources.TryGetValue("AccentButtonStyle", out var accent) && accent is Style style)
            analyze.Style = style;
#else
        analyze.Classes.Add("accent");
#endif
        cancel.Content = L("取消", "Cancel");
        cancel.Click += (_, _) => operation?.Cancel();
        actions.Children.Add(analyze);
        actions.Children.Add(cancel);
        SetVisible(cancel, false);
        review.Children.Add(actions);
        SetVisible(progress, false);
        review.Children.Add(progress);
        review.Children.Add(status);
        SetVisible(status, !string.IsNullOrEmpty(status.Text));
        workspace.Children.Add(review);

        var copy = new Button { Content = L("复制结果", "Copy result") };
        if (host is IPluginClipboard clipboard)
            copy.Click += async (_, _) => await CopyResultAsync(clipboard);
        else
            SetVisible(copy, false);
        resultSection.Children.Add(SectionHeader(L("分析结果", "Analysis result"), copy));
        Automation.SetName(result, L("分析结果", "Analysis result"));
        resultSection.Children.Add(resultHint);
        resultSection.Children.Add(result);
        SetVisible(resultSection, false);
        workspace.Children.Add(resultSection);
        panel.Children.Add(workspace);
        Content = panel;
        ShowSettings(false);
        UpdateLogInfo();
    }

    private string L(string zh, string en) => chinese ? zh : en;
    private void Status(string zh, string en) => SetStatus(L(zh, en));

    private void SetStatus(string text)
    {
        var feedback = settingsOpen ? settingsStatus : status;
        feedback.Text = text;
        SetVisible(feedback, true);
    }

    private void ShowSettings(bool visible)
    {
        settingsOpen = visible;
        pageTitle.Text = visible ? L("AI 日志分析设置", "AI log analysis settings") : L("AI 日志分析", "AI Log Analysis");
        settingsButton.Content = visible ? L("返回分析", "Back to analysis") : L("设置", "Settings");
        SetVisible(settings, visible);
        SetVisible(workspace, !visible);
        if (!visible)
        {
            var modelId = model.Text?.Trim();
            providerInfo.Text = AnalysisClient.TryEndpoint(endpoint.Text ?? "", out var uri) && !string.IsNullOrEmpty(modelId)
                ? L($"发送至 {uri!.Authority} · {modelId}", $"Send to {uri!.Authority} · {modelId}")
                : L("请在右上角「设置」中配置 AI 服务。", "Configure an AI provider in Settings.");
        }
    }

    private void SetLog(string text, string? name)
    {
        sourceName = name;
        sourceText = text;
        analyzedText = null;
        SetVisible(resultSection, false);
        result.Text = "";
        log.Text = text;
        UpdateLogInfo();
    }

    private void UpdateLogInfo()
    {
        var preview = log.Text ?? "";
        var hasLog = !string.IsNullOrWhiteSpace(preview);
        sourceInfo.Text = sourceName is { } name
            ? preview == sourceText ? name : L($"{name}（已编辑）", $"{name} (edited)")
            : L("手动输入", "Manual input");
        SetVisible(sourceInfo, hasLog);
        SetVisible(clearLog, hasLog);
        clearLog.IsEnabled = operation is null && !leaving;
        lengthInfo.Text = preview.Length > AnalysisClient.LogLimit
            ? L($"{preview.Length:N0} 字符 · 发送前会截取末尾最多 {AnalysisClient.LogLimit:N0} 字符供确认",
                $"{preview.Length:N0} characters · review the last {AnalysisClient.LogLimit:N0} characters before sending")
            : L($"{preview.Length:N0} / {AnalysisClient.LogLimit:N0} 字符",
                $"{preview.Length:N0} / {AnalysisClient.LogLimit:N0} characters");
        SetVisible(lengthInfo, hasLog);
        resultHint.Text = L("日志已编辑，此结果对应上一次发送的内容。", "The log changed. This result is for the last submission.");
        SetVisible(resultHint, analyzedText is not null && preview != analyzedText);
    }

    private TextBlock Note(string text) =>
        new() { Text = text, TextWrapping = status.TextWrapping, FontSize = 13, Opacity = 0.85 };

    private static StackPanel Field(string label, Control input)
    {
        Automation.SetName(input, label);
        var field = new StackPanel { Spacing = 5 };
        field.Children.Add(new TextBlock { Text = label });
        field.Children.Add(input);
        return field;
    }

    private static Grid SectionHeader(string title, VisualElement action) =>
        SectionHeader(new TextBlock { Text = title }, action);

    private static Grid SectionHeader(TextBlock title, VisualElement action)
    {
        var header = new Grid();
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        header.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        title.FontSize = 19;
#if WINUI
        title.FontWeight = FontWeights.SemiBold;
#else
        title.FontWeight = global::Avalonia.Media.FontWeight.SemiBold;
#endif
        title.VerticalAlignment = VerticalAlignment.Center;
        header.Children.Add(title);
        Grid.SetColumn(action, 1);
        header.Children.Add(action);
        return header;
    }

    private static void SetVisible(VisualElement control, bool visible)
    {
#if WINUI
        control.Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
#else
        control.IsVisible = visible;
#endif
    }

    private static void FocusField(Control control)
    {
#if WINUI
        control.Focus(FocusState.Programmatic);
#else
        control.Focus();
#endif
    }

    private async Task CopyResultAsync(IPluginClipboard clipboard)
    {
        try
        {
            await clipboard.CopyTextAsync(result.Text ?? "");
            Status("已复制分析结果。", "Analysis copied.");
        }
        catch (Exception error) when (error is IOException or InvalidOperationException or UnauthorizedAccessException)
        {
            Status("无法复制分析结果。", "Could not copy the analysis.");
        }
    }

    public void LoadCrashLog(string text)
    {
        SetLog(AnalysisClient.Prepare(text), L("本次崩溃日志", "Current crash log"));
        Status("已载入本次崩溃日志，请检查后再发送。", "Crash log loaded. Review it before sending.");
    }

    private async Task ImportAsync()
    {
        if (host is not IPluginFilePicker picker)
            return;
        await RunAsync(async token =>
        {
            var path = await picker.PickFileAsync(token);
            if (path is null)
                return;
            if (Path.GetExtension(path).ToLowerInvariant() is not (".log" or ".txt" or ".zip"))
            {
                Status("请选择 .log、.txt 或 .zip 文件。", "Choose a .log, .txt, or .zip file.");
                return;
            }
            SetLog(await AnalysisClient.ReadLogAsync(path, token), Path.GetFileName(path));
            Status("日志已载入，请检查预览。", "Log loaded. Review the preview.");
        }, "无法读取日志或错误报告。", "Could not read the log or error report.");
    }

    private bool TryProvider(out Uri? uri, out string selectedModel)
    {
        selectedModel = model.Text?.Trim() ?? "";
        if (!AnalysisClient.TryEndpoint(endpoint.Text ?? "", out uri))
        {
            ShowSettings(true);
            FocusField(endpoint);
            Status("请输入完整的 HTTPS 服务地址。本机服务也可使用 HTTP。",
                "Enter the full HTTPS endpoint. HTTP is also supported for loopback services.");
            return false;
        }
        if (selectedModel.Length == 0)
        {
            ShowSettings(true);
            FocusField(model);
            Status("请输入模型 ID。", "Enter a model ID.");
            return false;
        }
        return true;
    }

    private async Task SaveSettingsAsync(string settingsPath)
    {
        if (!TryProvider(out var uri, out var selectedModel))
            return;
        await RunAsync(async token =>
        {
            await SaveProviderAsync(settingsPath, uri!, selectedModel, token);
            Status("已保存服务地址和模型。", "Provider URL and model saved.");
        }, "无法保存服务地址和模型。", "Could not save the provider URL and model.");
    }

    private async Task SaveProviderAsync(string settingsPath, Uri uri, string selectedModel, CancellationToken token)
    {
        Directory.CreateDirectory(configDirectory);
        var temporary = settingsPath + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            await File.WriteAllTextAsync(temporary,
                JsonSerializer.Serialize(new ProviderSettings(uri.AbsoluteUri, selectedModel)), token);
            token.ThrowIfCancellationRequested();
            File.Move(temporary, settingsPath, overwrite: true);
        }
        finally { File.Delete(temporary); }
    }

    private bool TryApiKey(out string apiKey)
    {
        apiKey = KeyText.Trim();
        if (!apiKey.Any(char.IsControl))
            return true;
        ShowSettings(true);
        FocusField(key);
        Status("API 密钥包含无效字符。", "The API key contains invalid characters.");
        return false;
    }

    private async Task TestConnectionAsync()
    {
        if (!TryProvider(out var uri, out var selectedModel) || !TryApiKey(out var apiKey))
            return;

        Status("正在测试连接…", "Testing connection…");
        await RunAsync(async token =>
        {
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
            timeout.CancelAfter(TimeSpan.FromSeconds(20));
            try
            {
                await AnalysisClient.TestConnectionAsync(uri!, selectedModel, apiKey, timeout.Token);
                token.ThrowIfCancellationRequested();
                Status("连接成功，模型已返回有效回复。", "Connection successful. The model returned a valid reply.");
            }
            catch (OperationCanceledException) when (!token.IsCancellationRequested && timeout.IsCancellationRequested)
            {
                Status("连接测试超时。", "Connection test timed out.");
            }
        }, "连接测试失败，请检查服务地址或响应格式。", "Connection test failed. Check the provider URL and response format.");
    }

    private async Task AnalyzeAsync(string settingsPath)
    {
        if (!TryProvider(out var uri, out var selectedModel))
            return;
        var preview = log.Text ?? "";
        var text = AnalysisClient.Prepare(preview);
        if (string.IsNullOrWhiteSpace(text))
        {
            FocusField(log);
            Status("请导入或粘贴日志。", "Import or paste a log.");
            return;
        }
        if (!string.Equals(text, log.Text, StringComparison.Ordinal))
        {
            log.Text = text;
            Status("已更新发送预览，请检查后再点一次「发送并分析」。",
                "The outgoing preview was updated. Review it, then select Send and analyze again.");
            return;
        }

        if (!TryApiKey(out var apiKey))
            return;
        analyzedText = null;
        SetVisible(resultSection, false);
        result.Text = "";
        SetVisible(progress, true);
        Status("正在分析日志…", "Analyzing log…");
        await RunAsync(async token =>
        {
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
            timeout.CancelAfter(TimeSpan.FromSeconds(90));
            try
            {
                var analysis = await AnalysisClient.AnalyzeAsync(uri!, selectedModel, apiKey, text,
                    chinese ? "Simplified Chinese" : "English", timeout.Token);
                token.ThrowIfCancellationRequested();
                result.Text = analysis;
                analyzedText = text;
                UpdateLogInfo();
                SetVisible(resultSection, true);
            }
            catch (OperationCanceledException) when (!token.IsCancellationRequested && timeout.IsCancellationRequested)
            {
                Status("AI 服务响应超时。", "The AI provider timed out.");
                return;
            }

            try
            {
                await SaveProviderAsync(settingsPath, uri!, selectedModel, token);
                Status("分析完成。", "Analysis complete.");
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                Status("分析完成，但无法保存服务地址和模型。", "Analysis complete. Could not save the provider URL and model.");
            }
        }, "分析失败，请检查服务地址、模型和密钥。", "Analysis failed. Check the provider URL, model, and key.");
        SetVisible(progress, false);
    }

    private async Task RunAsync(Func<CancellationToken, Task> action, string errorZh, string errorEn)
    {
        if (operation is not null || leaving)
            return;
        using var current = new CancellationTokenSource();
        operation = current;
        analyze.IsEnabled = import.IsEnabled = saveSettings.IsEnabled = testConnection.IsEnabled = settingsButton.IsEnabled = false;
        endpoint.IsEnabled = model.IsEnabled = key.IsEnabled = false;
        log.IsReadOnly = true;
        clearLog.IsEnabled = false;
        SetVisible(cancel, true);
        SetVisible(cancelSettings, true);
        try { await action(current.Token); }
        catch (OperationCanceledException) when (current.IsCancellationRequested)
        {
            if (!leaving)
                Status("已取消。", "Canceled.");
        }
        catch (HttpRequestException error) when (error.StatusCode is { } code)
        {
            if (code is System.Net.HttpStatusCode.Unauthorized or System.Net.HttpStatusCode.Forbidden)
            {
                ShowSettings(true);
                SetStatus(L("服务拒绝了请求，请检查 API 密钥及模型权限。",
                    "The provider denied access. Check the API key and model permissions.") + $" (HTTP {(int)code})");
            }
            else
            {
                var detail = code switch
                {
                    System.Net.HttpStatusCode.NotFound => L("服务地址或模型不存在。", "The endpoint or model was not found."),
                    System.Net.HttpStatusCode.TooManyRequests => L("服务限流或配额不足，请检查用量后重试。",
                        "The provider is rate-limiting requests or has insufficient quota. Check usage and retry."),
                    _ => L(errorZh, errorEn),
                };
                SetStatus(detail + $" (HTTP {(int)code})");
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidDataException
            or HttpRequestException or JsonException or FormatException or ArgumentException or InvalidOperationException)
        {
            Status(errorZh, errorEn);
        }
        finally
        {
            operation = null;
            analyze.IsEnabled = import.IsEnabled = saveSettings.IsEnabled = testConnection.IsEnabled = settingsButton.IsEnabled = !leaving;
            endpoint.IsEnabled = model.IsEnabled = key.IsEnabled = !leaving;
            log.IsReadOnly = leaving;
            clearLog.IsEnabled = !leaving;
            SetVisible(cancel, false);
            SetVisible(cancelSettings, false);
        }
    }

    public ValueTask EnterAsync(CancellationToken cancellationToken) => ValueTask.CompletedTask;
    public ValueTask LeaveAsync(CancellationToken cancellationToken) => DisposeAsync();
    public ValueTask DisposeAsync()
    {
        leaving = true;
        operation?.Cancel();
        KeyText = "";
        return ValueTask.CompletedTask;
    }
}
