// Schedule III Tool - one-file installer. Installs for the current Windows user (no administrator rights):
// %LOCALAPPDATA%\Programs\Schedule III Tool, Start menu and desktop shortcuts, and an entry in Apps & features.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Schedule III Tool Setup")]
[assembly: AssemblyProduct("Schedule III Tool")]
[assembly: AssemblyCompany("RDA & Associates")]
[assembly: AssemblyDescription("Installer for Schedule III Tool")]
[assembly: AssemblyVersion("9.0.0.0")]
[assembly: AssemblyFileVersion("9.0.0.0")]

static class Setup
{
    const string AppName = "Schedule III Tool";
    const string Version = "9.0";
    static readonly Color Navy = Color.FromArgb(31, 56, 100);
    static readonly Color Accent = Color.FromArgb(0, 103, 192);

    static string Target
    {
        get
        {
            string o = Environment.GetEnvironmentVariable("SCH3_TARGET");   // used only for testing
            if (!string.IsNullOrEmpty(o)) return o;
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Schedule III Tool");
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool silent = args.Length > 0 && args[0].ToLowerInvariant() == "/silent";
        if (silent)
        {
            try { Install(true, null); Console.WriteLine("installed to " + Target); return 0; }
            catch (Exception ex) { Console.WriteLine("ERROR " + ex); return 1; }
        }
        Application.EnableVisualStyles();
        Application.Run(new SetupForm());
        return 0;
    }

    // ------------------------------------------------------------------ install steps
    public static void Install(bool desktop, Action<int, string> report)
    {
        Action<int, string> rep = report ?? ((p, m) => { });
        string dir = Target;
        rep(5, "Preparing " + dir);
        Directory.CreateDirectory(dir);
        string mem = Path.Combine(dir, "mapping_memory.csv");
        string keep = null;
        if (File.Exists(mem)) { keep = Path.GetTempFileName(); File.Copy(mem, keep, true); }   // the firm's mapping memory survives updates

        rep(15, "Copying program files");
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
        using (ZipArchive z = new ZipArchive(s, ZipArchiveMode.Read))
        {
            int n = 0, total = z.Entries.Count;
            foreach (ZipArchiveEntry e in z.Entries)
            {
                string dest = Path.GetFullPath(Path.Combine(dir, e.FullName));
                if (!dest.StartsWith(Path.GetFullPath(dir), StringComparison.OrdinalIgnoreCase)) continue;
                if (e.FullName.EndsWith("/")) { Directory.CreateDirectory(dest); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                e.ExtractToFile(dest, true);
                n++;
                rep(15 + 60 * n / Math.Max(1, total), "Copying " + e.Name);
            }
        }
        if (keep != null) { File.Copy(keep, mem, true); File.Delete(keep); }

        string exe = Path.Combine(dir, "Schedule III Tool.exe");
        string ico = Path.Combine(dir, "app.ico");
        rep(80, "Creating shortcuts");
        try
        {
            string menu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), AppName);
            Directory.CreateDirectory(menu);
            Shortcut(Path.Combine(menu, AppName + ".lnk"), exe, "", dir, ico, "Tally to Schedule III financial statements");
            Shortcut(Path.Combine(menu, "Uninstall " + AppName + ".lnk"), exe, "/uninstall", dir, ico, "Remove " + AppName);
            if (desktop)
                Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), AppName + ".lnk"), exe, "", dir, ico,
                         "Tally to Schedule III financial statements");
        }
        catch (Exception ex) { rep(82, "Shortcuts not created: " + ex.Message); }

        rep(90, "Registering in Apps & features");
        try
        {
            using (RegistryKey k = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\ScheduleIIITool"))
            {
                k.SetValue("DisplayName", AppName);
                k.SetValue("DisplayVersion", Version);
                k.SetValue("Publisher", "RDA & Associates");
                k.SetValue("DisplayIcon", ico);
                k.SetValue("InstallLocation", dir);
                k.SetValue("UninstallString", "\"" + exe + "\" /uninstall");
                k.SetValue("NoModify", 1, RegistryValueKind.DWord);
                k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                k.SetValue("EstimatedSize", (int)(DirSize(dir) / 1024), RegistryValueKind.DWord);
            }
        }
        catch { }
        try { Directory.CreateDirectory(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "Schedule III Clients")); } catch { }
        rep(100, "Installed");
    }

    static long DirSize(string d)
    {
        long t = 0;
        try { foreach (string f in Directory.GetFiles(d, "*", SearchOption.AllDirectories)) t += new FileInfo(f).Length; } catch { }
        return t;
    }

    static void Shortcut(string path, string target, string args, string workdir, string icon, string desc)
    {
        Type t = Type.GetTypeFromProgID("WScript.Shell");
        if (t == null) throw new Exception("Windows Script Host is not available");
        object sh = Activator.CreateInstance(t);
        object lnk = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, sh, new object[] { path });
        Type lt = lnk.GetType();
        lt.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { target });
        lt.InvokeMember("Arguments", BindingFlags.SetProperty, null, lnk, new object[] { args });
        lt.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { workdir });
        lt.InvokeMember("IconLocation", BindingFlags.SetProperty, null, lnk, new object[] { icon + ",0" });
        lt.InvokeMember("Description", BindingFlags.SetProperty, null, lnk, new object[] { desc });
        lt.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, null);
    }

    public static bool ExcelPresent()
    {
        try { return Type.GetTypeFromProgID("Excel.Application") != null; } catch { return false; }
    }

    // ------------------------------------------------------------------ window
    class SetupForm : Form
    {
        CheckBox chkDesk;
        Button bInstall, bLaunch;
        ProgressBar prog;
        Label lStat;
        bool done;

        public SetupForm()
        {
            Text = AppName + " Setup";
            ClientSize = new Size(560, 360);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.White;
            Font = new Font("Segoe UI", 9f);
            try { Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }

            Panel hdr = new Panel { Dock = DockStyle.Top, Height = 92, BackColor = Navy };
            Controls.Add(hdr);
            try
            {
                PictureBox pb = new PictureBox { Location = new Point(22, 16), Size = new Size(60, 60), SizeMode = PictureBoxSizeMode.Zoom };
                using (Stream st = Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.png")) { pb.Image = Image.FromStream(st); }
                hdr.Controls.Add(pb);
            }
            catch { }
            hdr.Controls.Add(new Label { Text = AppName, Location = new Point(96, 18), AutoSize = true, ForeColor = Color.White, Font = new Font("Segoe UI", 18f, FontStyle.Bold) });
            hdr.Controls.Add(new Label { Text = "Version " + Version + "  ·  Tally to Schedule III / ICAI financial statements", Location = new Point(99, 56), AutoSize = true,
                                         ForeColor = Color.FromArgb(200, 214, 235) });

            Controls.Add(new Label { Text = "Installs for your Windows user only - no administrator rights needed.", Location = new Point(26, 112), AutoSize = true,
                                     ForeColor = Color.FromArgb(64, 64, 64), Font = new Font("Segoe UI", 10f) });
            Controls.Add(new Label { Text = "Folder:  " + Target, Location = new Point(26, 140), Size = new Size(510, 34), ForeColor = Color.Gray });
            Controls.Add(new Label { Text = "Needs Microsoft Excel and Tally (TallyPrime or ERP 9). Nothing is ever written to Tally.", Location = new Point(26, 176),
                                     AutoSize = true, ForeColor = Color.Gray });
            chkDesk = new CheckBox { Text = "Create a desktop shortcut", Checked = true, Location = new Point(28, 206), AutoSize = true };
            Controls.Add(chkDesk);
            prog = new ProgressBar { Location = new Point(28, 244), Size = new Size(504, 10), Style = ProgressBarStyle.Continuous };
            Controls.Add(prog);
            lStat = new Label { Text = ExcelPresent() ? "Ready to install." : "Note: Microsoft Excel was not found on this computer - it is needed to use the tool.",
                                Location = new Point(26, 262), Size = new Size(510, 20), ForeColor = Color.Gray };
            Controls.Add(lStat);
            bInstall = new Button { Text = "Install", Location = new Point(402, 296), Size = new Size(130, 40), FlatStyle = FlatStyle.Flat, BackColor = Accent,
                                    ForeColor = Color.White, Font = new Font("Segoe UI", 10.5f, FontStyle.Bold), Cursor = Cursors.Hand };
            bInstall.FlatAppearance.BorderSize = 0;
            bInstall.Click += (s, e) => { if (done) Close(); else DoInstall(); };
            Controls.Add(bInstall);
            bLaunch = new Button { Text = "Open Schedule III Tool", Location = new Point(222, 296), Size = new Size(170, 40), FlatStyle = FlatStyle.Flat, Visible = false,
                                   ForeColor = Accent, BackColor = Color.White, Cursor = Cursors.Hand };
            bLaunch.FlatAppearance.BorderColor = Accent;
            bLaunch.Click += (s, e) =>
            {
                try { Process.Start(Path.Combine(Target, "Schedule III Tool.exe")); } catch (Exception ex) { MessageBox.Show(ex.Message, AppName); }
                Close();
            };
            Controls.Add(bLaunch);
        }

        void DoInstall()
        {
            bInstall.Enabled = false;
            chkDesk.Enabled = false;
            Cursor = Cursors.WaitCursor;
            try
            {
                Install(chkDesk.Checked, (p, m) => { prog.Value = Math.Max(0, Math.Min(100, p)); lStat.Text = m; Application.DoEvents(); });
                lStat.Text = "Installed. Find it in the Start menu" + (chkDesk.Checked ? " and on your desktop." : ".");
                lStat.ForeColor = Color.FromArgb(46, 125, 50);
                bInstall.Text = "Close";
                bInstall.Enabled = true;
                done = true;
                bLaunch.Visible = true;
            }
            catch (Exception ex)
            {
                lStat.Text = "Installation stopped: " + ex.Message;
                lStat.ForeColor = Color.FromArgb(192, 0, 0);
                bInstall.Enabled = true;
            }
            finally { Cursor = Cursors.Default; }
        }
    }
}
