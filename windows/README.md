# Bitcoin2 desktop companion

This Windows prototype controls a local Bitcoin2 development node. BTC2 on this network has **no monetary value**. A Bitcoin address, exchange deposit address or real BTC cannot be used here.

## Start the desktop

1. Use a trusted Windows build of the matching Bitcoin2 daemon with wallet support. Place `bitcoin2d.exe` and its required runtime files alongside `Bitcoin2.exe` in a local folder. The Linux daemon cannot run as a Windows executable.
2. Run `Bitcoin2.exe` on Windows with .NET Framework 4.7.2 or 4.8. Choose **Start local node** and check the displayed executable path before approving. If the node is already running with the settings below, choose **Refresh**.
3. Wait for **Genesis verified**. Choose **Open demo wallet** to load or create the local wallet named `demo`. A new wallet is unencrypted and set to load on startup. Use a disposable environment only.
4. Choose **Mine 101 blocks** to mature the first block reward. **New address** gives you a fresh `dbtwo1` address owned by the wallet. Copy it to try a payment to yourself.
5. Enter the address and amount, then choose **Review payment**. Check the full address, fee and total. Choosing **No** discards the draft. Choosing **Yes** asks the node to sign and broadcast it. Copy the transaction ID and mine one more block to confirm. Inspect the new height under **Block explorer**. Use **Refresh** after changes made in other clients.
6. Choose **Stop** to shut down the local daemon. Closing the window leaves it running.

A local self-payment returns the principal to the same wallet. The fee, block rewards and maturity changes affect the displayed totals. If a submission times out, check the demo wallet's transaction history before trying again.

## Connection and limits

The only endpoint is `http://127.0.0.1:28443/`. The app disables HTTP proxies and redirects. The node reads and stores keys. The desktop reads the local RPC cookie and never requests a seed, private key or wallet password. Keep the cookie, wallet data and node folder private. Use a trusted node and machine. Checking the chain identifiers cannot protect against a malicious local daemon.

The launcher runs only the adjacent Windows binary with these arguments.

```text
bitcoin2d.exe -chain=bitcoin2dev -server=1 -rpcport=28443 -fallbackfee=0.0002 -listen=0 -connect=0 -dnsseed=0 -discover=0 -noconf
```

It uses the default data directory and ignores the configuration file. The cookie is at `%LOCALAPPDATA%\Bitcoin2\bitcoin2dev\.cookie`, or `%APPDATA%\Bitcoin2\bitcoin2dev\.cookie` when a legacy roaming directory exists. A Linux Mono test uses `~/.bitcoin2/bitcoin2dev/.cookie`. Each operation checks both `bitcoin2dev` and genesis `574c79967eec6629411e7c67b91efadb438464741a34a47e49fc4640a98d7fc7`.

Only lowercase Bitcoin2 devnet witness addresses are accepted. The node validates the checksum. The client requests a PSBT v0 at two smallest units per virtual byte, checks the recipient, amount, fee and wallet-owned change before review, and rejects fees above 0.01 BTC2. The desktop does not unlock encrypted wallets or support hardware signers. No production network, cross-chain exchange or real payment service is provided.

## Build and test

On Windows, run `build.cmd` in this directory. It uses the .NET Framework C# compiler, embeds the icon and runs offline guard tests. The resulting desktop executable is unsigned.

To compile from Linux with Mono and Windows Forms references installed, run these commands from this directory.

```sh
mcs -target:winexe -optimize+ -win32icon:Bitcoin2.ico -resource:Bitcoin2.ico,Bitcoin2.ico -r:System.Runtime.Serialization -r:System.Xml -r:System.Drawing -r:System.Windows.Forms -out:Bitcoin2.exe Devnet.cs Desktop.cs
bash ./devnet-test.sh /absolute/path/to/bitcoin2d
```

The Linux integration test requires port 28443 to be free. It creates a temporary home, starts a development-only node, exercises wallet creation, receiving, fee review, signing, broadcasting and block inclusion, then deletes the temporary home. Offline tests check malformed amounts, foreign chains, mismatched genesis and unsupported outputs. The companion has been exercised on Mono with a Linux Bitcoin2 development node. Native Windows launch and packaging still need a Windows test.
