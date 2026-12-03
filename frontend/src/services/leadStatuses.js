// ==========================================
// CORESTORE SUPPORT
// Lead statuses and outcomes (v0.7 step 5)
// ==========================================
//
// "Closed" from before step 5 is kept as "Closed
// (outcome not recorded)". Won and Lost were added
// beside it.

export const LEAD_STATUSES = [
  { value: "new", label: "New" },
  { value: "contacted", label: "Contacted" },
  { value: "qualified", label: "Qualified" },
  { value: "won", label: "Won" },
  { value: "lost", label: "Lost" },
  { value: "closed_unknown", label: "Closed (outcome not recorded)" },
];

export const CLOSED_STATUSES = ["won", "lost", "closed_unknown"];

// A lead saved as "closed" before migration 011 is
// shown as "closed, outcome not recorded".

export function leadStatusValue(status) {

  return status === "closed" ? "closed_unknown" : status;

}

export function isClosed(status) {

  return CLOSED_STATUSES.includes(leadStatusValue(status));

}

export function leadStatusLabel(status) {

  const value = leadStatusValue(status);

  return (
    LEAD_STATUSES.find((option) => option.value === value)?.label ??
    status
  );

}


// Money is stored in the currency's smallest unit
// (cents for USD, whole yen for JPY).

function fractionDigits(currency) {

  try {

    return new Intl.NumberFormat("en", {
      style: "currency",
      currency,
    }).resolvedOptions().maximumFractionDigits;

  } catch {

    return 2;

  }

}

export function formatMoney(minor, currency) {

  const code = currency || "USD";

  const amount = minor / 10 ** fractionDigits(code);

  try {

    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: code,
    }).format(amount);

  } catch {

    return `${amount} ${code}`;

  }

}

// "1,250.50" -> 125050. null if it is not an amount.

export function parseMoney(text, currency) {

  const cleaned = text.replace(/[,\s]/g, "");

  if (!/^\d{1,10}(\.\d+)?$/.test(cleaned)) return null;

  const digits = fractionDigits(currency || "USD");

  if ((cleaned.split(".")[1] ?? "").length > digits) return null;

  return Math.round(Number(cleaned) * 10 ** digits);

}


// The name shown for a team member

export function memberName(members, userId) {

  if (!userId) return "Unassigned";

  return (
    members.find((member) => member.user_id === userId)?.email ??
    "A former team member"
  );

}
