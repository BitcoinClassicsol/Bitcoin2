using System;
using System.Drawing;
using System.IO;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows.Forms;

internal sealed class Desktop : Form
{
    private static readonly Color Paper = Color.FromArgb(255,252,246), Ink = Color.FromArgb(43,37,32),
        Copper = Color.FromArgb(164,60,9), Light = Color.FromArgb(249,241,228), Muted = Color.FromArgb(101,86,73);
    private readonly Button start,refresh,setup,stop,receive,copy,mineOne,mineFirst,pay,inspect,copyTx;
    private readonly Label amount, unconfirmed, height, activity, connection, notice, blockInfo;
    private readonly TextBox recipient, value, own, txid, blockHeight, blockHash;
    private Snapshot current;
    private bool busy;
    private const string NodeArgs = "-chain=bitcoin2dev -server=1 -rpcport=28443 -fallbackfee=0.0002 -listen=0 -connect=0 -dnsseed=0 -discover=0 -noconf";
    private const string NodeName = "bitcoin2d.exe";

    [STAThread] static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Desktop());
    }
    static Label TextAt(Control parent, string caption, int x, int y, int width, int height, float size, Color color, bool serif = false)
    {
        Label label = new Label { Text=caption, ForeColor=color, BackColor=Color.Transparent,
            Font=new Font(serif ? "Georgia" : "Segoe UI",size,FontStyle.Regular), UseMnemonic=false,
            TextAlign=ContentAlignment.MiddleLeft, AutoEllipsis=true };
        label.SetBounds(x,y,width,height);
        parent.Controls.Add(label);
        return label;
    }
    static Panel Section(Control parent, int x, int y, int w, int h, Color color)
    {
        var p = new Panel { BackColor=color };
        p.SetBounds(x,y,w,h); parent.Controls.Add(p); return p;
    }
    static Button ActionAt(Control parent,string text,int x,int y,int width,bool primary=false)
    {
        var b=new Button { Text=text, FlatStyle=FlatStyle.Flat, Cursor=Cursors.Hand, UseMnemonic=false,
            ForeColor=primary ? Color.White : Ink, BackColor=primary ? Copper : Paper,
            Font = new Font("Segoe UI",10), UseVisualStyleBackColor=false };
        b.FlatAppearance.BorderColor=primary ? Copper : Color.FromArgb(192,175,152);
        b.EnabledChanged += delegate { b.BackColor = primary && b.Enabled ? Copper : Paper; b.FlatAppearance.BorderColor = b.Enabled && primary ? Copper : Color.FromArgb(192,175,152); };
        b.SetBounds(x,y,width,35);parent.Controls.Add(b);return b;
    }
    static TextBox Entry(Control parent,string name,int x,int y,int width,bool readOnly=false)
    {
        var t = new TextBox { AccessibleName=name, BackColor=Paper, ForeColor=Ink,
            Font = new Font("Consolas",10.5f), BorderStyle=BorderStyle.FixedSingle, ReadOnly=readOnly, ShortcutsEnabled=true };
        t.SetBounds(x,y,width,26);parent.Controls.Add(t);return t;
    }
    public Desktop()
    {
        SuspendLayout();
        Text="Bitcoin2  ·  Local development wallet";
        AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
        StartPosition=FormStartPosition.CenterScreen;BackColor=Paper;ForeColor=Ink;
        ClientSize=new Size(934,682);AutoScroll=true;AutoScrollMinSize=ClientSize;
        FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;
        try {
            Icon=new Icon(typeof(Desktop).Assembly.GetManifestResourceStream("Bitcoin2.ico"),48,48);
            var icon=new PictureBox { SizeMode=PictureBoxSizeMode.Zoom,Image=new Icon(Icon,48,48).ToBitmap() };
            icon.SetBounds(25,16,46,46);Controls.Add(icon);
        } catch (Exception) { TextAt(this,"B²",26,12,44,50,22,Copper,true); }
        TextAt(this,"Bitcoin2",79,8,167,56,26,Ink,true);
        TextAt(this,"DEVNET    /    Test coins have no monetary value",255,20,386,31,10,Copper);
        start=ActionAt(this,"Start local node",647,20,150,true);
        refresh=ActionAt(this,"Refresh",809,20,100);

        var stats=Section(this,25,81,884,91,Ink);
        TextAt(stats,"Spendable BTC2",20,10,305,23,10,Light);
        amount=TextAt(stats,"—",18,31,305,50,19,Paper,true);
        TextAt(stats,"Immature rewards",338,10,237,23,10,Light);
        unconfirmed=TextAt(stats,"—",336,31,245,50,19,Paper,true);
        TextAt(stats,"Block height",598,10,125,23,10,Light);
        height=TextAt(stats,"—",596,31,131,50,19,Paper,true);
        TextAt(stats,"Wallet activity",743,10,139,23,10,Light);
        activity=TextAt(stats,"—",741,31,138,50,19,Paper,true);

        connection=TextAt(this,"Connecting to the local node…",25,183,621,34,10,Ink);
        setup=ActionAt(this,"Open demo wallet",655,182,163);
        stop=ActionAt(this,"Stop",829,182,80);

        var receiveBox=Section(this,25,231,433,236,Light);
        TextAt(receiveBox,"Receive",16,12,192,37,18,Ink,true);
        receive=ActionAt(receiveBox,"New address",277,13,139,true);
        own=Entry(receiveBox,"Demo wallet receiving address",17,63,317,true);
        copy=ActionAt(receiveBox,"Copy",341,58,75);
        TextAt(receiveBox,"Generate devnet blocks",17,104,390,28,13,Ink,true);
        TextAt(receiveBox,"Mine 101 blocks to mature the first reward. Mine one more to confirm a pending transfer.",17,131,399,50,9.5f,Muted);
        mineFirst=ActionAt(receiveBox,"Mine 101 blocks",17,187,171);
        mineOne=ActionAt(receiveBox,"Mine 1 block",198,187,140);

        var send=Section(this,476,231,433,236,Light);
        TextAt(send,"Send test coins",16,11,401,39,18,Ink,true);
        TextAt(send,"Recipient address  ·  dbtwo1…",17,50,399,24,10,Muted);
        recipient=Entry(send,"Recipient development address",17,76,398);
        TextAt(send,"Amount in BTC2",17,107,205,24,10,Muted);
        value=Entry(send,"Test coin amount",17,135,172);
        pay=ActionAt(send,"Review payment",202,130,213,true);
        txid=Entry(send,"Last transaction ID",17,192,292,true);
        copyTx=ActionAt(send,"Copy ID",319,187,96);

        var explorer=Section(this,25,484,884,121,Light);
        TextAt(explorer,"Block explorer",16,10,220,36,17,Ink,true);
        TextAt(explorer,"Height",242,11,58,35,10,Muted);
        blockHeight=Entry(explorer,"Block height",301,17,114);
        blockHeight.Text="0";
        inspect=ActionAt(explorer,"Inspect block",427,11,138);
        blockInfo=TextAt(explorer,"Height 0 is the genesis block.",17,48,849,30,10,Muted);
        blockHash=Entry(explorer,"Block hash",17,81,848,true);
        notice=TextAt(this,"",25,611,884,60,10,Muted);

        start.Click += delegate { Run(StartNode); };
        refresh.Click += delegate { Run(async delegate { await Read(); WalletStatus(); }); };
        setup.Click += delegate { Run(CreateWallet); };
        stop.Click += delegate { Run(StopNode); };
        receive.Click += delegate { Run(async delegate {
            own.Text=await Task.Run(()=>new Devnet().Receive());
            Tell("Address generated for the demo wallet. Use this address on Bitcoin2 devnet only.");
        }); };
        copy.Click += delegate { Copy(own); };copyTx.Click += delegate { Copy(txid); };
        mineFirst.Click += delegate { Run(()=>Mine(101)); };
        mineOne.Click += delegate { Run(()=>Mine(1)); };
        pay.Click += delegate { Run(Transfer); };
        inspect.Click += delegate { Run(Explore); };
        blockHeight.TextChanged += delegate { blockHash.Clear();blockInfo.Text="Select Inspect block to look up this height."; };
        Shown += delegate { Run(async delegate { await Read(); WalletStatus(); }); };
        FormClosing += delegate(object sender,FormClosingEventArgs e) {
            if (busy && e.CloseReason==CloseReason.UserClosing) {e.Cancel=true;Tell("Wait for the local request to finish before closing.");}
        };
        Apply(null);
        ResumeLayout(true);
    }
    void Tell(string s,bool error=false) { notice.Text=s;notice.ForeColor=error ? Copper : Muted; }
    void WalletStatus()
    {
        if (current.Wallet==null) Tell("Node ready. Open the demo wallet to begin.");
        else if (!current.CanUseWallet) Tell("The demo wallet is watch-only. You can inspect blocks, but wallet actions are disabled.",true);
        else if (current.Balance.trusted==0m) Tell("Demo wallet ready. Mine 101 blocks if you need test coins.");
        else Tell("Wallet ready. Choose Refresh to check new blocks and payments.");
    }
    void Copy(TextBox field)
    {
        if (field.Text.Length==0)return;
        try {Clipboard.SetText(field.Text);Tell("Copied to the clipboard.");}
        catch (Exception) {field.Focus();field.SelectAll();Tell("Press Ctrl+C to copy the selected text.");}
    }
    bool Confirm(string title,string body)
    {
        return MessageBox.Show(this,body,title,MessageBoxButtons.YesNo,MessageBoxIcon.Warning,
            MessageBoxDefaultButton.Button2)==DialogResult.Yes;
    }
    void Apply(Snapshot state)
    {
        current=state;
        bool ready=state!=null && state.CanUseWallet;
        amount.Text=ready ? Devnet.Coins(state.Balance.trusted) : "—";
        unconfirmed.Text=ready ? Devnet.Coins(state.Balance.immature) : "—";
        height.Text=state!=null ? state.Chain.blocks.ToString("N0") : "—";
        activity.Text=ready ? state.Wallet.txcount+" tx" : "—";
        connection.Text=state==null ? "Offline    /    127.0.0.1:28443    /    Bitcoin2 devnet only" :
            "Genesis verified    /    bitcoin2dev    /    "+(ready ? "demo wallet    /    Pending "+Devnet.Coins(state.Balance.untrusted_pending)+" BTC2" :
                (state.Wallet==null ? "Wallet closed" : "Watch-only wallet"));
        if (!ready) own.Clear();
        if (state==null) { blockHash.Clear();blockInfo.Text="Height 0 is the genesis block."; }
        EnableControls();
    }
    void EnableControls()
    {
        bool online=current!=null,ready=online && current.CanUseWallet;
        start.Enabled=!busy && !online;refresh.Enabled=!busy;
        setup.Enabled=!busy && online && current.Wallet==null;
        inspect.Enabled=blockHeight.Enabled=stop.Enabled=!busy && online;
        receive.Enabled=mineFirst.Enabled=mineOne.Enabled=pay.Enabled=recipient.Enabled=value.Enabled=!busy && ready;
        copy.Enabled=!busy && ready && own.Text.Length>0;
        copyTx.Enabled=!busy && txid.Text.Length>0;
    }
    async void Run(Func<Task> work)
    {
        if (busy) return;
        busy=true;EnableControls();Tell("Working with your local node…");
        try { await work(); }
        catch (RpcFailure e) { Tell("Local node returned "+e.Code+". "+e.Message,true); }
        catch (Exception e) { Tell(e.Message,true); }
        finally { busy=false; EnableControls(); }
    }
    async Task Read()
    {
        try {Apply(await Task.Run(()=>new Devnet().Read()));}
        catch {Apply(null);throw;}
    }
    async Task StartNode()
    {
        string path=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,NodeName));
        if (!Path.IsPathRooted(path) || path.StartsWith(@"\\") ||
            new DriveInfo(Path.GetPathRoot(path)).DriveType==DriveType.Network || !File.Exists(path))
            throw new InvalidOperationException("Place the trusted bitcoin2d.exe from the same build beside Bitcoin2.exe, then try again.");
        for (FileSystemInfo file = new FileInfo(path); file!=null; file = file is FileInfo ? ((FileInfo)file).Directory : ((DirectoryInfo)file).Parent)
            if ((file.Attributes & FileAttributes.ReparsePoint)!=0)
                throw new InvalidOperationException("Start the node from a local folder without symbolic links or junctions.");
        if (!Confirm("Start local development node?", "Run this program only if you trust the build.\n\n"+path+"\n\nThe node runs in the background after the wallet closes. Choose Stop to shut it down.")){Tell("The node was not started.");return;}
        var info=new ProcessStartInfo(path,NodeArgs){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=Path.GetDirectoryName(path)};
        using (Process node=Process.Start(info)) {
            Tell("Starting Bitcoin2 devnet…");
            for(int n=0;n<35;n++) {
                await Task.Delay(450);
                if (node.HasExited) throw new InvalidOperationException("The node exited. Check the Bitcoin2 devnet debug.log or refresh if already running.");
                try {await Read(); WalletStatus();return;}
                catch (RpcFailure ex) {if(ex.Code!=-28)throw;}
                catch (InvalidOperationException) {}
            }
        }
        Tell("Node not ready. Wait for initialization and select Refresh.",true);
    }
    async Task StopNode()
    {
        if(!Confirm("Stop Bitcoin2 devnet?", "Stop the verified local node? Other clients using it will disconnect.")){Tell("Node still running.");return;}
        await Task.Run(()=>new Devnet().Stop());Apply(null);Tell("Local shutdown requested. Wait for it to finish before restarting.");
    }
    async Task CreateWallet()
    {
        if(!Confirm("Open demo wallet?", "Load the local wallet named demo, or create it if missing? A new demo wallet is unencrypted on this device and loads at startup. Only use it for development.")){Tell("Wallet unchanged.");return;}
        Apply(await Task.Run(()=>new Devnet().SetupWallet()));WalletStatus();
    }
    async Task Mine(int n)
    {
        if(!Confirm("Generate test blocks?", "Mine "+n+" local development block"+(n==1 ? "" : "s")+" to a new address in the demo wallet? These coins have no monetary value.")){Tell("No blocks generated.");return;}
        await Task.Run(()=>new Devnet().Mine(n));await Read();Tell("Generated "+n+" development block"+(n==1 ? "." : "s."));
    }
    async Task Explore()
    {
        int requested;
        if(!int.TryParse(blockHeight.Text.Trim(),out requested) || requested<0)throw new ArgumentException("Choose a nonnegative block height.");
        Block block=await Task.Run(()=>new Devnet().Lookup(requested));
        blockHash.Text=block.hash;
        blockInfo.Text=(requested==0 ? "Genesis" : "Block "+requested)+"    /    "+block.nTx+" tx    /    "+block.confirmations+
            " confirmation(s)    /    "+new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc).AddSeconds(block.time).ToString("yyyy-MM-dd HH:mm:ss")+" UTC";
        Tell("Block header retrieved from the verified local chain.");
    }
    async Task Transfer()
    {
        string address=recipient.Text.Trim(),qty=value.Text.Trim();
        Devnet session=new Devnet();
        var draft=await Task.Run(()=>session.Prepare(address,qty));
        string body="Send development coins from the demo wallet?\n\n"+draft.Address+"\n\nAmount    "+Devnet.Coins(draft.Value)+" BTC2\nFee           "+
            Devnet.Coins(draft.Fee)+" BTC2\nTotal        "+Devnet.Coins(draft.Value+draft.Fee)+" BTC2\n\nNo monetary value. Yes signs and broadcasts this transaction on Bitcoin2 devnet.";
        if(!Confirm("Review Bitcoin2 payment",body)){Tell("Draft discarded. No transaction signed or broadcast.");return;}
        txid.Clear();
        try { txid.Text=await Task.Run(()=>session.Submit(draft)); }
        catch (Exception ex) {Tell("Could not confirm the result. Refresh and check wallet activity before retrying. "+ex.Message,true);return;}
        recipient.Clear();value.Clear();
        try {await Read();}catch {Tell("Broadcast accepted. Copy the transaction ID and refresh to update your balance.",true);return;}
        Tell("Broadcast accepted. Copy the transaction ID for your records. Mine one block to confirm it.");
    }
}
