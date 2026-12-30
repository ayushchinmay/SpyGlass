// Windows offline launcher. Only the static release files listed at build time
// can be read. The browser talks directly to an optional user-selected model.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal static class StartSpyGlass
{
    const int Port = 8790;
    const string Origin = "http://127.0.0.1:8790/";
    static readonly Dictionary<string, byte[]> Files = new Dictionary<string, byte[]>(StringComparer.Ordinal);
    static readonly SemaphoreSlim Capacity = new SemaphoreSlim(12);
    static readonly Dictionary<string, string> Types = new Dictionary<string, string> {
        {".html","text/html; charset=utf-8"}, {".js","text/javascript"}, {".mjs","text/javascript"},
        {".css","text/css"}, {".svg","image/svg+xml"}, {".woff2","font/woff2"},
        {".wasm","application/wasm"}, {".webmanifest","application/manifest+json"},
        {".txt","text/plain; charset=utf-8"}, {".bin","application/octet-stream"}
    };
    static void ReadBundle()
    {
        var root = Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"studio");
        using (var manifest = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("Files")))
        using (var sha = SHA256.Create()) {
            string row;
            while ((row = manifest.ReadLine()) != null) {
                var name = row.Substring(65);
                var bytes = File.ReadAllBytes(Path.Combine(root,name));
                if (BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","") != row.Substring(0,64))
                    throw new InvalidDataException("Changed studio file.");
                Files.Add("/" + name,bytes);
            }
        }
        Files.Add("/",Files["/index.html"]);
    }
    static void Send(NetworkStream stream, string status, string type, byte[] bytes, bool head)
    {
        var header = Encoding.ASCII.GetBytes("HTTP/1.1 " + status + "\r\nContent-Type: " + type +
            "\r\nCache-Control: no-cache\r\nX-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\n" +
            "Connection: close\r\nContent-Length: " + bytes.Length + "\r\n\r\n");
        stream.Write(header,0,header.Length);
        if (!head) stream.Write(bytes,0,bytes.Length);
    }
    static void Serve(object state)
    {
        try {
            using (var client = (TcpClient)state) {
                client.ReceiveTimeout = 5000;
                client.SendTimeout = 15000;
                using (var stream = client.GetStream()) {
                    byte[] buf = new byte[16384];
                    int n = 0;
                    string headers = "";
                    while (n < buf.Length) {
                        int got = stream.Read(buf,n,buf.Length-n);
                        if (got == 0) return;
                        n += got;
                        headers = Encoding.ASCII.GetString(buf,0,n);
                        if (headers.Contains("\r\n\r\n")) break;
                    }
                    int end = headers.IndexOf("\r\n\r\n",StringComparison.Ordinal);
                    if (end < 0) return;
                    var lines = headers.Substring(0,end).Split(new[]{"\r\n"}, StringSplitOptions.None);
                    var request = lines[0].Split(' ');
                    int hosts = 0;
                    for (int i=1;i<lines.Length;i++) {
                        if (!lines[i].StartsWith("Host:",StringComparison.OrdinalIgnoreCase)) continue;
                        if (lines[i].Substring(5).Trim() != "127.0.0.1:8790") return;
                        hosts++;
                    }
                    if (hosts != 1 || request.Length!=3 || (request[0]!="GET" && request[0]!="HEAD")) return;
                    var path = request[1].Split('?')[0];
                    byte[] file;
                    string type;
                    if (!Files.TryGetValue(path,out file) || !Types.TryGetValue(path=="/"?".html":Path.GetExtension(path),out type)) {
                        Send(stream,"404 Not Found","text/plain",new byte[0],true);
                        return;
                    }
                    Send(stream,"200 OK",type,file,request[0]=="HEAD");
                }
            }
        } catch (IOException) { } catch (SocketException) { }
        finally { Capacity.Release(); }
    }
    static void Browse()
    {
        try { Process.Start(new ProcessStartInfo(Origin){ UseShellExecute=true }); }
        catch { MessageBox.Show("Open "+Origin+" in your browser.","SpyGlass"); }
    }
    [STAThread]
    static int Main(string[] args)
    {
        bool test = args.Length==1 && args[0]=="--test";
        var listener = new TcpListener(IPAddress.Loopback,Port);
        try {
            ReadBundle();
            listener.ExclusiveAddressUse=true;
            listener.Start(16);
            var thread = new Thread(delegate(){
                try {
                    while (true) {
                        var client = listener.AcceptTcpClient();
                        if (!Capacity.Wait(0)) { client.Close(); continue; }
                        ThreadPool.QueueUserWorkItem(Serve,client);
                    }
                } catch (SocketException) { } catch (ObjectDisposedException) { }
            });
            thread.IsBackground=true;
            thread.Start();
            if (test) { Console.ReadLine(); return 0; }
            Application.EnableVisualStyles();
            var form = new Form { Text="SpyGlass Offline", Width=465,Height=200,
                MaximizeBox=false, StartPosition=FormStartPosition.CenterScreen,
                FormBorderStyle=FormBorderStyle.FixedDialog,AutoScaleMode=AutoScaleMode.Dpi };
            form.Controls.Add(new Label { Left=20, Top=20, Width=410, Height=65,
                Text="SpyGlass opens in your browser. Keep this window open while you work.\n\n"+Origin });
            var open = new Button { Left=20, Top=99, Width=186,Height=35, Text="Open SpyGlass" };
            var stop = new Button { Left=235,Top=99,Width=186,Height=35,Text="Stop and close" };
            open.Click += delegate { Browse(); };
            stop.Click += delegate { form.Close(); };
            form.Controls.Add(open);
            form.Controls.Add(stop);
            form.Shown += delegate { Browse(); };
            Application.Run(form);
            return 0;
        } catch (Exception ex) {
            if (!test) MessageBox.Show(ex is SocketException ?
                "SpyGlass could not open its local address. If another copy is open, close it and try again." :
                "Please extract the entire SpyGlass ZIP to a new folder. Keep Start SpyGlass and the studio folder together.",
                "SpyGlass Offline");
            return 1;
        } finally { listener.Stop(); }
    }
}
