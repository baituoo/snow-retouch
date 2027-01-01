using System;
using System.Collections.Generic;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class Program {
    public static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    public static readonly string Runtime = Path.Combine(Root, "runtime");
#if SNAP_TEST
    public static readonly string Profile = Path.Combine(Root, "build", "StudioEdge");
#elif QA
    public static readonly string Profile = QAProfile();
    static string QAProfile() {
        string run = Environment.GetEnvironmentVariable("SNOW_QA_RUN") ?? "";
        if (run.Length > 64 || run.Any(ch => !Char.IsLetterOrDigit(ch) && ch!='-' && ch!='_'))
            throw new ArgumentException("Invalid QA directory");
        return Path.Combine(Root, "build", "StudioQA" + run);
    }
#elif PREVIEW
    public static readonly string Profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SnowRetouchPreview");
#elif STUDY
    public static readonly string Profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SnowRetouchStudy");
#elif DISTRIBUTION
    public static readonly string Profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SnowRetouchDesktop");
#else
    public static readonly string Profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SnowRetouch");
#endif
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)]
    private static extern bool SetDllDirectory(string directory);
    [DllImport("user32.dll")]
    private static extern bool SetProcessDpiAwarenessContext(IntPtr mode);

    [STAThread]
    static void Main(string[] args) {
        SetDllDirectory(Runtime);
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs e) {
            string lib = new AssemblyName(e.Name).Name;
            if (lib == "Microsoft.Web.WebView2.Core" || lib == "Microsoft.Web.WebView2.WinForms")
                return Assembly.LoadFrom(Path.Combine(Runtime, lib + ".dll"));
            return null;
        };
        try {
            try { SetProcessDpiAwarenessContext(new IntPtr(-4)); } catch (EntryPointNotFoundException) {}
            Directory.CreateDirectory(Profile);
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Studio(args));
        } catch (Exception e) {
            MessageBox.Show("启动失败，请确认应用文件夹完整且已安装 Microsoft Edge WebView2。\n" + e.Message, "像素雪糕");
        }
    }
}

internal sealed class Studio : SnapFrame {
    readonly WebView2 page = new WebView2();
    readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 67108864 };
    readonly string[] arguments;
    readonly Process worker = new Process();
    readonly BlockingCollection<string> requests = new BlockingCollection<string>();
    Task writer;
    bool closing, exporting;
    string source;
#if QA
    protected override bool ShowWithoutActivation { get { return true; } }
#endif

    public Studio(string[] args) {
        arguments = args.Where(p => File.Exists(p) || Directory.Exists(p)).Select(Path.GetFullPath).ToArray();
#if STUDY
        Text = "像素雪糕 · 学习版";
#else
        Text = "像素雪糕  ·  本地人像精修";
#endif
        BackColor = Color.FromArgb(20, 20, 20);
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.None;
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        Size = new Size((int)(area.Width*.94), (int)(area.Height*.94));
        WindowState = FormWindowState.Maximized;
#if SNAP_TEST
        Text = "像素雪糕 · 贴靠测试";
        // Test only our own window. No desktop capture, hooks or simulated input.
        EventHandler logBounds = delegate {
            if (!IsHandleCreated) return;
            File.AppendAllText(Path.Combine(Program.Root, "build", "snap-log.txt"),
                DateTime.Now.ToString("HH:mm:ss.fff") + " " + WindowState + " " + Bounds +
                " client " + RectangleToScreen(ClientRectangle) +
                " work " + Screen.FromControl(this).WorkingArea + Environment.NewLine);
        };
        Shown += logBounds;
        ResizeEnd += logBounds;
        SizeChanged += logBounds;
#endif
#if QA
        ShowInTaskbar = false;
        Opacity = 0.01;
        WindowState = FormWindowState.Normal;
        Size = new Size(1460, 940);
#endif
        page.Dock = DockStyle.Fill;
        page.DefaultBackgroundColor = BackColor;
        Controls.Add(page);
        Shown += Launch;
        FormClosing += OnClosingStudio;
    }

    async void Launch(object sender, EventArgs e) {
        try {
            worker.StartInfo = new ProcessStartInfo {
                FileName = Path.Combine(Program.Runtime, "python.exe"),
                Arguments = "-B -u -X utf8 app/worker.py",
                WorkingDirectory = Program.Root,
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = new UTF8Encoding(false), StandardErrorEncoding = new UTF8Encoding(false)
            };
            if (Environment.GetCommandLineArgs().Contains("--cpu")) worker.StartInfo.EnvironmentVariables["SNOW_CPU"] = "1";
            worker.StartInfo.EnvironmentVariables["SNOW_PROFILE"] = Program.Profile;
            worker.StartInfo.EnvironmentVariables["MPLCONFIGDIR"] = Path.Combine(Program.Profile, "fonts");
            worker.ErrorDataReceived += delegate(object s, DataReceivedEventArgs a) {
#if QA
                if (a.Data != null) File.AppendAllText(Path.Combine(Program.Root,"build","worker-test.log"),a.Data + "\n");
#endif
            };
            worker.Start();
            worker.BeginErrorReadLine();
            // A large project save may exceed the pipe buffer while inference is running.
            // Preserve request order without blocking the window thread.
            writer = Task.Factory.StartNew(delegate {
                try {
                    using (var stdin = new StreamWriter(worker.StandardInput.BaseStream, new UTF8Encoding(false)) { AutoFlush = true })
                        foreach (var line in requests.GetConsumingEnumerable()) stdin.WriteLine(line);
                } catch (IOException) {} catch (ObjectDisposedException) {}
            }, TaskCreationOptions.LongRunning);
#if QA
            Environment.SetEnvironmentVariable("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--remote-debugging-port=19765");
#endif
            var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Program.Profile, "WebView"));
            await page.EnsureCoreWebView2Async(env);
            var web = page.CoreWebView2;
            web.Settings.AreDefaultContextMenusEnabled = false;
            web.Settings.IsStatusBarEnabled = false;
            web.Settings.IsZoomControlEnabled = false;
            try { web.Settings.IsPinchZoomEnabled = false; } catch (NotImplementedException) {}
            web.Settings.IsSwipeNavigationEnabled = false;
            web.Settings.AreBrowserAcceleratorKeysEnabled = false;
            try { web.Settings.IsNonClientRegionSupportEnabled = true; } catch (NotImplementedException) {}
#if !QA
            web.Settings.AreDevToolsEnabled = false;
#endif
            web.WebMessageReceived += Receive;
            web.NewWindowRequested += (s, a) => a.Handled = true;
            source = new Uri(Path.Combine(Program.Root, "app", "index.html")).AbsoluteUri;
            web.NavigationStarting += (s,a) => { if (!SamePage(a.Uri)) a.Cancel = true; };
            web.Navigate(source);
            while (!closing) {
                string line = await worker.StandardOutput.ReadLineAsync();
                if (line == null) break;
                if (line.StartsWith("{") && !closing) web.PostWebMessageAsJson(line);
            }
            if (!closing) web.PostWebMessageAsJson(json.Serialize(new { stopped=true, error="处理引擎已退出。请重新打开像素雪糕，或用 CPU 模式启动。" }));
        } catch (Exception err) {
            if (!closing) {
#if QA
                File.WriteAllText(Path.Combine(Program.Root, "build", "launch-test.log"), err.ToString());
                Close();
#else
                MessageBox.Show("无法启动本地编辑器。\n" + err.Message, Text);
                Close();
#endif
            }
        }
    }

    bool SamePage(string url) {
        return new Uri(url).Equals(new Uri(source));
    }

    void OnClosingStudio(object sender, FormClosingEventArgs e) {
        if (exporting && MessageBox.Show("照片正在导出，退出将中止剩余任务。确认退出？", Text,
            MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) {
            e.Cancel = true;
            return;
        }
        closing = true;
        if (writer != null && !requests.IsAddingCompleted) {
            requests.Add("{\"op\":\"shutdown\"}");
            requests.CompleteAdding();
            writer.Wait(1500);
        }
    }

    void Receive(object sender, CoreWebView2WebMessageReceivedEventArgs e) {
        if (closing || !SamePage(e.Source)) return;
        string text = e.WebMessageAsJson;
        object id = null;
        try {
            var request = json.Deserialize<Dictionary<string,object>>(text);
            id = request["id"];
            object result;
            switch ((string)request["op"]) {
#if QA
                case "frameCheck":
                    result = FrameCheck.Run(this, page, (string)request["action"]);
                    break;
#endif
                case "window":
                    var action = (string)request["action"];
                    if (action == "close") { BeginInvoke(new Action(Close)); return; }
                    if (action == "geometry") {
                        var button = Rectangle.FromLTRB(Convert.ToInt32(request["left"]), Convert.ToInt32(request["top"]),
                            Convert.ToInt32(request["right"]), Convert.ToInt32(request["bottom"]));
                        button.Offset(page.Left, page.Top);
                        SetMaximizeButton(button, Convert.ToInt32(request["width"]));
                    }
                    if (action == "minimize") WindowState = FormWindowState.Minimized;
                    if (action == "maximize") {
                        WindowState = WindowState == FormWindowState.Normal ? FormWindowState.Maximized : FormWindowState.Normal;
                    }
                    result = WindowState == FormWindowState.Maximized;
                    break;
                case "pick":
                case "pickReference":
                case "pickWatermark":
#if QA
                    var qaFiles = Path.Combine(Program.Profile, (string)request["op"]+".txt");
                    if (File.Exists(qaFiles)) { result = File.ReadAllLines(qaFiles); break; }
#endif
                    using (var dialog = new OpenFileDialog()) {
                        bool watermark = (string)request["op"] == "pickWatermark";
                        dialog.Title = watermark ? "选择水印图片" : (string)request["op"] == "pick" ? "导入照片" : "选择参考照片";
                        dialog.Multiselect = (string)request["op"] == "pick";
                        dialog.Filter = "照片与相机 RAW|*.jpg;*.jpeg;*.png;*.webp;*.bmp;*.tif;*.tiff;*.heic;*.heif;*.cr2;*.cr3;*.arw;*.dng;*.nef;*.nrw;*.raf;*.rw2;*.orf;*.pef;*.srw|全部文件|*.*";
                        if (watermark) dialog.Filter = "水印图片|*.png;*.webp;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp";
                        dialog.RestoreDirectory = true;
                        result = dialog.ShowDialog(this) == DialogResult.OK ? dialog.FileNames : new string[0];
                    }
                    break;
                case "folder":
#if QA
                    var qaFolder = Path.Combine(Program.Profile, "folder.txt");
                    if (File.Exists(qaFolder)) { result = File.ReadAllText(qaFolder).Trim(); break; }
#endif
                    result = FolderPicker.Choose(Handle, (string)request["label"]);
                    break;
                case "args":
                    result = arguments;
                    break;
                case "drop":
                    result = e.AdditionalObjects.OfType<CoreWebView2File>().Select(f => f.Path).ToArray();
                    break;
                case "exporting":
                    exporting = (bool)request["active"];
                    result = true;
                    break;
                case "showFolder":
                    string location = Path.GetFullPath((string)request["folder"]);
                    if (!Directory.Exists(location)) throw new IOException("未找到导出目录");
                    Process.Start(new ProcessStartInfo("explorer.exe", "\"" + location + "\"") { UseShellExecute=false });
                    result = true;
                    break;
                default:
                    if (worker.HasExited) throw new IOException("本地处理引擎已停止，请重新打开应用。");
                    requests.Add(text);
                    return;
            }
            page.CoreWebView2.PostWebMessageAsJson(json.Serialize(new { id=id, data=result }));
        } catch (Exception err) {
            page.CoreWebView2.PostWebMessageAsJson(json.Serialize(new { id=id, error=err.Message }));
        }
    }
}

internal static class FolderPicker {
    [ComImport, Guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")]
    private class FileOpenDialog {}
    [ComImport, Guid("D57C7288-D4AD-4768-BE02-9D969532D960"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IFileOpenDialog {
        [PreserveSig] int Show(IntPtr owner);
        void SetFileTypes(); void SetFileTypeIndex(); void GetFileTypeIndex();
        void Advise(); void Unadvise();
        void SetOptions(uint flags);
        void GetOptions(out uint flags);
        void SetDefaultFolder(); void SetFolder(); void GetFolder(); void GetCurrentSelection();
        void SetFileName(); void GetFileName();
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string title);
        void SetOkButtonLabel(); void SetFileNameLabel();
        void GetResult(out IShellItem item);
    }
    [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IShellItem {
        void BindToHandler(); void GetParent();
        void GetDisplayName(uint type, out IntPtr ptr);
    }
    public static string Choose(IntPtr owner, string title) {
        var picker = (IFileOpenDialog)new FileOpenDialog();
        try {
            uint opts;
            picker.GetOptions(out opts);
            picker.SetOptions(opts | 0x20 | 0x40 | 0x800);
            picker.SetTitle(title);
            if (picker.Show(owner) != 0) return null;
            IShellItem item;
            picker.GetResult(out item);
            IntPtr name;
            item.GetDisplayName(0x80058000, out name);
            try { return Marshal.PtrToStringUni(name); }
            finally { Marshal.FreeCoTaskMem(name); Marshal.ReleaseComObject(item); }
        } finally { Marshal.ReleaseComObject(picker); }
    }
}
