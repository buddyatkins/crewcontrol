# Set up the crew on a Windows PC

For a person who isn't an engineer. On a Mac, follow [SETUP.md](../SETUP.md) instead.

**This is new.** It was built and tested on Linux, but nobody has set the crew up on a real PC yet. Expect a hitch, and start with a small practice app.

The crew needs Linux. Windows can run one inside itself: Microsoft calls that **WSL**, and the Linux we use is called **Ubuntu**. Orca's window is in Windows. The bots, their tools and your apps' code are in Ubuntu.

## Good to know first

- **No iPhone, iPad or Mac apps.** They can only be built on a Mac. Websites, web apps, servers and tools are what a PC is for.
- **No crew view on your iPhone.** It opens in the PC's own browser only, and without the dials that show how busy the computer is.
- **You need** Windows 11, or Windows 10 version 2004 or newer. The plans and accounts are the same as in [SETUP.md](../SETUP.md#what-you-need).
- **Ubuntu gets at most half of the PC's memory,** unless you change that. A PC with little memory will be slow.

## 1. Put Ubuntu on the PC

1. Open the **Start** menu and type `PowerShell`. Right-click it and choose **Run as administrator**. Windows asks whether that's all right: say yes.
2. Paste this line and press Enter:
   ```powershell
   wsl --install -d Ubuntu
   ```
   You see it download. If it stays at 0.0%, use `wsl --install --web-download -d Ubuntu`.
3. Restart the PC.
4. Open **Ubuntu** from the Start menu, if it didn't open by itself. It asks for a new user name and a password. They are only for Ubuntu. Take a short name in small letters. **You see nothing while you type the password.** That's normal. Remember it: installing something asks for it.

You now have a window with a line that ends in `$`. The crew calls it **the Ubuntu window**. Every line below goes there, not in PowerShell.

Did you have Ubuntu already? Type `lsb_release -rs`. It has to say 24.04 or higher. In PowerShell, `wsl --list --verbose` has to show a 2 behind it.

## 2. Put the tools in Ubuntu

Tools and sign-ins you have in Windows don't count here. Paste these in the Ubuntu window, one at a time.

1. The basic tools. It asks for your Ubuntu password.
   ```sh
   sudo apt update && sudo apt install -y git gh python3 curl
   ```
2. [Claude Code](https://code.claude.com/docs/en/setup), and a line that lets Ubuntu find it by its name. The second one shows nothing when it works.
   ```sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```
   ```sh
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
   ```
3. Close the Ubuntu window and open it again. Type `claude`, press Enter and sign in. If no browser opens, copy the address it shows into your browser. Then type `/exit`.
4. Type `gh auth login` to sign in to GitHub. Answer: GitHub.com, HTTPS, Yes, Login with a web browser. If no browser opens, go to <https://github.com/login/device> and type the code that the window shows.
5. Your name and email address, which go on the crew's saved work. Without them it can't save anything. Put in your own:
   ```sh
   git config --global user.name "Your name"
   ```
   ```sh
   git config --global user.email "you@example.com"
   ```

## 3. Get the crew

In the Ubuntu window, with the crew's GitHub address in place of `<address>`:

```sh
cd ~ && git clone <address>
```

This puts it in your own folder inside Ubuntu. **Never put the crew or your apps on a Windows drive,** such as `C:` (Ubuntu calls it `/mnt/c`). Files can get damaged there.

## 4. Connect Orca to Ubuntu

1. Install [Orca](https://orca.dev) in Windows and open it.
2. Go to **Settings → Remote Orca servers**. Under **WSL hosts**, click **Add WSL distro**, choose Ubuntu, and click **Add host**. If Ubuntu isn't running, that button says **Start and add**. The first time can take a minute.
3. Choose **Add project**. Set **Project host** to Ubuntu, choose **Browse folder**, and pick the crew's folder from step 3.
4. Start a Claude chat in that project and say: **"Set up the crew."**

It has to be a chat in this project, on Ubuntu. The Ubuntu window can't reach Orca, and a chat on Windows can't see the crew's tools.

## 5. Make the bots, and the rest

Go on with [step 2 of SETUP.md](../SETUP.md#the-steps). It's the same on a PC, except for this:

- **Every bot has to live in Ubuntu.** Before you press **Create**, look at the line that says where the bot runs. If it names Windows or this computer, press **Change** and choose Ubuntu. Look at each of the seven cards too. A bot can't be moved afterwards.
- **"A terminal" means the Ubuntu window.**
- **Starting by itself:** instead of Login Items, open **Start → Settings → Apps → Startup** and turn Orca on. Not in the list? Press the Windows key and R, type `shell:appsfolder` and press Enter. Do the same with `shell:startup`. Then drag Orca from the first window into the second.

## Keep the PC awake

The crew works only while the PC is on and awake, you're signed in, and Orca is open.

- In Orca: **Settings → Agents → Keep computer awake**, on. On some PCs the screen then stays on too.
- In Windows: **Start → Settings → System → Power & battery → Screen, sleep, & hibernate timeouts**. Set **Make my device sleep after** to Never for when it's plugged in.
- Keep a laptop plugged in and its lid open.
- Windows sometimes restarts by itself for an update. See below.

## Ubuntu goes quiet after about five minutes

When nothing has used Ubuntu for about five minutes, Orca stops its part there to free memory. **That's normal, and nothing is lost.** It starts again when you open a chat, or when one of the crew's regular checks is due. That takes a few seconds, and Orca has to be open. Crew view may be gone after such a stop: ask for it again.

## After a restart

1. Sign in to Windows and open Orca, if it didn't open by itself.
2. Orca doesn't start Ubuntu just because it opens. Go to **Settings → Remote Orca servers** and click **Start** or **Connect** beside Ubuntu.
3. If you had told the crew to stop, tell the Product Owner "start up". Otherwise its regular checks pick up the work.

Closing Orca ends the chats that are at work in Ubuntu. Tell the Product Owner "wrap up" first.

## Updates

The crew [updates itself](../SETUP.md#later) here too, while the PC is on and Orca is open. That covers CrewControl only. Orca, Windows and Ubuntu have their own updates.

## If something is wrong

| You see | Do this |
|---|---|
| "CrewControl can't run in Windows itself" | The chat or window is in Windows. Open a chat in the project you added on Ubuntu. |
| "Orca can't be reached from here" | You're in the Ubuntu window. Say it in a chat in Orca instead. |
| "CrewControl is on a Windows drive" | Do step 3 again, and add the new folder to Orca. |
| Something you just installed isn't found | Ubuntu has to restart. Closing Orca isn't enough. This stops everything at work in Ubuntu, so tell the Product Owner "wrap up" first. In PowerShell, type `wsl --terminate Ubuntu`. Then click **Start** or **Connect** beside Ubuntu in Orca, as [after a restart](#after-a-restart). |
| A bot says that Claude isn't signed in | It probably lives in Windows. Make it again, on Ubuntu. |

## What isn't certain yet

- Nobody has done these steps from start to finish on a real PC, or left a crew working on one overnight.
- **The bots have full access to Ubuntu, and through it to your files in Windows.** The list of blocked actions refuses the usual ways to start Windows programs, but it isn't a security wall, and it doesn't keep a bot out of your Windows files.
- How the regular checks, the one for updates included, behave when Ubuntu has gone quiet, and pictures of a website, still have to be tried on a PC.
