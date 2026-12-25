# Table Bank

Table Bank replaces paper money in a physical game of Monopoly. One laptop runs the bank. Two to six players can check balances, pay each other, collect rent and claim card rewards from their browsers. Keep the board, dice, deeds, buildings and cards at the table.

## Download and run

1. [Download the ZIP](https://github.com/HarryBorishade/table-bank/archive/refs/heads/main.zip) and extract it. You can also choose **Code → Download ZIP** on GitHub.
2. Install [Python 3.10 or later](https://www.python.org/downloads/) on the banker’s laptop. Table Bank uses the Python standard library. Players only need a browser and Tailscale.
3. Install [Tailscale](https://tailscale.com/download) on the laptop and each player’s device. Sign in and connect. Give players access to the laptop through the same Tailscale network or [device sharing](https://tailscale.com/docs/how-to/share-machines).
4. On Windows, double-click [Start Bank.cmd](<Start Bank.cmd>) in the extracted folder. On macOS or Linux, open a terminal in that folder and run `python3 bank.py`. On Windows you can also run `python bank.py`.
5. Keep the server window open. The banker page should open automatically. If it doesn’t, open [http://127.0.0.1:8765](http://127.0.0.1:8765) on the laptop.

## Start a game

1. Choose **UK Classic · London** for Old Kent Road and Mayfair, or **US Classic · Atlantic City** for Mediterranean Avenue and Boardwalk. Enter two to six names. The banker can play as Player 1.
2. Choose **Strict** or **House rules**, select **Start game** and open **Invite players**.
3. Share the full player address shown there, including the port. Each player opens it on their own device with Tailscale connected. The app uses a Tailscale Serve HTTPS address when it finds a matching route. Otherwise it uses the banker’s Tailscale IPv4 address and port 8766.
4. Give each player their own eight-digit code privately. Each code works once. Refresh the same browser to return to the wallet. **Replace code** disconnects the old browser and creates a fresh code.

## Managing players during a game

On the banker screen, use **+ Add player** in the Players section to add someone to the current game. They start with the edition’s normal starting balance. Open **Invite players** to give them their one-use code. A game can have up to six active players; player names must be unique.

Choose **Remove** next to an active player to disconnect their phone and mark them out of the game. Their name and past activity remain in the ledger. Their debts are handled like bankruptcy: debts they owe are cleared, and debts owed to them go to the bank. Resolve their physical assets at the table. At least one active player must remain. Removal can be undone while it is the latest activity entry; use **Invite players → Replace code** afterward if the player needs to reconnect.

**Try a payment.** In Strict mode, have a player select **Cards → Community Chest → Beauty contest · second prize** and send the claim. The banker checks the physical card and selects **Approve**. On the UK board the player’s balance rises from £1,500 to £1,510.

## At the table

- **Pay** sends cash to another player. For a trade, agree the physical exchange first. The person paying the difference chooses **Trade** and enters the cash amount. Exchange the items once the payment appears in Activity. A straight swap needs no entry.
- **Collect** requests rent or another payment. The banker can enforce it by choosing the payer, recipient and amount. Use either Pay or Collect once per bill. Check the physical deed and ask for rent before the next player rolls.
- **Bank** covers GO, taxes, Jail, purchases, auctions, buildings and mortgages. Enter the full printed building price when selling. The bank pays half. For mortgage payments enter the printed mortgage value. The app calculates 10% interest rounded up to the next whole unit.
- **Cards** lets you select the card just drawn. For repairs enter the actual house and hotel counts. For a movement card, select the Chance square and any owner requesting rent. The app includes GO salary when due. For nearest utility use a fresh two-dice total. For nearest station enter the number of stations the owner holds.
- **Unpaid bills** show what remains after the bank takes the available cash for compulsory payments. Incoming funds pay outstanding bills first. Raise cash by selling buildings or mortgaging deeds. The banker can declare bankruptcy after the player exhausts their options. Handle the physical assets and any resulting auctions at the table.
- **Activity** shows the shared receipts. The banker can undo the most recent posting, including the balances and unpaid bills it changed.

## Checking claims

**Strict** requires banker approval for every phone entry. The banker reviews and confirms entries made on the laptop directly. Check the physical card, dice or deed before approving. The app cannot observe a roll or detect an unreported landing.

**House rules** posts ordinary transfers and fixed rewards immediately. A repeated claim of the same reward within one minute goes to the banker. In Activity, another player can challenge any card claim recorded for a player, including claims the banker approved. Players can also challenge another player’s unreviewed bank reward. The banker checks the physical card and decides whether to keep or overturn the claim. Overturning reverses amounts already paid and cancels unpaid debt from the claim; if the money has been spent, affected players may owe the reversal. This can discourage cheating, but cannot verify that a physical card was actually drawn. Requests to charge another player, birthday collections and amounts based on deeds still require the banker.

## Saving and privacy

Keep the laptop awake while playing. Press Ctrl+C in the server window to stop. Starting the app again resumes the latest game. **New game** archives the previous ledger and gives everyone new codes.

The banker page listens on the laptop’s loopback address. The player page listens on the Tailscale IPv4 address for direct connections. With Tailscale Serve, it listens on a separate loopback port behind the HTTPS proxy. Players in the game can see each other’s names, balances and receipts. Use nicknames if you prefer.

The SQLite database contains the ledger, seat codes and browser sessions. Keep it private. The default location is `%LOCALAPPDATA%\TableBank\bank.sqlite` on Windows and `~/TableBank/bank.sqlite` on macOS and Linux. The public download contains the app and artwork.

## Connection help

- **No player address**. Connect Tailscale and restart the bank. If the app still cannot find the address, run `tailscale ip -4` on the laptop. Start the bank with `python bank.py --address YOUR_TAILSCALE_IP`, replacing the placeholder with that address. Use `python3` on macOS or Linux.
- **Phone cannot connect**. Check that the phone can reach the laptop through Tailscale and the laptop is awake. For direct connections, check that the host firewall allows TCP port 8766 on its Tailscale interface. Use the exact address in **Invite players**. [Tailscale connection guide](https://tailscale.com/docs/how-to/connect-to-devices)
- **Another project opens**. Check the port in the link. If your laptop already serves another app at its default HTTPS address, use a separate port for Table Bank. Check `tailscale serve status` first. If 8443 is free, stop Table Bank and run `tailscale serve --bg --https=8443 http://127.0.0.1:8766`. Restart Table Bank, then use the full HTTPS address ending in `:8443`. If the app cannot read the Serve configuration, run `python bank.py --serve-url YOUR_HTTPS_URL` with the URL printed by Tailscale. [Tailscale Serve guide](https://tailscale.com/docs/reference/tailscale-cli/serve)
- **Port already in use**. Check whether the bank is already running. To change ports, run `python bank.py --port 9000`. The banker uses 9000 and the players use 9001.

### Limit Tailscale access to Table Bank

A URL is not an access control. Tailscale grants can limit players to the machine running Table Bank and a specific port, so changing the URL to Gerald's port does not grant access. Tailscale rules apply to devices and ports, not URL paths; if both apps use the same port, give them separate ports or add access control in the apps themselves.

1. Invite each player as an individual user in the Tailscale admin console. Do not share your own Tailscale login or make players admins.
2. In **Access controls**, create a group for the players and add their Tailscale login emails. Tag the Table Bank Tailscale device `tag:table-bank` in **Machines**. If Table Bank runs as a separate Tailscale device, tag that device, not Gerald's.
3. Add the matching sections to your existing tailnet policy:

   ```json
   "groups": {
     "group:table-bank-players": [
       "player1@example.com",
       "player2@example.com"
     ]
   },
   "tagOwners": {
     "tag:table-bank": ["autogroup:admin"]
   },
   "grants": [
     {
       "src": ["group:table-bank-players"],
       "dst": ["tag:table-bank"],
       "ip": ["tcp:8443"]
     }
   ]
   ```

   This example allows those players to reach Table Bank's Tailscale Serve HTTPS port 8443. If **Invite players** instead gives you a direct Tailscale IP address ending in `:8766`, allow `tcp:8766` instead and share that exact address. Allow only the port used by the player address.
4. Check the whole policy before saving. Tailscale rules add permissions together: remove or narrow any broad rule such as `*` to `*:*`, and check for other grants that give the player group access to Gerald. Keep your own administrator access. If any other rule allows Gerald's port, players may still reach it. [Tailscale grants guide](https://tailscale.com/docs/features/access-control/grants)
5. Give players the exact address shown in **Invite players**. With Serve on port 8443, it should include `:8443`. A denied connection stays denied even if someone changes the port in the URL.

## Editions

The UK profile uses the London Classic 00009-era board with the pre-2021 decks. The US profile uses the corresponding Atlantic City names. Both start at 1,500 and use 16 cards per deck. The nearest-station card appears twice.

For different card packs or themed sets, select **Other edition**. Enter the currency, starting cash, GO salary, two taxes and Jail fee. Use **Cards** for a manual payment with the reason and amount from the physical card. The banker reviews these entries.

Sources for the Classic profiles include the [UK box history](https://www.worldofmonopoly.com/europe/uk/country/classic/2015.php), [Classic card lists](https://www.monopolyland.com/list-monopoly-Chance-community-chest-cards/), [Hasbro Classic rules](https://richunclepennybags.co.uk/wp-content/uploads/2022/11/Monopoly-classic-rules-instructions.pdf) and [Hasbro’s announcement of the Community Chest update](https://newsroom.hasbro.com/news-releases/news-release-details/monopoly-game-updating-community-chest-cards).

Table Bank is an independent companion app. Monopoly is a trademark of Hasbro. The wallet uses an original AI-generated illustration.
