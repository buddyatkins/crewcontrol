<!-- Drafted by the Release bot, checked by the Project Manager and brought to the owner by the Product Owner whenever a project needs an account, a payment or a domain that only the owner can create. One card per thing. Plain language, numbered steps, screenshots where possible. Never ask for a password, key or code in chat. -->

# Set-up step: <what to create, buy or pay for, in a few words>

**What:** <the service and what you're creating there, in one sentence>

**Why:** <what it lets the app or the team do, in owner terms>

**Cost:** <$x a month \| $x a year \| free> <what the price covers; when it's charged; how to cancel later>
<If there's a choice of plan, give 2–3 with a recommendation:>
- **<Plan A>** (recommended) — <$/month> · <what you get>
- **<Plan B>** — <$/month> · <what you get>

**Takes about:** <n> minutes

## Steps
<Numbered, one action each. Say exactly what to click and what to type. Add a screenshot under any step where it's easy to get lost.>
1. <Open <link>.>
2. <…>
   ![<what this screen looks like>](<link>)
3. <…>

## Keeping passwords and keys safe
<Include whenever a password, key or code is involved. Never ask the owner to send one in chat, email or Slack.>
- Your password stays with you. Don't send it to us.
- When a step gives you a key or code, don't copy it anywhere except the box we tell you to paste it into: <GitHub's secret page for staging or for the live app \| the hosting company's own settings page>. Those boxes hide what you paste, so nobody can read it back, including us.
- If you paste one in the wrong place by accident, tell us with **Help me**. We'll help you cancel it and make a new one. That's quick and nothing bad happens.

## What to send back
<Only things that are safe to share. Usually: tap Done. Sometimes: the account email or the name you chose.>
- <…>

**If you do nothing:** <what waits, and what keeps moving; never that the team goes ahead by itself>

**[Done]**  ·  **[Help me]**  <Help me: the team walks you through it one step at a time, or changes the plan if a step doesn't match what you see.>

---

## Signing in as the test account

<Use this once the app is online, one card for each copy, and again when the Monitor finds it signed out.>

# Set-up step: sign in to your <practice | live> app as its test user

**What:** Sign in once as <test user>, the made-up person we use to try your app.

**Why:** Then we can check the app the way a real user sees it. We never see or handle the password.

**Cost:** free

**Takes about:** 2 minutes

## Steps
1. In Orca, open the browser and go to <link>.
2. Sign in as <test user>. The password is <where the owner keeps it, never the password itself>.
3. When you see <the first screen>, leave it signed in and tap **Done**.

**If you do nothing:** we can't try what comes after signing in, so <what waits>. The rest carries on.

**[Done]**  ·  **[Help me]**

---

## Example

# Set-up step: create the hosting account for your app

**What:** An account with Render, the company that will run both copies of your app: the live one your users see, and staging, where you try new things first.

**Why:** Your app needs somewhere to live on the internet. The account must be in your name so you own it and get the bills. The team can then put new versions live without needing your password.

**Cost:** About $26 a month, charged monthly to your card. You can cancel any time from the account's billing page.
- **Starter** (recommended) — $26 a month · both copies of the app plus their data storage. Plenty for your first few thousand users.
- **Free** — $0 · the app goes to sleep when nobody's using it, so the first visit each time takes about a minute. Fine for trying things out, not for real users.

**Takes about:** 15 minutes

## Steps
1. Open render.com and click **Get Started**.
2. Sign up with your own email address, the one you use for business. Choose a strong password and keep it to yourself.
3. When it asks, turn on **two-step sign-in** (a code from your phone each time you sign in). This protects your app if your password ever leaks.
4. Go to **Billing**, add your card, and choose **Starter**.
5. Click your name at the top right, then **Account Settings**, then **API Keys**, then **Create API Key**. Name it `CrewControl staging`. A long code appears. Don't copy it anywhere yet; leave this page open.
   ![The API Keys page with the new key showing](<link>)
6. In a new tab, open <link to the project's GitHub page for the staging secrets>. Click **Add environment secret**. For the name, type exactly `RENDER_API_KEY`. For the value, paste the code from step 5. Click **Add secret**.
7. Back on Render, create a second key the same way, named `CrewControl live`.
8. Open <link to the GitHub page for the live app's secrets> and add it the same way: name `RENDER_API_KEY`, value the new code. Click **Add secret**.
9. Close the Render tab. You won't need those codes again; if one is ever needed, we'll just make a new one.

## Keeping passwords and keys safe
- Your password stays with you. Don't send it to us.
- The codes from steps 5 and 7 go only into the two GitHub boxes in steps 6 and 8. Those boxes hide what you paste, so nobody can read it back, including us.
- If you paste a code in the wrong place by accident, tap **Help me**. We'll help you cancel it and make a new one.

## What to send back
- Just tap **Done**. We'll check that both copies of the app can reach the account and tell you if anything's missing.

**If you do nothing:** The set-up for your app waits here. The team keeps building and checking the first features in the meantime, but nothing can go live until this is done.

**[Done]**  ·  **[Help me]**
