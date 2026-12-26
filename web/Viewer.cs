using System;
using System.IO;
using System.Text;
using System.Threading;
using System.Drawing;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Viewer : Form {
    const string site="https://gucia-library.pages.dev/";
    WebView2 view=new WebView2();
    bool testing, ready;
    string js;
    static void Reply(string value) { Console.WriteLine(value); Console.Out.Flush(); }
    Viewer(bool test) {
        testing=test;
        Text="Gucia Library   ·   白银图鉴   /   网站联动";
        BackColor=Color.FromArgb(21,28,33);
        StartPosition=FormStartPosition.Manual;
        var screen=Array.Find(Screen.AllScreens,x=>!x.Primary)??Screen.PrimaryScreen;
        var rect=screen.WorkingArea;
        Size=new Size(Math.Min(1380,rect.Width-48),Math.Min(950,rect.Height-70));
        Location=new Point(rect.Left+(rect.Width-Width)/2,rect.Top+(rect.Height-Height)/2);
        if(testing){ShowInTaskbar=false;Opacity=0;Location=new Point(-3000,-3000);}
        Controls.Add(view); view.Dock=DockStyle.Fill;
        Shown+=Init;
    }
    async void Init(object sender,EventArgs ev){
        try{
            js=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"link.js"));
            string profile=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"..",testing?"research/web-test":"state/website"));
            var env=await CoreWebView2Environment.CreateAsync(null,profile);
            await view.EnsureCoreWebView2Async(env);
            var core=view.CoreWebView2;
            core.Settings.AreHostObjectsAllowed=false;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.IsStatusBarEnabled=false;
            core.PermissionRequested+=(s,e)=>{ e.State=CoreWebView2PermissionState.Deny; };
            core.NewWindowRequested+=(s,e)=>{e.Handled=true;};
            core.NavigationStarting+=(s,e)=>{
                if(!e.Uri.StartsWith(site,StringComparison.OrdinalIgnoreCase))e.Cancel=true;
                else ready=false;
            };
            core.WebMessageReceived+=(s,e)=>{
                if(e.Source.StartsWith(site,StringComparison.OrdinalIgnoreCase)){
                    string msg=e.WebMessageAsJson;
                    if(msg.Length<48000) Reply(msg);
                }
            };
            core.NavigationCompleted+=async(s,e)=>{
                if(!e.IsSuccess){ Reply("{\"error\":\"load\"}");return;}
                ready=true;
                var result=await core.ExecuteScriptAsync(js);
                if(result!="true")Reply("{\"error\":\"layout\"}");
            };
            core.Navigate(site+"?anim=0");
            var thread=new Thread(ReadLoop);thread.IsBackground=true;thread.Start();
        }catch(Exception ex){Reply("{\"error\":\"runtime\"}");Console.Error.WriteLine(ex.Message);Close();}
    }
    void ReadLoop(){
        try{
            string line;
            while((line=Console.ReadLine())!=null){
                if(line=="exit")break;
                if(line.Length>64000)continue;
                var msg=line;
                BeginInvoke((Action)(async delegate {
                    if(!ready)return;
                    try{
                        if(testing && msg=="test"){
                            Reply(await view.CoreWebView2.ExecuteScriptAsync("({test:true,lat:window.atlasDot?.getLatLng().lat,lng:window.atlasDot?.getLatLng().lng,checked:markerArchive.find(m=>m.id==='SF0403')?.collected,total:markerArchive.length,scheme:POINT_ID_SCHEME,zoom:map.getZoom(),floor:IndoorMap.current()?.floorId})"));
                        }else if(testing && msg=="unmark"){
                            await view.CoreWebView2.ExecuteScriptAsync("markerArchive.find(m=>m.id==='SF0403').collected=false;saveProgress()");
                        }else view.CoreWebView2.PostWebMessageAsJson(msg);
                    }catch(Exception){Reply("{\"error\":\"reload\"}");}
                }));
            }
            BeginInvoke((Action)(()=>Close()));
        }catch(Exception){}
    }
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [STAThread] static void Main(string[] args){
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Console.SetOut(new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false)));
        Console.SetIn(new StreamReader(Console.OpenStandardInput(),new UTF8Encoding(false)));
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Viewer(args.Length==1 && args[0]=="--test"));
    }
}

