// Bitcoin2 local development companion. No private keys, remote hosts or other chains.
using System;
using System.Globalization;
using System.IO;
using System.Net;
using System.Runtime.Serialization.Json;
using System.Text;
using System.Text.RegularExpressions;

public sealed class RpcFailure : Exception
{
    public readonly int Code;
    public RpcFailure(int code, string detail) : base(detail) { Code = code; }
}
public sealed class Fault { public int code; public string message; }
public sealed class Reply<T> { public T result; public Fault error; public string id; }
public sealed class Chain { public string chain, bestblockhash; public int blocks; }
public sealed class Balance { public decimal trusted, untrusted_pending, immature; }
public sealed class Balances { public Balance mine; }
public sealed class Wallet { public string walletname; public long txcount; public bool private_keys_enabled; }
public sealed class Address { public bool isvalid; public string address; }
public sealed class Block { public int height, nTx, confirmations; public long time; public string hash; }
public sealed class Funded { public string psbt; public decimal fee; public int changepos; }
public sealed class Signed { public bool complete; public string hex; }
public sealed class Output { public decimal value; public Script scriptPubKey; }
public sealed class Script { public string address; }
public sealed class Transaction { public Output[] vout; }
public sealed class Decoded { public Transaction tx; public decimal? fee; }
public sealed class Ownership { public bool ismine; }
public sealed class Snapshot
{
    public Chain Chain;
    public Balance Balance;
    public Wallet Wallet;
    public bool CanUseWallet { get { return Wallet != null && Wallet.private_keys_enabled; } }
}

internal interface IRpc
{
    T Call<T>(string method, bool wallet, string parameters);
}

internal sealed class Loopback : IRpc
{
    public const string Endpoint = "http://127.0.0.1:28443/";
    public static string CookiePath {
        get {
            string root = Environment.OSVersion.Platform == PlatformID.Win32NT
                ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Bitcoin2")
                : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".bitcoin2");
            if (Environment.OSVersion.Platform == PlatformID.Win32NT) {
                string legacy = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Bitcoin2");
                if (Directory.Exists(legacy)) root=legacy;
            }
            return Path.Combine(root, "bitcoin2dev", ".cookie");
        }
    }
    readonly string auth;
    public Loopback()
    {
        string cookie;
        try { cookie = File.ReadAllText(CookiePath, Encoding.ASCII).Trim(); }
        catch (Exception) { throw new InvalidOperationException("Devnet offline. Start the local node or check its default data directory."); }
        if (!Regex.IsMatch(cookie, @"\A__cookie__:[0-9a-fA-F]{64}\z"))
            throw new InvalidOperationException("Invalid development cookie. Restart the local node.");
        auth = "Basic " + Convert.ToBase64String(Encoding.ASCII.GetBytes(cookie));
    }

    public T Call<T>(string method, bool wallet, string parameters)
    {
        var url = Endpoint + (wallet ? "wallet/demo" : "");
        var request = (HttpWebRequest)WebRequest.Create(url);
        request.Method = "POST";
        request.ContentType = "application/json";
        request.Proxy = null;
        request.AllowAutoRedirect = false;
        request.KeepAlive = false;
        request.Timeout = request.ReadWriteTimeout = 15000;
        request.ServicePoint.Expect100Continue = false;
        request.Headers[HttpRequestHeader.Authorization] = auth;
        var bytes = Encoding.UTF8.GetBytes("{\"jsonrpc\":\"2.0\",\"id\":\"b2\",\"method\":\"" + method + "\",\"params\":[" + parameters + "]}");
        request.ContentLength = bytes.Length;
        try {
            using (var stream = request.GetRequestStream()) stream.Write(bytes, 0, bytes.Length);
            using (var response = (HttpWebResponse)request.GetResponse()) {
                if (response.StatusCode != HttpStatusCode.OK) throw new InvalidOperationException("Devnet rejected the request.");
                using (var body = response.GetResponseStream()) {
                    var serializer = new DataContractJsonSerializer(typeof(Reply<T>));
                    var reply = (Reply<T>)serializer.ReadObject(body);
                    if (reply == null || reply.id != "b2") throw new InvalidOperationException("Unexpected local RPC reply.");
                    if (reply.error != null) throw new RpcFailure(reply.error.code, reply.error.message);
                    return reply.result;
                }
            }
        } catch (WebException e) {
            if (e.Response != null) e.Response.Dispose();
            throw new InvalidOperationException("No response from the local development node. Refresh before retrying.");
        }
    }
}

internal sealed class Devnet
{
    public const string Name = "bitcoin2dev";
    public const string Genesis = "574c79967eec6629411e7c67b91efadb438464741a34a47e49fc4640a98d7fc7";
    internal static readonly CultureInfo US = CultureInfo.InvariantCulture;
    readonly IRpc rpc;
    public Devnet(IRpc local) { rpc = local; }
    public Devnet() : this(new Loopback()) {}
    static void Require(bool value, string error) { if (!value) throw new InvalidOperationException(error); }
    static bool Hash(string s) { return s != null && Regex.IsMatch(s, @"\A[a-f0-9]{64}\z"); }
    static string Quote(string s)
    {
        using (var ms = new MemoryStream()) {
            new DataContractJsonSerializer(typeof(string)).WriteObject(ms,s);
            return Encoding.UTF8.GetString(ms.ToArray());
        }
    }
    public static decimal Amount(string entry)
    {
        decimal amount;
        if (!Regex.IsMatch(entry ?? "", @"\A[0-9]{1,8}(\.[0-9]{1,8})?\z") ||
            !decimal.TryParse(entry, NumberStyles.AllowDecimalPoint, US, out amount) ||
            amount <= 0 || amount > 21000000)
            throw new ArgumentException("Enter a positive amount with up to eight decimal places. Use a decimal point.");
        return amount;
    }
    public static string Coins(decimal n) { return n.ToString("0.########", US); }

    // Each operation checks both identifiers against the same cookie-bound endpoint.
    Chain Verify()
    {
        Chain head = rpc.Call<Chain>("getblockchaininfo", false, "");
        Require(head != null && head.chain == Name && head.blocks >= 0 && Hash(head.bestblockhash),
            "Wrong network. Bitcoin2 devnet only.");
        Require(rpc.Call<string>("getblockhash",false,"0") == Genesis, "Wrong genesis block. No action taken.");
        return head;
    }
    Wallet Demo(bool requireKeys=true)
    {
        Wallet w = rpc.Call<Wallet>("getwalletinfo",true,"");
        Require(w != null && w.walletname == "demo", "Only the local demo wallet is supported.");
        Require(!requireKeys || w.private_keys_enabled, "The demo wallet is watch-only. Wallet actions are disabled.");
        return w;
    }
    public Snapshot Read()
    {
        Snapshot info = new Snapshot { Chain = Verify() };
        string[] loaded = rpc.Call<string[]>("listwallets",false,"");
        if (Array.IndexOf(loaded,"demo") >= 0) {
            info.Wallet = Demo(false);
            if (!info.CanUseWallet) return info;
            info.Balance = rpc.Call<Balances>("getbalances",true,"").mine;
            Require(info.Balance != null, "Could not read the demo wallet balance.");
        }
        return info;
    }
    public Snapshot SetupWallet()
    {
        var state = Read();
        if (state.Wallet != null) return state;
        try { rpc.Call<object>("loadwallet",false,"\"demo\",true"); }
        catch (RpcFailure ex) {
            if (ex.Code != -18) throw;
            rpc.Call<object>("createwallet",false,"\"demo\",false,false,\"\",false,true,true");
        }
        return Read();
    }
    public Block Lookup(int height)
    {
        var chain = Verify();
        Require(height >= 0 && height <= chain.blocks, "Choose an existing block height.");
        string hash = rpc.Call<string>("getblockhash",false,height.ToString(US));
        Require(Hash(hash), "Invalid header hash.");
        var block = rpc.Call<Block>("getblockheader",false,Quote(hash));
        Require(block != null && block.hash == hash && height == block.height, "Block header mismatch.");
        return block;
    }
    static bool AddressFormat(string s)
    {
        return s != null && Regex.IsMatch(s, @"\Adbtwo1[a-z0-9]{39,84}\z");
    }
    void Validate(string s)
    {
        Require(AddressFormat(s), "Enter a Bitcoin2 development address beginning with dbtwo1.");
        var validation = rpc.Call<Address>("validateaddress",false,Quote(s));
        Require(validation != null && validation.isvalid && validation.address == s,
            "This address failed the node’s network or checksum check.");
    }
    public string Receive()
    {
        Verify(); Demo();
        string addr = rpc.Call<string>("getnewaddress",true,"\"\",\"bech32\"");
        Validate(addr);
        Require(rpc.Call<Ownership>("getaddressinfo",true,Quote(addr)).ismine, "Wallet does not own this address.");
        return addr;
    }
    public int Mine(int count)
    {
        Require(count == 1 || count == 101, "Choose 1 or 101 devnet blocks.");
        string address = Receive();
        string[] blocks = rpc.Call<string[]>("generatetoaddress",false,count.ToString(US)+","+Quote(address));
        Require(blocks != null && blocks.Length == count && Array.TrueForAll(blocks, Hash),
            "Block generation incomplete. Refresh to see the current height.");
        return blocks.Length;
    }
    public sealed class Plan
    {
        internal readonly string Psbt;
        public readonly string Address;
        public readonly decimal Value, Fee;
        internal Plan(string addr, decimal value, Funded f) { Address = addr; Value = value; Fee = f.fee; Psbt = f.psbt; }
    }
    public Plan Prepare(string destination, string entry)
    {
        decimal n = Amount(entry);
        Require(AddressFormat(destination),"Use a Bitcoin2 devnet address beginning with dbtwo1.");
        Verify(); Demo();
        Validate(destination);
        // Request PSBT v0 explicitly. Its decoded unsigned transaction exposes the output list for review.
        string parameters = "[],{" + Quote(destination) + ":" + Coins(n) + "},0,{\"fee_rate\":2,\"add_inputs\":true},false,null,0";
        var draft = rpc.Call<Funded>("walletcreatefundedpsbt",true,parameters);
        Require(draft != null && !String.IsNullOrEmpty(draft.psbt) && draft.fee > 0 && draft.fee <= 0.01m,
            "Invalid fee or fee above the 0.01 test coin safety limit.");
        var parsed = rpc.Call<Decoded>("decodepsbt",false,Quote(draft.psbt));
        Require(parsed != null && parsed.fee == draft.fee && parsed.tx != null && parsed.tx.vout != null,
            "The transaction fee could not be verified.");
        var outputs = parsed.tx.vout;
        int change = draft.changepos;
        Require((outputs.Length == 1 && change == -1) || (outputs.Length == 2 && (change == 0 || change == 1)),
            "Unexpected number of outputs.");
        var dest = outputs[change == 0 ? 1 : 0];
        Require(dest.value == n && dest.scriptPubKey != null && dest.scriptPubKey.address == destination,
            "The transaction does not match the requested amount and recipient.");
        if (change >= 0) {
            var script = outputs[change].scriptPubKey;
            Require(script != null && AddressFormat(script.address) &&
                rpc.Call<Ownership>("getaddressinfo",true,Quote(script.address)).ismine,
                "The change address is outside this wallet.");
        }
        return new Plan(destination,n,draft);
    }
    public string Submit(Plan payment)
    {
        if (payment == null) throw new ArgumentException("Review a payment first.");
        Verify(); Demo();
        var signed = rpc.Call<Signed>("walletprocesspsbt",true,Quote(payment.Psbt));
        Require(signed != null && signed.complete && !String.IsNullOrEmpty(signed.hex)
            && Regex.IsMatch(signed.hex, @"\A[0-9a-fA-F]+\z"),"The wallet could not sign this draft.");
        string txid = rpc.Call<string>("sendrawtransaction",false,Quote(signed.hex));
        Require(Hash(txid),"Unexpected transaction response. Check the wallet before retrying.");
        return txid;
    }
    public void Stop() { Verify(); rpc.Call<string>("stop",false,""); }
}
