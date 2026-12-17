// Schedule III Tool - launcher. Starts the PowerShell user interface without a console window.
// "/uninstall" removes the shortcuts, the Apps & features entry and the program folder (client workbooks are kept).
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Schedule III Tool")]
[assembly: AssemblyProduct("Schedule III Tool")]
[assembly: AssemblyCompany("RDA & Associates")]
[assembly: AssemblyDescription("Tally to Schedule III / ICAI financial statements")]
[assembly: AssemblyVersion("9.0.0.0")]
[assembly: AssemblyFileVersion("9.0.0.0")]

static class Launcher
{
    const string Title = "Schedule III Tool";

    [STAThread]
    static int Main(string[] args)
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        if (args.Length > 0 && args[0].Trim().ToLowerInvariant() == "/uninstall")
            return Uninstall(dir);

        string script = Path.Combine(dir, "Schedule3Connector.ps1");
        if (!File.Exists(script))
        {
            MessageBox.Show("Schedule3Connector.ps1 was not found next to this program.\r\n\r\nPlease reinstall Schedule III Tool.", Title,
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        string ps = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
        if (!File.Exists(ps)) ps = "powershell.exe";
        try
        {
            var psi = new ProcessStartInfo(ps, "-NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File \"" + script + "\"");
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.WorkingDirectory = dir;
            Process.Start(psi);
            return 0;
        }
        catch (Exception ex)
        {
            MessageBox.Show("Windows PowerShell could not be started:\r\n\r\n" + ex.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static int Uninstall(string dir)
    {
        if (MessageBox.Show("Remove Schedule III Tool from this computer?\r\n\r\nYour client workbooks (Documents\\Schedule III Clients) are not touched.",
                            Title, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return 0;
        foreach (string f in new[] {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Schedule III Tool.lnk"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), @"Schedule III Tool\Schedule III Tool.lnk"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), @"Schedule III Tool\Uninstall Schedule III Tool.lnk") })
        {
            try { if (File.Exists(f)) File.Delete(f); } catch { }
        }
        try { Directory.Delete(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Schedule III Tool"), false); } catch { }
        try { Registry.CurrentUser.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\ScheduleIIITool", false); } catch { }
        try
        {
            // the folder holding this program is removed a moment after it exits
            var psi = new ProcessStartInfo("cmd.exe", "/c timeout /t 2 /nobreak >nul & rmdir /s /q \"" + dir.TrimEnd('\\') + "\"");
            psi.CreateNoWindow = true;
            psi.UseShellExecute = false;
            Process.Start(psi);
        }
        catch { }
        MessageBox.Show("Schedule III Tool has been removed.", Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
        return 0;
    }
}
