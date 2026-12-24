<!-- Written by the Project Manager for the owner when a reviewed urgent fix (P0/P1, undo couldn't help) is ready to go live; brought to the owner by the Product Owner. Draft facts come from the Incident report, the fix ticket and the Reviewer's PASS. Plain language. The Release bot ships only after 👍. -->

# Quick fix ready: <what it fixes, in one plain sentence>

**What the fix changes:** <what users will see or be able to do again. Mention anything that will look different.>

**Why it can't wait:** <what users are missing right now, how many, since when, and why putting back the previous version doesn't help>

**How it was checked:** <plain: "The team reviewed it and all the usual checks pass." Say honestly that it skips staging, so they can't try it first.>

**Until you tap Ship the fix:** <what keeps happening for users. Then: "It doesn't go live without your OK. If you tap Wait, it stays ready and we'll ask again in 2 hours.">

**[👍 Ship the fix]**  ·  **[Wait]**

---

## Example

# Quick fix ready: card payments work again

**What the fix changes:** People can pay by card again. The payment screen looks the same; there's one extra "Confirming with your bank…" step that takes a second or two.

**Why it can't wait:** Since about 9 am today, every card payment has failed with "Something went wrong". Around 40 people have tried and given up. Our payment provider changed how they confirm payments, so putting back an older version of the app doesn't help.

**How it was checked:** The team reviewed the fix and all the usual checks pass, including test payments in the payment provider's test mode. Because it's urgent, it goes straight live without a stop on staging, so you can't try it first.

**Until you tap Ship the fix:** Card payments keep failing. The fix doesn't go live without your OK. If you tap Wait, it stays ready and we'll ask you again in 2 hours.

**[👍 Ship the fix]**  ·  **[Wait]**
