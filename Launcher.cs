using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
class Start {
    [STAThread] static int Main(string[] args) {
        string dir=AppDomain.CurrentDomain.BaseDirectory;
        string python=@"C:\Python314\pythonw.exe";
        try {
            if(!File.Exists(python))throw new FileNotFoundException("未找到本机的 Python 3.14，请查阅使用说明。");
            var p=new ProcessStartInfo(python,"-B -E -X utf8 \""+Path.Combine(dir,"main.py")+"\"");
            if(args.Length==1 && args[0]=="--self-check")p.Arguments+=" --self-check";
            p.WorkingDirectory=dir;
            p.UseShellExecute=false;
            p.CreateNoWindow=true;

            using(var child=Process.Start(p)){
                if(child.WaitForExit(3200) && child.ExitCode!=0) {
                    throw new Exception("启动失败，请检查本机 Python、OpenCV 和项目目录中的依赖。");
                }
            }
            return 0;
        } catch(Exception e) {
            MessageBox.Show(e.Message,"白银图鉴 · 无法打开",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
