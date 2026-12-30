# CoreStore Support — Getting Started

A guide for business owners. It takes you from your first sign-in to an AI assistant answering customers on your own website, usually in under an hour.

You'll find the same steps, ticking themselves off as you go, in the **Set up your assistant** guide at the top of the dashboard's Overview.

---

## What CoreStore does for you

- A chat button appears in the corner of your website.
- Visitors ask questions and get answers, any time of day, from information **you** have approved.
- When someone wants a callback or a person to help, the assistant collects their details (only with their permission) and passes them to you.
- You're emailed about every new lead and request, and you track them in the dashboard until they're won, lost or resolved.

The assistant never makes up prices, books appointments or promises anything on your behalf. When it doesn't know, it offers to put the customer in touch with you.

---

## Before you start

You need:

- A CoreStore account. Create one at **www.corestoreai.com/signup**: enter your business's name, your industry and your email address, and we email you a link to choose a password. (If someone on your team invited you instead, follow the link in their email.)
- About an hour.
- The ability to change your website, or the contact details of whoever looks after it.

After that, sign in at **www.corestoreai.com/admin**. If you forget your password, choose **Forgot password?** on the sign-in page. Didn't get the sign-up email? Check your spam folder, then sign up again with the same address and we send it again.

---

## Step 1 — Tell the assistant about your business

**Where:** Business Profile tab.

Fill in:

- **Description:** two or three sentences on what you do and who for.
- **Products and services:** one per line.
- **Business hours:** as you'd write them on your door, for example "Mon–Fri 8am–6pm, Sat 9am–1pm".
- **Contact email:** where customers can reach you.

These are shown to customers next to the chat and used in the assistant's answers. Also worth a minute each:

- **Pricing policy:** what the assistant may say about prices, for example "Give ranges only; every job gets a free written quote."
- **Tone of voice:** for example "Friendly and plain-spoken."
- **When to hand over to a person:** for example "Complaints, emergencies and anything about an existing job."

## Step 2 — Answer your customers' common questions

**Where:** Knowledge Base tab.

This is what the assistant knows. Add one article for each topic customers ask about. Good first articles:

- Prices, or how pricing works ("Quotes are free; most jobs cost between…")
- What's included in your main services
- How to book, and how far ahead
- The areas you cover
- Guarantees, refunds or returns
- What happens after someone contacts you

Write the way you'd answer on the phone. Keep each article to one topic. Only **published** articles are used. Add at least three to begin with.

Later, the **Knowledge Gaps** tab lists questions the assistant couldn't answer. Each one is a hint for your next article.

## Step 3 — Set your timezone, working hours and service areas

**Where:** Website Widget tab, at the bottom.

- **Timezone and working hours:** follow-ups get due times inside your working hours, so a lead that arrives on Friday evening is due Monday morning.
- **Places you serve:** leads from these areas are ranked higher.

## Step 4 — Try your assistant

**Where:** Website Widget tab, "2. Try it". Or choose **Open your customer page** in the setup guide.

Ask the questions your customers ask. If an answer is wrong or missing, fix or add an article in the Knowledge Base and ask again. Changes take effect at once.

A form you submit while trying it creates a real lead or ticket. You can mark it Lost or Resolved afterwards.

## Step 5 — Add your website's address

**Where:** Website Widget tab, "1. Your website and how the assistant looks".

Type your website's address exactly as it appears in your browser's address bar, without anything after the domain. For example: `https://www.yourbusiness.com`.

- If your site works both with and without `www`, list both.
- `http` and `https` count as different addresses.

The assistant only appears on websites you list, so nobody can put your assistant on their own site.

You can also choose the button colour and the first message visitors see.

## Step 6 — Put the assistant on your website

**Where:** Website Widget tab, "3. Add the code to your website".

1. Choose **Copy code**. It copies one line that starts with `<script`.
2. Paste it into your website so it's on every page. The tab has instructions for WordPress, Wix, Squarespace, Shopify, GoDaddy Website Builder, Webflow and hand-built websites.
3. Save **and publish** the change.

The line contains no password, so it's safe to email to whoever looks after your website.

**Check it's working:**

1. Open your website in a private or incognito window.
2. A round chat button appears in the bottom-right corner within a few seconds.
3. Open it and ask a question.
4. Back in the dashboard, choose **Refresh records**. "Is it on your website?" at the top of the Website Widget tab shows your website as **working**.

**If the button doesn't appear:**

| Likely cause | What to do |
|---|---|
| The change isn't live | Save *and* publish. If your site uses a caching plugin or service, clear its cache |
| The address isn't listed exactly | Compare step 5 with your browser's address bar: `www` and `https` must match |
| The code is in an "HTML" or "Embed" block | Those put the code in a small box on one page. Use your builder's site-wide or footer code setting instead |
| An ad or privacy blocker | Try again with browser extensions turned off |
| Still stuck | Open your browser's developer console on your website (F12 on most computers). A line starting "CoreStore widget:" says what went wrong |

**Options:** to put the button in the bottom-left corner, add `data-position="left"` before `async` in the line you pasted. To take the assistant off your website, delete the line. To switch it off on every website at once, remove your addresses from step 5.

**A "Chat with us" button of your own (optional, for whoever looks after your website):** once the line is on the page, a button or link can open the assistant with `CoreStoreWidget.open()`, or open it and ask a question for the visitor with `CoreStoreWidget.ask("Do you repair flat roofs?")`. For example: `<button onclick="CoreStoreWidget.ask('What areas do you cover?')">Ask about our service area</button>`.

## Step 7 — Choose who is emailed about new leads

**Where:** Alerts tab, "Who receives alerts".

By default, alerts go to the owners' sign-in email addresses. Add other addresses here, one per line, if someone else should be told. The Alerts tab also shows whether each email was sent, and whether it was delivered when delivery reports are set up.

## Step 8 (optional) — Invite your team

**Where:** Team tab.

Give each person their own sign-in. They get an email invitation, valid for 7 days.

| Role | Can |
|---|---|
| Agent | Work on leads, support tickets and follow-ups |
| Administrator | Everything an agent can, plus the knowledge base, settings, alerts and privacy |
| Owner | Everything, including managing the team |

---

## Day to day

1. **An email arrives** for each new lead or support request, with a link to it.
2. **Action Center** lists follow-ups that are due, most urgent first.
3. **Open the lead,** contact the customer, and record what happened: a note, a contact attempt, then Contacted, Qualified, Won or Lost.
4. **Overview → Results** shows how many conversations became leads, and how many leads you won, over the period you choose.
5. **Once a week,** check Knowledge Gaps and add articles for the questions it lists.

## Privacy, in short

- Customers are told they're chatting with an AI assistant.
- Their contact details are only sent to you when they agree, and marketing permission is a separate, unticked choice.
- They can ask for their information to be deleted. Requests appear in the Privacy tab for an owner to approve.
- Records are deleted automatically after the period set in the Privacy tab.

## Getting help

If something isn't working and this guide doesn't cover it, contact whoever set up your CoreStore account. Tell them what you did, what you expected and what happened instead. A screenshot helps.
