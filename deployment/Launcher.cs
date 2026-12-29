using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Launcher {
    [STAThread]
    static void Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        try {
            Process.Start(new ProcessStartInfo {
                FileName = Path.Combine(root, "runtime", "pythonw.exe"),
                Arguments = "-E -s -B -m backend.portable",
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true
            });
        } catch (Exception) {
            MessageBox.Show("Extract the full WOOD archive into a writable folder.", "WOOD");
        }
    }
}
