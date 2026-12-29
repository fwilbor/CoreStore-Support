// ==========================================
// CORESTORE SUPPORT v0.7
// Setup guide steps (FR-17 guided onboarding)
// ==========================================
//
// Works out, from the business's records, which
// setup steps are done. Used by GettingStarted.jsx.


// The fewest published articles that give the
// assistant something useful to answer from.
const MIN_ARTICLES = 3;


function sinceText(value) {

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return "";

  const minutes = Math.round((Date.now() - date.getTime()) / 60000);

  if (minutes < 2) return "just now";

  if (minutes < 60) return `${minutes} minutes ago`;

  const hours = Math.round(minutes / 60);

  if (hours < 24) return hours === 1 ? "an hour ago" : `${hours} hours ago`;

  return date.toLocaleDateString(undefined, { dateStyle: "medium" });

}


// ==========================================
// WHAT EACH STEP NEEDS
// ==========================================
// Each step: id, title, why it matters, where it
// is done, and whether the records show it done.
// "missing" says what is still needed.

export function setupSteps({
  business,
  documents,
  install,
  alertSettings,
  members,
  invitations,
  sightings,
  isOwner,
}) {

  const missing = [];

  if (business) {

    if (!business.description?.trim()) missing.push("a short description");

    if (!business.products_and_services?.length) {
      missing.push("your products or services");
    }

    if (!business.business_hours?.trim()) missing.push("your business hours");

    if (!business.contact_email?.trim()) missing.push("a contact email");

  }

  const published = documents.filter(
    // Documents from before drafts existed have no status.
    (document) => (document.status ?? "published") === "published"
  ).length;

  const websites = install?.allowed_origins ?? [];

  const seen = (sightings ?? []).filter(
    (sighting) => websites.includes(sighting.origin)
  );

  const scheduleSet = Boolean(
    install && (
      install.timezone !== "UTC" ||
      install.service_areas?.length ||
      Object.keys(install.follow_up_hours ?? {}).length
    )
  );

  const recipients = alertSettings?.recipients ?? [];

  const steps = [

    {
      id: "profile",
      title: "Tell the assistant about your business",
      why:
        "The assistant only answers from what you tell it. Your " +
        "description, services, hours and contact email are shown " +
        "to customers and used in its answers.",
      tab: "business",
      place: "Business Profile",
      auto: Boolean(business) && missing.length === 0,
      detail:
        business && missing.length
          ? `Still needed: ${missing.join(", ")}.`
          : null,
    },

    {
      id: "knowledge",
      title: "Answer your customers' common questions",
      why:
        "Add an article for each thing customers often ask: prices, " +
        "what's included, how booking works, areas you cover, " +
        "returns or guarantees. Only published articles are used.",
      tab: "knowledge",
      place: "Knowledge Base",
      auto: published >= MIN_ARTICLES,
      detail:
        published >= MIN_ARTICLES
          ? `${published} articles published.`
          : `${published} of at least ${MIN_ARTICLES} articles published.`,
    },

    {
      id: "schedule",
      title: "Set your timezone, working hours and service areas",
      why:
        "Follow-ups are given due times inside your working hours, " +
        "and leads from areas you serve are ranked higher.",
      tab: "install",
      section: "widget-schedule",
      place: "Website Widget",
      auto: scheduleSet,
      manual: true,
      detail: scheduleSet
        ? null
        : "If the defaults (UTC, Monday to Friday 9 to 5) are right " +
          "for you, mark this as done.",
    },

    {
      id: "try",
      title: "Try your assistant",
      why:
        "Ask it the questions your customers ask, and check the " +
        "answers. If one is wrong or missing, add or fix an article.",
      tab: "install",
      section: "widget-preview",
      place: "Website Widget",
      auto: false,
      manual: true,
      link: install?.slug
        ? {
            href: `/chat?business=${encodeURIComponent(install.slug)}`,
            label: "Open your customer page",
          }
        : null,
    },

    {
      id: "websites",
      title: "Add your website's address",
      why:
        "The assistant only appears on websites you list, so nobody " +
        "else can put it on theirs.",
      tab: "install",
      section: "widget-websites",
      place: "Website Widget",
      auto: websites.length > 0,
      detail: websites.length ? websites.join(", ") : null,
    },

    {
      id: "install",
      title: "Put the assistant on your website",
      why:
        "Copy one line of code into your website. There are " +
        "instructions for WordPress, Wix, Squarespace, Shopify and " +
        "others.",
      tab: "install",
      section: "widget-install",
      place: "Website Widget",
      auto: seen.length > 0,
      // Before migration 015 nothing can confirm it.
      manual: sightings === null,
      detail: seen.length
        ? `Working on ${seen[0].origin}, last seen ` +
          `${sinceText(seen[0].last_seen_at)}.`
        : sightings === null
          ? null
          : websites.length
            ? "Not seen on your website yet. After adding the code, " +
              "open your website once; this updates within a minute."
            : "Add your website's address first.",
    },

    {
      id: "alerts",
      title: "Choose who is emailed about new leads",
      why:
        "Each new lead and support request sends an email, so " +
        "nobody has to watch the dashboard.",
      tab: "alerts",
      place: "Alerts",
      auto: recipients.length > 0,
      manual: true,
      detail: recipients.length
        ? `Emails go to ${recipients.join(", ")}.`
        : "Right now they go to the owners' sign-in addresses. If " +
          "that's right, mark this as done.",
    },

  ];

  if (isOwner) {

    steps.push({
      id: "team",
      title: "Invite your team",
      why:
        "Give each person their own sign-in. Agents work on leads " +
        "and tickets; administrators can also change settings.",
      tab: "team",
      place: "Team",
      auto: members.length > 1 || invitations.length > 0,
      manual: true,
      optional: true,
      detail: null,
    });

  }

  return steps;

}
