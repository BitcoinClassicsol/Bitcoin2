using System;

// Build separately from the desktop executable. Integration mode is only for a fresh temporary devnet.
internal sealed class WrongNode : IRpc
{
    public bool matchName;
    public int calls;
    public T Call<T>(string method, bool wallet, string parameters)
    {
        calls++;
        if(wallet) throw new Exception("Wallet called on an unverified chain");
        if(method=="getblockchaininfo")
            return (T)(object)new Chain{chain=matchName?"bitcoin2dev":"main",blocks=1,bestblockhash=new string('a',64)};
        if(method=="getblockhash")return (T)(object)new string('b',64);
        throw new Exception("Unexpected call "+method);
    }
}

internal sealed class WatchOnlyNode : IRpc
{
    public T Call<T>(string method, bool wallet, string parameters)
    {
        if(method=="getblockchaininfo")return (T)(object)new Chain{chain=Devnet.Name,blocks=0,bestblockhash=Devnet.Genesis};
        if(method=="getblockhash")return (T)(object)Devnet.Genesis;
        if(method=="listwallets")return (T)(object)new[]{"demo"};
        if(method=="getwalletinfo" && wallet)return (T)(object)new Wallet{walletname="demo",private_keys_enabled=false};
        throw new Exception("Unexpected watch-only call "+method);
    }
}

internal static class Tests
{
    static void Check(bool pass,string message) {if(!pass)throw new Exception(message);}
    static void Reject(Action action) {
        try {action();}
        catch(ArgumentException){return;}
        catch(InvalidOperationException){return;}
        throw new Exception("Expected request rejection");
    }
    static void Main(string[] args)
    {
        foreach(string bad in new[]{"0","-1","1,2","1e3","0.000000001","21000001","0x1","","1.2.3"})Reject(()=>Devnet.Amount(bad));
        Check(Devnet.Amount("0.00000001")==0.00000001m,"Minimum unit");
        var wrong=new WrongNode(); var disabled=new Devnet(wrong);
        Reject(()=>disabled.Receive());Check(wrong.calls==1,"Chain guard");
        wrong.matchName=true;
        Reject(()=>disabled.SetupWallet());Reject(()=>disabled.Mine(1));Reject(()=>disabled.Stop());
        Check(wrong.calls==7,"Genesis guard");
        Reject(()=>disabled.Prepare("bc1"+new string('q',40),"1"));
        Reject(()=>disabled.Mine(102));Check(wrong.calls==7,"Unsupported address or block count should fail locally");
        var watch=new Devnet(new WatchOnlyNode());
        Snapshot watchState=watch.Read();
        Check(watchState.Wallet!=null && !watchState.CanUseWallet && watchState.Balance==null,"Watch-only wallet gating");
        Reject(()=>watch.Receive());Reject(()=>watch.Mine(101));Reject(()=>watch.Prepare("dbtwo1"+new string('q',39),"1"));
        Console.WriteLine("Amount, chain, genesis, mining, watch-only, and destination guards passed.");
        if(args.Length!=1 || args[0]!="--fresh-devnet")return;
        var local=new Devnet();
        Snapshot start=local.Read();
        Check(start.Chain.blocks==0 && start.Wallet==null,"Use a fresh disposable devnet.");
        var loaded=local.SetupWallet();Check(loaded.Wallet.walletname=="demo","Wallet not ready");
        Console.WriteLine("Wallet creation passed.");
        string target=local.Receive();Check(target.StartsWith("dbtwo1"),"Address prefix");
        Reject(()=>local.Prepare(target.Substring(0,target.Length-1)+(target.EndsWith("x")?"y":"x"),"1"));
        Check(local.Lookup(0).hash==Devnet.Genesis,"Genesis lookup");
        Check(local.Mine(101)==101,"Maturity mining");
        Snapshot funded=local.Read();Check(funded.Balance.trusted>0,"No spendable balance");
        Console.WriteLine("Address, genesis, mining and balance passed at "+funded.Chain.blocks+" blocks.");
        var draft=local.Prepare(target,"0.75");
        Check(draft.Fee>0&&draft.Value==0.75m,"Fee and amount");
        Check(local.Read().Wallet.txcount==funded.Wallet.txcount,"Draft was broadcast before confirmation");
        string tx=local.Submit(draft);
        Check(tx.Length==64,"No transaction ID");
        Check(local.Mine(1)==1,"Failed to mine confirmation");
        Block b=local.Lookup(102);Check(b.nTx>=2 && b.confirmations==1,"Transfer not mined");
        Console.WriteLine("Signed reviewed draft, verified inclusion in block 102. Fee "+Devnet.Coins(draft.Fee)+" BTC2. TXID "+tx);
    }
}
