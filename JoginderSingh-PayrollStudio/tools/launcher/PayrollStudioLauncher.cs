// Payroll Studio launcher - "Payroll Studio.exe" in the portable folder.
//
// Starts the bundled Python (python\pythonw.exe) running Streamlit on a free
// local port, opens the browser when the app is ready, and stays in the
//
// Everything uses the IPv4 loopback address 127.0.0.1, never the name
// "localhost": on some PCs "localhost" is tried as IPv6 (::1) first and that
// attempt hangs (security software) instead of failing, so the app looked
// as if it never started.
//
// notification area (tray) with Open / Data folder / Quit. Quitting - or the
// launcher ending for any reason - stops the Python process (Windows job object).
//
// Written for the C# 5 compiler that ships with Windows (.NET Framework 4.x):
//   csc /target:winexe /win32icon:app.ico /out:"Payroll Studio.exe" PayrollStudioLauncher.cs
// The build script (tools\build_portable.py) replaces @VERSION@ before compiling.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Payroll Studio")]
[assembly: AssemblyDescription("Payroll Consolidation & Analytics Studio - offline launcher")]
[assembly: AssemblyProduct("Payroll Consolidation & Analytics Studio")]
[assembly: AssemblyVersion("@VERSION@.0")]
[assembly: AssemblyFileVersion("@VERSION@.0")]

static class Program
{
    public const string AppName = "Payroll Studio";

    [STAThread]
    static void Main()
    {
        bool created;
        using (Mutex mutex = new Mutex(true, "Local\\PayrollStudioLauncher", out created))
        {
            if (!created)
            {
                // Already running: just bring the app up in the browser.
                int port = TrayApp.ReadPort();
                if (port > 0) TrayApp.OpenBrowser(port);
                else MessageBox.Show(AppName + " is already starting. It will open in your browser shortly.",
                                     AppName, MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            TrayApp app = new TrayApp();
            if (!app.Failed) Application.Run(app);
        }
    }
}

sealed class TrayApp : ApplicationContext
{
    // Longest folder path that keeps every bundled file within Windows' 260-character
    // limit; measured by the build script.
    const int MaxBase = @MAXBASE@;

    readonly string baseDir = AppDomain.CurrentDomain.BaseDirectory;
    readonly NotifyIcon tray = new NotifyIcon();
    readonly Control ui = new Control();
    readonly Queue<string> tail = new Queue<string>();
    readonly object tailLock = new object();
    Process server;
    int port;
    volatile bool quitting;
    volatile bool ready;
    public bool Failed;

    public static string UserDir
    {
        get
        {
            string env = Environment.GetEnvironmentVariable("STUDIO_HOME");
            if (!string.IsNullOrEmpty(env)) return env;
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                "PayrollStudio");
        }
    }

    static string PortFile { get { return Path.Combine(UserDir, "launcher.port"); } }

    public static int ReadPort()
    {
        try { return int.Parse(File.ReadAllText(PortFile).Trim()); }
        catch { return 0; }
    }

    public static void OpenBrowser(int p)
    {
        try { Process.Start("http://127.0.0.1:" + p + "/"); }
        catch (Exception ex)
        {
            MessageBox.Show("Open this address in your browser:\n\nhttp://127.0.0.1:" + p + "/\n\n(" + ex.Message + ")",
                            Program.AppName, MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
    }

    public TrayApp()
    {
        ui.CreateControl();
        string pythonw = Path.Combine(baseDir, "python\\pythonw.exe");
        string appDir = Path.Combine(baseDir, "app");
        if (!File.Exists(pythonw) || !File.Exists(Path.Combine(appDir, "app.py")))
        {
            Fail("The app files are incomplete (python or app folder missing next to this program).\n" +
                 "Unzip the whole PayrollStudio folder again and start it from there.");
            return;
        }
        string folder = baseDir.TrimEnd('\\');
        if (folder.Length > MaxBase)
        {
            Fail("This folder is saved too deep for Windows:\n\n" + folder + "\n\n" +
                 "Its location is " + folder.Length + " characters long; it must be at most " + MaxBase + ".\n" +
                 "Move the whole PayrollStudio folder somewhere shorter - for example your Desktop " +
                 "or C:\\PayrollStudio - and start it again.");
            return;
        }

        try { Icon ico = Icon.ExtractAssociatedIcon(Application.ExecutablePath); tray.Icon = ico; }
        catch { tray.Icon = SystemIcons.Application; }
        tray.Text = Program.AppName + " - starting...";
        ContextMenuStrip menu = new ContextMenuStrip();
        ToolStripItem open = menu.Items.Add("Open " + Program.AppName, null, delegate { if (ready) OpenBrowser(port); });
        open.Font = new Font(open.Font, FontStyle.Bold);
        menu.Items.Add("Open data folder", null, delegate { OpenDataFolder(); });
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Quit " + Program.AppName, null, delegate { Quit(); });
        tray.ContextMenuStrip = menu;
        tray.DoubleClick += delegate { if (ready) OpenBrowser(port); };
        tray.Visible = true;
        tray.ShowBalloonTip(4000, Program.AppName, "Starting... the app opens in your browser in a few seconds.",
                            ToolTipIcon.Info);

        try
        {
            Directory.CreateDirectory(UserDir);
            port = FreePort(8501, 8600);
            File.WriteAllText(PortFile, port.ToString());
            StartServer(pythonw, appDir);
        }
        catch (Exception ex)
        {
            Fail("Could not start " + Program.AppName + ":\n" + ex.Message);
            return;
        }
        Thread t = new Thread(WaitUntilReady);
        t.IsBackground = true;
        t.Start();
    }

    static int FreePort(int from, int to)
    {
        for (int p = from; p <= to; p++)
        {
            try
            {
                TcpListener l = new TcpListener(IPAddress.Loopback, p);
                l.Start();
                l.Stop();
                return p;
            }
            catch (SocketException) { }
        }
        throw new InvalidOperationException("No free port between " + from + " and " + to + ".");
    }

    void StartServer(string pythonw, string appDir)
    {
        ProcessStartInfo psi = new ProcessStartInfo(pythonw,
            "-m streamlit run app.py --server.port " + port +
            " --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false");
        psi.WorkingDirectory = appDir;
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.EnvironmentVariables.Remove("PYTHONPATH");
        psi.EnvironmentVariables.Remove("PYTHONHOME");
        psi.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

        server = new Process();
        server.StartInfo = psi;
        server.EnableRaisingEvents = true;
        server.OutputDataReceived += OnOutput;
        server.ErrorDataReceived += OnOutput;
        server.Exited += delegate { ui.BeginInvoke((MethodInvoker)OnServerExited); };
        server.Start();
        Job.Assign(server);
        server.BeginOutputReadLine();
        server.BeginErrorReadLine();
    }

    // Output is kept in memory only (last lines) and written to a file just when
    // start-up fails - it never reaches disk during normal work with data.
    void OnOutput(object sender, DataReceivedEventArgs e)
    {
        if (e.Data == null) return;
        lock (tailLock)
        {
            tail.Enqueue(e.Data);
            while (tail.Count > 60) tail.Dequeue();
        }
    }

    void WaitUntilReady()
    {
        DateTime until = DateTime.Now.AddMinutes(3);
        while (!quitting && DateTime.Now < until)
        {
            if (server.HasExited) return;
            if (Healthy())
            {
                ready = true;
                ui.BeginInvoke((MethodInvoker)delegate
                {
                    tray.Text = Program.AppName + " - running (127.0.0.1:" + port + ")";
                    OpenBrowser(port);
                    tray.ShowBalloonTip(5000, Program.AppName,
                        "Running. Close the browser tab when done; quit from this icon to stop the app.",
                        ToolTipIcon.Info);
                });
                return;
            }
            Thread.Sleep(500);
        }
        if (!quitting && !ready)
            ui.BeginInvoke((MethodInvoker)delegate { Fail(StartupProblem("did not start within 3 minutes")); });
    }

    bool Healthy()
    {
        try
        {
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/_stcore/health");
            req.Proxy = null;  // never route the local check through a corporate proxy
            req.Timeout = 3000;
            using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                return resp.StatusCode == HttpStatusCode.OK;
        }
        catch { return false; }
    }

    void OnServerExited()
    {
        if (quitting) return;
        if (!ready) Fail(StartupProblem("stopped while starting"));
        else Fail(Program.AppName + " stopped unexpectedly. Start it again from the shortcut.");
    }

    string StartupProblem(string what)
    {
        string log = Path.Combine(UserDir, "logs\\launcher-startup.log");
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(log));
            string[] lines;
            lock (tailLock) lines = tail.ToArray();
            File.WriteAllLines(log, lines);
        }
        catch { }
        return Program.AppName + " " + what + ".\n\nDetails were saved to:\n" + log +
               "\n\nIf antivirus software asked about python, allow it and try again.";
    }

    void OpenDataFolder()
    {
        try { Directory.CreateDirectory(UserDir); Process.Start("explorer.exe", "\"" + UserDir + "\""); }
        catch { }
    }

    void Fail(string message)
    {
        Failed = true;
        MessageBox.Show(message, Program.AppName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        Quit();
    }

    void Quit()
    {
        quitting = true;
        try { if (server != null && !server.HasExited) server.Kill(); } catch { }
        try { File.Delete(PortFile); } catch { }
        tray.Visible = false;
        ExitThread();
    }

    protected override void ExitThreadCore()
    {
        tray.Visible = false;
        tray.Dispose();
        base.ExitThreadCore();
    }
}

// Windows job object: every process in it is ended when the launcher's handle
// closes, so no Python process is left behind if the launcher is killed.
static class Job
{
    [StructLayout(LayoutKind.Sequential)]
    struct BasicLimit
    {
        public long PerProcessUserTimeLimit, PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass, SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct IoCounters { public ulong R, W, O, RB, WB, OB; }

    [StructLayout(LayoutKind.Sequential)]
    struct ExtendedLimit
    {
        public BasicLimit Basic;
        public IoCounters Io;
        public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr CreateJobObject(IntPtr attrs, string name);
    [DllImport("kernel32.dll")]
    static extern bool SetInformationJobObject(IntPtr job, int infoClass, ref ExtendedLimit info, int size);
    [DllImport("kernel32.dll")]
    static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);

    static IntPtr handle = IntPtr.Zero;

    public static void Assign(Process p)
    {
        try
        {
            if (handle == IntPtr.Zero)
            {
                handle = CreateJobObject(IntPtr.Zero, null);
                ExtendedLimit info = new ExtendedLimit();
                info.Basic.LimitFlags = 0x2000;  // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                SetInformationJobObject(handle, 9, ref info, Marshal.SizeOf(typeof(ExtendedLimit)));
            }
            AssignProcessToJobObject(handle, p.Handle);
        }
        catch { }
    }
}
