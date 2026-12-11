using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("Medical Use")]
[assembly: System.Reflection.AssemblyProduct("Medical Use")]
[assembly: System.Reflection.AssemblyDescription("Medical Use")]

internal static class ClinicLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        string name = "MedicalUse-runtime-" + Guid.NewGuid().ToString("N");
        string dir = Path.Combine(Path.GetTempPath(), name);
        bool smoke = args.Length == 2 && args[0] == "--smoke";
        try
        {
            Directory.CreateDirectory(dir);

            using (var stream = typeof(ClinicLauncher).Assembly.GetManifestResourceStream("MedicalUse.payload"))
            using (var archive = new ZipArchive(stream, ZipArchiveMode.Read))
                archive.ExtractToDirectory(dir);
            var info = new ProcessStartInfo
            {
                FileName = Path.Combine(dir, "runtime", "pythonw.exe"),
                Arguments = "-I \"" + Path.Combine(dir, "MedicalUse.pyw") + "\"" +
                            (smoke ? " --smoke \"" + args[1] + "\"" : ""),
                UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = dir, RedirectStandardError = smoke
            };
            info.EnvironmentVariables["MEDICAL_USE_LAUNCHER"] = Application.ExecutablePath;
            info.EnvironmentVariables["TCL_LIBRARY"] = "runtime/tcl/tcl8.6";
            info.EnvironmentVariables["TK_LIBRARY"] = "runtime/tcl/tk8.6";
            using (var child = Process.Start(info))
            {
                if (smoke) File.WriteAllText(args[1] + ".log", "init.tcl exists: " + File.Exists(Path.Combine(dir, "runtime", "tcl", "tcl8.6", "init.tcl")) + Environment.NewLine + child.StandardError.ReadToEnd());
                child.WaitForExit();
                if (child.ExitCode != 0 && !smoke)
                    MessageBox.Show("Medical Use could not start.", "Medical Use", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return child.ExitCode;
            }
        }
        catch (Exception error)
        {
            if (smoke) File.WriteAllText(args[1] + ".error", error.ToString());
            else MessageBox.Show("Medical Use could not load its bundled runtime.", "Medical Use", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        finally
        {
            try { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }
}
