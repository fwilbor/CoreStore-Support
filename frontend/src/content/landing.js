// ==========================================
// CORESTORE AI: marketing page content
// ==========================================
//
// Everything a non-developer may want to change is
// here: prices, plan names, the feature list, the
// questions and answers, and the industries offered
// on the sign-up form. The page itself is
// components/LandingPage.jsx.


// Prices are placeholders from the v0.7 commercial
// specification's pilot hypothesis (setup $299 to
// $599, $149 to $249 a month). Change them here.

export const PRICING_NOTE =
  "Pilot pricing. Final figures are being confirmed " +
  "with pilot customers, and nothing is charged when " +
  "you create your account.";

export const PLANS = [
  {
    id: "starter",
    name: "Starter",
    monthly: 149,
    setup: 299,
    summary:
      "You set up your assistant with the guided " +
      "checklist. Most owners finish in under an hour.",
    includes: [
      "AI assistant on your website, day and night",
      "Answers only from information you approve",
      "Lead and callback capture with the visitor's consent",
      "Email alerts and follow-up tasks",
      "Owner dashboard with leads, requests and results",
      "Email support",
    ],
    action: "Create your account",
  },
  {
    id: "assisted",
    name: "Assisted",
    monthly: 249,
    setup: 599,
    highlight: true,
    summary:
      "We set it up with you: your profile, your first " +
      "articles from your website and brochures, and " +
      "the install on your site.",
    includes: [
      "Everything in Starter",
      "Set-up session with a CoreStore specialist",
      "Your first knowledge articles written for you",
      "Install done for you on your website builder",
      "Monthly review of unanswered questions",
      "Priority support",
    ],
    action: "Create your account",
  },
];


export const FEATURES = [
  {
    icon: "BookOpenCheck",
    title: "Answers from your own information",
    text:
      "The assistant replies using the articles you " +
      "publish: services, prices, hours, policies. It " +
      "never invents a price or a promise. When it " +
      "doesn't know, it offers to put the visitor in " +
      "touch with you.",
  },
  {
    icon: "UserRoundPlus",
    title: "Turns questions into leads",
    text:
      "When a visitor wants a quote or a callback, the " +
      "assistant asks only what's missing, shows them " +
      "a summary, and asks their permission before " +
      "sending it to you.",
  },
  {
    icon: "Handshake",
    title: "Hands the rest to a person",
    text:
      "Anyone can ask for a human at any time. Their " +
      "request reaches you as a support ticket, with " +
      "the conversation attached if they choose.",
  },
  {
    icon: "BellRing",
    title: "Alerts and follow-ups",
    text:
      "Every new lead and request is emailed to you " +
      "and becomes a follow-up task with a due time, " +
      "so nothing waits unnoticed.",
  },
  {
    icon: "Code2",
    title: "On your website in minutes",
    text:
      "One line of code, with step-by-step instructions " +
      "for WordPress, Wix, Squarespace, Shopify, GoDaddy " +
      "Website Builder and Webflow.",
  },
  {
    icon: "ShieldCheck",
    title: "Your customers' data, handled with care",
    text:
      "Consent before details are collected, retention " +
      "periods you control, deletion requests in one " +
      "place, and team roles for who sees what.",
  },
];


export const STEPS = [
  {
    title: "Create your account",
    text:
      "Enter your business name and email address. " +
      "We email you a link to choose a password.",
  },
  {
    title: "Tell the assistant about your business",
    text:
      "A guided checklist walks you through your " +
      "profile, hours and your first three articles. " +
      "Try it before anyone else sees it.",
  },
  {
    title: "Add one line to your website",
    text:
      "Paste the install line into your website " +
      "builder. The chat button appears, and you're " +
      "emailed about every lead.",
  },
];


export const QUESTIONS = [
  {
    question: "Will it make things up?",
    answer:
      "No. The assistant answers from the articles you " +
      "publish and says so. If the answer isn't in your " +
      "information, it says it doesn't know and offers " +
      "to pass the question to you. Unanswered " +
      "questions are listed in your dashboard so you " +
      "can add the answer.",
  },
  {
    question: "What happens when a visitor wants a person?",
    answer:
      "They ask, and the assistant takes their details " +
      "with their permission. You get an email and a " +
      "support request in your dashboard, with the " +
      "chat attached if the visitor chose to include " +
      "it.",
  },
  {
    question: "What do I need to install?",
    answer:
      "One line of code on your website, pasted into " +
      "your website builder's custom-code or footer " +
      "setting. The dashboard gives the exact steps for " +
      "WordPress, Wix, Squarespace, Shopify, GoDaddy " +
      "Website Builder, Webflow and other sites, and " +
      "shows you when the button has been seen on " +
      "your site.",
  },
  {
    question: "Who sees my customers' details?",
    answer:
      "You and the people you invite to your team. " +
      "Each business sees only its own information. " +
      "Visitors are told what is collected and can " +
      "ask for their details to be deleted.",
  },
  {
    question: "Does the AI usage cost extra?",
    answer:
      "The AI usage is included, within a daily " +
      "allowance that covers normal use for a small " +
      "business. If a business approaches it, we talk " +
      "to you before anything changes.",
  },
  {
    question: "How does the pilot work?",
    answer:
      "Create your account and set up your assistant. " +
      "Nothing is charged at sign-up. We'll get in " +
      "touch to agree your pilot plan, and you're not " +
      "billed until you've agreed to it.",
  },
];


// "Try it yourself": the assistant on the front page
// is the real product, running for CoreStore's own
// business. Each entry is a claim and a question a
// visitor can put to it to check the claim. The
// question is sent as typed, so word it as a
// customer would.

export const TRY_IT = [
  {
    claim: "It won't make things up",
    detail:
      "Ask for something CoreStore doesn't offer. It " +
      "should say so and offer a person, not invent " +
      "a price.",
    question:
      "How much would you charge to redesign my " +
      "50-page website?",
  },
  {
    claim: "It shows where answers come from",
    detail:
      "Ask how installation works. The answer names " +
      "the article it came from.",
    question: "How do I install it on my website?",
  },
  {
    claim: "It asks before taking your details",
    detail:
      "Ask for a callback. It gathers what's needed, " +
      "shows you a summary and asks your permission " +
      "before sending anything.",
    question: "Can someone call me back tomorrow about a pilot?",
  },
  {
    claim: "You can always reach a person",
    detail:
      "Ask for a human. The request becomes a " +
      "support ticket for the team.",
    question: "I'd rather talk to a person, please.",
  },
];


// Where CoreStore is, said plainly. Shown beside
// the try-it buttons in place of the customer
// logos and quotes a pilot-stage product does not
// yet have.

export const PILOT_NOTE = {
  title: "Where we are, honestly",
  paragraphs: [
    "CoreStore AI is in its first commercial pilot. " +
    "You won't find customer logos or testimonials on " +
    "this page because we don't have them yet, and we " +
    "won't invent any.",

    "What we can show you is the product itself: the " +
    "assistant on this page is the real thing, running " +
    "on our own website and answering from a handful of " +
    "published articles about CoreStore. Every rule we " +
    "describe above, you can test here.",

    "We're taking on a small number of pilot businesses, " +
    "home-improvement and home-services companies first, " +
    "at the pilot prices below. Pilot businesses get a " +
    "direct line to the people building it and a say in " +
    "what comes next.",
  ],
};


// Offered on the sign-up form. The value is stored
// as the business's industry.

export const INDUSTRIES = [
  "Home improvement and contractors",
  "Home services (plumbing, HVAC, electrical, cleaning)",
  "Automotive",
  "Health, dental and wellness",
  "Professional services (legal, accounting, consulting)",
  "Real estate",
  "Retail and e-commerce",
  "Restaurants and food",
  "Education and training",
  "Other",
];
