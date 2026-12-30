
import { useEffect, useRef, useState } from "react";

import {
  LayoutDashboard,
  Users,
  Ticket,
  Target,
  ShieldCheck,
  RefreshCw,
  LogOut,
  LoaderCircle,
  AlertCircle,
  ArrowLeft,
  MessageCircleQuestion,
  BookOpen,
  Building2,
  Lock,
  Bell,
  Code2,
  ListChecks,
  UsersRound,
  KeyRound,
} from "lucide-react";

import ActionCenter from "./ActionCenter";

import LeadDetail from "./LeadDetail";

import MetricsPanel from "./MetricsPanel";

import AlertsPanel from "./AlertsPanel";

import BrandLogo from "./BrandLogo";

import FollowUpTask from "./FollowUpTask";

import InstallSettings from "./InstallSettings";

import BusinessSettings from "./BusinessSettings";

import KnowledgeManager from "./KnowledgeManager";
import LeadQualification
  from "./LeadQualification";

import PrivacySettings from "./PrivacySettings";

import TeamSettings from "./TeamSettings";

import PasswordResetRequest from "./PasswordResetRequest";

import GettingStarted from "./GettingStarted";

import { setupSteps } from "./setupSteps";

import KnowledgeGaps from "./KnowledgeGaps";

import {
  getAdminBusinesses,
  getAdminProfile,
  getLeads,
  getTickets,
  getKnowledgeGaps,
  overrideLeadPriority,
  updateKnowledgeGap,
  getKnowledgeDocuments,
  createKnowledgeDocument,
  updateKnowledgeDocument,
  getKnowledgeDrafts,
  createKnowledgeDraft,
  updateKnowledgeDraft,
  deleteKnowledgeDraft,
  publishKnowledgeDraft,
  getKnowledgeVersions,
  rollbackKnowledgeDocument,
  previewKnowledge,
  getBusinessSettings,
  updateBusinessSettings,
  getPrivacySettings,
  updatePrivacySettings,
  eraseCustomer,
  updateTaskStatus,
  getNotifications,
  retryNotification,
  getAlertSettings,
  updateAlertSettings,
  getInstallSettings,
  getWidgetSightings,
  updateInstallSettings,
  getLeadsPage,
  getTicketsPage,
  getLeadDetail,
  addLeadActivity,
  getOpenTasks,
  getMembers,
  getMetrics,
  updateLead,
  updateTicket,
  getInvitations,
  inviteMember,
  resendInvitation,
  revokeInvitation,
  updateMemberRole,
  removeMember,
  getPrivacyRequests,
  completePrivacyRequest,
  declinePrivacyRequest,
  getAuditLog,
} from "../services/api";

import {
  LEAD_STATUSES,
  isClosed,
  leadStatusLabel,
  leadStatusValue,
  memberName,
} from "../services/leadStatuses";

import {
  authConfigured,
  devTokenOffered,
  getAccessToken,
  supabase,
} from "../services/supabase";


// ==========================================
// 1. DASHBOARD CONFIGURATION
// ==========================================

// Lead statuses: see services/leadStatuses.js

const TICKET_STATUSES = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In progress" },
  { value: "resolved", label: "Resolved" },
];

// Remembers the last business chosen by users
// who belong to several (this browser only).
const BUSINESS_STORAGE_KEY = "corestore-admin-business";

function readSavedBusiness() {

  try {
    return localStorage.getItem(BUSINESS_STORAGE_KEY);
  } catch {
    return null;
  }

}

function saveBusiness(businessId) {

  try {
    localStorage.setItem(BUSINESS_STORAGE_KEY, businessId);
  } catch {
    // Storage unavailable: the choice just isn't remembered.
  }

}

const ROLE_LABELS = {
  owner: "Owner",
  admin: "Administrator",
  agent: "Agent",
};

const NAV_ITEMS = [
  {
    value: "overview",
    label: "Overview",
    Icon: LayoutDashboard,
  },
  {
    value: "actions",
    label: "Action Center",
    Icon: ListChecks,
  },
  {
    value: "leads",
    label: "Customer Leads",
    Icon: Users,
  },
  {
    value: "tickets",
    label: "Support Tickets",
    Icon: Ticket,
  },
  {
    value: "alerts",
    label: "Alerts",
    Icon: Bell,
  },
  {
    value: "gaps",
    label: "Knowledge Gaps",
    Icon: MessageCircleQuestion,
  },
  {
    value: "knowledge",
    label: "Knowledge Base",
    Icon: BookOpen,
  },
  {
    value: "business",
    label: "Business Profile",
    Icon: Building2,
  },
  {
    value: "install",
    label: "Website Widget",
    Icon: Code2,
  },
  {
    value: "team",
    label: "Team",
    Icon: UsersRound,
  },
  {
    value: "privacy",
    label: "Privacy",
    Icon: Lock,
  },
];

// Roles that may edit the knowledge base and
// business profile (v0.7). Agents can read.
const EDITOR_ROLES = ["owner", "admin"];

// How many activity log entries the API sends at
// a time.
const AUDIT_PAGE = 50;

const MIN_PASSWORD = 8;


// ==========================================
// ARRIVING FROM AN EMAILED LINK (v0.7 step 7)
// ==========================================
// An invitation (type "invite") or a password
// reset (type "recovery") ends at this page with a
// one-time sign-in after the "#". It is read once,
// when the page loads, and taken out of the address
// bar straight away so it is not left in the
// browser's history.

function readArrivalLink() {

  const hash = window.location.hash.replace(/^#/, "");

  if (!hash) return null;

  const params = new URLSearchParams(hash);

  const accessToken = params.get("access_token");

  const refreshToken = params.get("refresh_token");

  const problem =
    params.get("error_description") ?? params.get("error");

  if (!accessToken && !problem) return null;

  window.history.replaceState(
    null,
    "",
    window.location.pathname + window.location.search
  );

  const type = params.get("type");

  if (
    problem ||
    !refreshToken ||
    !["invite", "recovery"].includes(type)
  ) {
    return { problem: true, type };
  }

  return { accessToken, refreshToken, type };

}

const arrivalLink = readArrivalLink();

// The link came from "Forgot password?" rather
// than an invitation.
const arrivedToReset = arrivalLink?.type === "recovery";

// Supabase's own "expired" redirects do not say
// which kind of link it was, so then both are named.
const LINK_EXPIRED =
  "This link has expired or has already been used. " +
  (arrivedToReset
    ? "Choose \"Forgot password?\" below to get a new one."
    : arrivalLink?.type === "invite"
      ? "Ask the business owner to send the invitation again."
      : "For a password reset, choose \"Forgot password?\" " +
        "below to get a new link. For an invitation, ask the " +
        "business owner to send it again.");


// ==========================================
// 2. REUSABLE HELPER FUNCTIONS
// ==========================================

function formatDate(value) {

  const date = new Date(value);

  if (!value || Number.isNaN(date.getTime())) {
    return "Date unavailable";
  }

  return date.toLocaleString();

}


function formatStatus(status, options) {

  return options.find(
    (option) => option.value === status
  )?.label || status;

}


// The first page of leads or tickets (v0.7 step 5).
// Before migration 011 is run there are no pages:
// the whole list is read instead, as before.

async function firstPage(getPaged, getAll, token, businessId, status) {

  try {

    return await getPaged(token, businessId, {
      status: status || undefined,
    });

  } catch (pageError) {

    if (pageError.status !== 503) throw pageError;

    const rows = await getAll(token, businessId);

    return {
      rows: status && Array.isArray(rows)
        ? rows.filter(
            (row) => leadStatusValue(row.status) === status
          )
        : rows,
      nextCursor: null,
    };

  }

}


// The dates for "the last N days" where the
// business is, both included.

function metricsRange(days, zone) {

  let today;

  try {

    // en-CA writes a date as YYYY-MM-DD
    today = new Intl.DateTimeFormat("en-CA", {
      timeZone: zone || "UTC",
    }).format(new Date());

  } catch {

    today = new Date().toISOString().slice(0, 10);

  }

  const start = new Date(`${today}T00:00:00Z`);

  start.setUTCDate(start.getUTCDate() - (days - 1));

  return { from: start.toISOString().slice(0, 10), to: today };

}


const CONFLICT_MESSAGE =
  "Someone else changed this record while you had it open. " +
  "The latest version is shown now: check it, then make your " +
  "change again.";


// ==========================================
// 3. REUSABLE METRIC CARD
// ==========================================

function MetricCard({ label, value, Icon }) {

  return (

    <article className="admin-metric-card">

      <div className="admin-metric-heading">

        <span>{label}</span>

        <Icon size={22} />

      </div>

      <strong>{value}</strong>

    </article>

  );

}


// ==========================================
// 4. MAIN DASHBOARD COMPONENT
// ==========================================

export default function AdminDashboard() {

  // Administrator sign-in (IMP-012)

  const [email, setEmail] = useState("");

  const [password, setPassword] = useState("");

  // "account" (Supabase Auth) or "token" (the
  // optional CORESTORE_ADMIN_TOKEN for development).
  // The token is only offered on a development host.
  const [signInMethod, setSignInMethod] = useState(
    authConfigured || !devTokenOffered ? "account" : "token"
  );

  const [devToken, setDevToken] = useState("");

  const [profile, setProfile] = useState(null);

  // Businesses this user can manage, and the one
  // currently shown
  const [businesses, setBusinesses] = useState([]);

  const [businessId, setBusinessId] = useState(null);

  const [authorized, setAuthorized] =
    useState(false);


  // Business records

  const [leads, setLeads] = useState([]);

  const [tickets, setTickets] = useState([]);

  const [gaps, setGaps] = useState([]);

  const [gapsUnavailable, setGapsUnavailable] =
    useState(false);

  // Knowledge base and business profile (v0.7)

  const [documents, setDocuments] = useState([]);

  const [businessSettings, setBusinessSettings] =
    useState(null);

  const [knowledgeUnavailable, setKnowledgeUnavailable] =
    useState(false);

  // Knowledge workflow (v0.7 step 6). Drafts need
  // migration 012: until it is run the knowledge
  // base works as before, without them.

  const [drafts, setDrafts] = useState([]);

  const [draftsAvailable, setDraftsAvailable] = useState(false);

  // The knowledge gap a new draft is being written
  // for: { gap_id, question, title, category }.

  const [draftSeed, setDraftSeed] = useState(null);

  // Privacy (IMP-014). null = not loaded.

  const [retentionDays, setRetentionDays] = useState(null);

  // Owner alerts (v0.7 step 3). alertSettings stays
  // null when they cannot be loaded.
  const [alerts, setAlerts] = useState([]);

  const [alertSettings, setAlertSettings] = useState(null);

  // Website widget and settings (v0.7 step 4).
  // null when they cannot be loaded.
  const [installSettings, setInstallSettings] = useState(null);

  // Where the widget has been seen working. null =
  // not known (before migration 015).
  const [widgetSightings, setWidgetSightings] = useState(null);

  // Set when the setup guide opens a tab:
  // { section } names the part to scroll to.
  const sectionRef = useRef(null);

  // Owner command center (v0.7 step 5)

  // Where the next page of each list starts.
  // null = everything is loaded.
  const [leadCursor, setLeadCursor] = useState(null);

  const [ticketCursor, setTicketCursor] = useState(null);

  // "" = every status
  const [leadFilter, setLeadFilter] = useState("");

  const [ticketFilter, setTicketFilter] = useState("");

  // Open follow-ups, for the Action Center
  const [tasks, setTasks] = useState([]);

  const [tasksUnavailable, setTasksUnavailable] = useState(false);

  const [members, setMembers] = useState([]);

  // Team, deletion requests and activity log
  // (v0.7 step 7). "Available" is false before
  // migration 013 is run, or when the signed-in
  // role may not see them.
  const [invitations, setInvitations] = useState([]);

  const [invitationsAvailable, setInvitationsAvailable] =
    useState(false);

  const [privacyRequests, setPrivacyRequests] = useState([]);

  const [auditLog, setAuditLog] = useState([]);

  const [auditMore, setAuditMore] = useState(false);

  const [requestsAvailable, setRequestsAvailable] = useState(false);

  // Someone who arrived from an invitation email:
  // "checking" while the link is confirmed, then
  // "password" while they choose a password.
  const [welcome, setWelcome] = useState(
    arrivalLink && !arrivalLink.problem && supabase
      ? "checking"
      : null
  );

  const [newPassword, setNewPassword] = useState("");

  // Showing the "Forgot password?" form instead of
  // sign-in.
  const [forgotPassword, setForgotPassword] = useState(false);

  const [repeatPassword, setRepeatPassword] = useState("");

  const [metrics, setMetrics] = useState(null);

  // "loading", "ready" or "unavailable"
  const [metricsState, setMetricsState] = useState("loading");

  const [metricsDays, setMetricsDays] = useState(30);

  // The lead shown on its own, if any
  const [openLeadId, setOpenLeadId] = useState(null);

  const [leadDetail, setLeadDetail] = useState(null);

  const [leadDetailState, setLeadDetailState] = useState("loading");

  // A status chosen in the list that needs more
  // details (a value, a reason) before it is saved
  const [pendingStatus, setPendingStatus] = useState(null);


  // Dashboard interface state

  const [activeTab, setActiveTab] =
    useState("overview");

  const [busy, setBusy] = useState(false);

  const [error, setError] = useState(
    arrivalLink && (arrivalLink.problem || !supabase)
      ? LINK_EXPIRED
      : ""
  );

  const [success, setSuccess] = useState("");


  // Prevent overlapping requests

  const requestRef = useRef(false);

  // Which business's data may be put on screen.
  // Raised whenever the business changes or the
  // user signs out: an answer that was asked for
  // before then is thrown away (AT-05).
  const viewRef = useRef(0);

  // The newest request for the numbers and for the
  // open lead: an older answer is thrown away.
  const metricsRequestRef = useRef(0);

  const detailRequestRef = useRef(0);

  // True once an invitation link has signed the
  // person in: no password needs to be typed.
  const sessionReadyRef = useRef(false);

  const arrivalHandledRef = useRef(false);

  // The business's timezone, for "the last 30 days"
  const timezoneRef = useRef(null);


  // Restore the existing CoreStore theme

  useEffect(() => {

    try {

      const savedTheme =
        localStorage.getItem("corestore-theme");

      document.documentElement.dataset.theme =
        savedTheme === "light" ? "light" : "dark";

    } catch {

      document.documentElement.dataset.theme =
        "dark";

    }

  }, []);


  // Confirm an invitation link, once.

  useEffect(() => {

    if (!arrivalLink || arrivalHandledRef.current) return;

    arrivalHandledRef.current = true;

    // A link that cannot be used is reported from
    // the start (see the error state).
    if (arrivalLink.problem || !supabase) return;

    supabase.auth
      .setSession({
        access_token: arrivalLink.accessToken,
        refresh_token: arrivalLink.refreshToken,
      })
      .then(({ error: linkError }) => {

        if (linkError) throw linkError;

        setWelcome("password");

      })
      .catch(() => {

        setWelcome(null);

        setError(LINK_EXPIRED);

      });

  }, []);


// ==========================================
// 5. CLEAR ADMINISTRATOR SESSION
// ==========================================

  function clearSession() {

    setPassword("");

    setDevToken("");

    sessionReadyRef.current = false;

    setWelcome(null);

    setNewPassword("");

    setRepeatPassword("");

    setProfile(null);

    setBusinesses([]);

    setBusinessId(null);

    setAuthorized(false);

    // End the Supabase session (in memory only)
    supabase?.auth.signOut({ scope: "local" })
      .catch(() => {});

    clearBusinessData();

    setActiveTab("overview");

    setSuccess("");

  }


  // Remove everything that belongs to the business
  // on screen. Used on sign-out and before another
  // business is loaded, so one business's records
  // are never shown under another's name.

  function clearBusinessData() {

    viewRef.current += 1;

    setLeads([]);

    setTickets([]);

    setGaps([]);

    setGapsUnavailable(false);

    setDocuments([]);

    setDrafts([]);

    setDraftsAvailable(false);

    setDraftSeed(null);

    setBusinessSettings(null);

    setKnowledgeUnavailable(false);

    setRetentionDays(null);

    setAlerts([]);

    setAlertSettings(null);

    setInstallSettings(null);

    setWidgetSightings(null);

    setLeadCursor(null);

    setTicketCursor(null);

    setLeadFilter("");

    setTicketFilter("");

    setTasks([]);

    setTasksUnavailable(false);

    setMembers([]);

    setInvitations([]);

    setInvitationsAvailable(false);

    setPrivacyRequests([]);

    setAuditLog([]);

    setAuditMore(false);

    setRequestsAvailable(false);

    setMetrics(null);

    setMetricsState("loading");

    setOpenLeadId(null);

    setLeadDetail(null);

    setPendingStatus(null);

  }


// ==========================================
// 6. AUTHENTICATE AND LOAD RECORDS
// ==========================================

  // The token sent to the API for this session
  async function currentToken() {

    if (signInMethod === "token") {
      return devToken.trim() || null;
    }

    return getAccessToken();

  }

  const canEdit = EDITOR_ROLES.includes(profile?.role);


  // The setup guide opens a tab, and can point at a
  // part of it. That part is scrolled to and its
  // heading focused, for keyboard and screen-reader
  // users.

  function goToSetupStep(tab, section) {

    if (openLeadId) closeLead();

    sectionRef.current = { section: section ?? null };

    setActiveTab(tab);

  }

  useEffect(() => {

    // Only after the guide changed the tab.
    if (!sectionRef.current) return;

    const { section } = sectionRef.current;

    sectionRef.current = null;

    const target = section
      ? document.getElementById(section)
      : document.querySelector(".admin-content h2");

    if (!target) return;

    const heading = section
      ? target.querySelector("h3") ?? target
      : target;

    heading.setAttribute("tabindex", "-1");

    heading.focus({ preventScroll: true });

    target.scrollIntoView({ block: "start", behavior: "smooth" });

  }, [activeTab]);

  const credentialsEntered =
    signInMethod === "token"
      ? Boolean(devToken.trim())
      : Boolean(email.trim() && password);

  // targetBusinessId switches to another of the
  // user's businesses; otherwise the current one
  // (or, on sign-in, the last one used) is loaded.

  // notice: shown instead of the usual message when
  // the records were reloaded for a reason the user
  // should know about.

  async function loadRecords(event, targetBusinessId, notice) {

    event?.preventDefault();

    if (
      requestRef.current ||
      (
        !authorized &&
        !credentialsEntered &&
        !sessionReadyRef.current
      )
    ) {
      return;
    }

    requestRef.current = true;

    // Switching business: the other business's
    // records leave the screen now, not when the
    // new ones arrive.
    const switching = Boolean(
      authorized &&
      targetBusinessId &&
      targetBusinessId !== businessId
    );

    if (switching) {

      clearBusinessData();

      setProfile(null);

      setBusinessId(targetBusinessId);

    }

    const view = viewRef.current;

    const leadStatus = switching ? "" : leadFilter;

    const ticketStatus = switching ? "" : ticketFilter;

    setBusy(true);

    setError("");

    setSuccess("");

    try {

      // Sign in with Supabase Auth on first load
      if (
        !authorized &&
        signInMethod === "account" &&
        !sessionReadyRef.current
      ) {

        if (!supabase) {
          throw new Error("AUTH_NOT_CONFIGURED");
        }

        const { error: signInError } =
          await supabase.auth.signInWithPassword({
            email: email.trim(),
            password,
          });

        setPassword("");

        if (signInError) {
          throw new Error("SIGN_IN_FAILED");
        }

      }

      const token = await currentToken();

      if (!token) {
        throw new Error("API request failed: 401");
      }

      // Which businesses can this user manage?
      const businessList =
        await getAdminBusinesses(token);

      if (!Array.isArray(businessList)) {
        throw new Error("Unexpected API response.");
      }

      if (businessList.length === 0) {
        throw new Error("API request failed: 403");
      }

      const wanted =
        targetBusinessId ?? businessId ?? readSavedBusiness();

      const selectedId = (
        businessList.find(
          (business) => business.business_id === wanted
        ) ?? businessList[0]
      ).business_id;

      const [profileData, leadPage, ticketPage] =
        await Promise.all([

          getAdminProfile(token, selectedId),

          firstPage(
            getLeadsPage, getLeads, token, selectedId, leadStatus
          ),

          firstPage(
            getTicketsPage, getTickets, token, selectedId, ticketStatus
          ),

        ]);

      const leadData = leadPage.rows;

      const ticketData = ticketPage.rows;

      if (
        !Array.isArray(leadData) ||
        !Array.isArray(ticketData)
      ) {

        throw new Error(
          "Unexpected API response."
        );

      }

      // The business changed while this was loading.
      if (view !== viewRef.current) return;

      setProfile(profileData);

      setBusinesses(businessList);

      setBusinessId(selectedId);

      saveBusiness(selectedId);

      setLeads(leadData);

      setTickets(ticketData);

      setLeadCursor(leadPage.nextCursor);

      setTicketCursor(ticketPage.nextCursor);

      // Knowledge gaps are optional: the rest of
      // the dashboard works if they fail to load
      // (for example before migration 003 is run).
      try {

        const gapData =
          await getKnowledgeGaps(token, selectedId);

        setGaps(Array.isArray(gapData) ? gapData : []);

        setGapsUnavailable(!Array.isArray(gapData));

      } catch {

        setGaps([]);

        setGapsUnavailable(true);

      }

      // Knowledge base and business profile are
      // optional too (they need migration 005).
      try {

        const [documentData, settingsData] =
          await Promise.all([

            getKnowledgeDocuments(token, selectedId),

            getBusinessSettings(token, selectedId),

          ]);

        if (!Array.isArray(documentData)) {
          throw new Error("Unexpected API response.");
        }

        setDocuments(documentData);

        setBusinessSettings(settingsData);

        setKnowledgeUnavailable(false);

      } catch {

        setDocuments([]);

        setBusinessSettings(null);

        setKnowledgeUnavailable(true);

      }

      // Drafts are optional (they need migration 012).
      try {

        const draftData =
          await getKnowledgeDrafts(token, selectedId);

        if (!Array.isArray(draftData)) {
          throw new Error("Unexpected API response.");
        }

        setDrafts(draftData);

        setDraftsAvailable(true);

      } catch {

        setDrafts([]);

        setDraftsAvailable(false);

      }

      // Privacy settings are optional as well
      // (they need migration 006).
      try {

        const privacy =
          await getPrivacySettings(token, selectedId);

        setRetentionDays(
          Number.isInteger(privacy?.retention_days)
            ? privacy.retention_days
            : null
        );

      } catch {

        setRetentionDays(null);

      }

      // Alerts are optional too (they need
      // migration 009).
      try {

        const [alertData, alertSettingsData] =
          await Promise.all([

            getNotifications(token, selectedId),

            getAlertSettings(token, selectedId),

          ]);

        if (
          !Array.isArray(alertData) ||
          !Array.isArray(alertSettingsData?.recipients)
        ) {
          throw new Error("Unexpected API response.");
        }

        setAlerts(alertData);

        setAlertSettings(alertSettingsData);

      } catch {

        setAlerts([]);

        setAlertSettings(null);

      }

      // So are the widget settings (migration 010).
      try {

        const installData =
          await getInstallSettings(token, selectedId);

        setInstallSettings(
          typeof installData?.slug === "string" ? installData : null
        );

        timezoneRef.current = installData?.timezone ?? null;

      } catch {

        setInstallSettings(null);

        timezoneRef.current = null;

      }

      // Where the widget has been seen (migration 015).
      try {

        const seen = await getWidgetSightings(token, selectedId);

        setWidgetSightings(Array.isArray(seen) ? seen : null);

      } catch {

        setWidgetSightings(null);

      }

      // Open follow-ups and the team (migrations
      // 009 and 011) are optional as well.
      await refreshTasks(token, selectedId);

      try {

        const memberData = await getMembers(token, selectedId);

        setMembers(Array.isArray(memberData) ? memberData : []);

      } catch {

        setMembers([]);

      }

      // Invitations (owners), deletion requests and
      // the activity log (owners and administrators)
      // need migration 013.
      await refreshTeam(token, selectedId, profileData.role);

      await refreshPrivacy(token, selectedId, profileData.role);

      setAuthorized(true);

      // The numbers, and the lead that is open, load
      // on their own: the rest does not wait.
      loadMetrics(
        selectedId,
        switching ? 30 : metricsDays,
        timezoneRef.current
      );

      if (openLeadId && !switching) {
        loadLeadDetail(openLeadId, selectedId);
      }

      if (notice) {

        setError(notice);

      } else {

        setSuccess(
          "Business records loaded successfully."
        );

      }

    } catch (requestError) {

      const message = requestError.message ?? "";

      const signInProblem = {
        AUTH_NOT_CONFIGURED:
          "Sign-in is not configured. Set VITE_SUPABASE_URL " +
          "and VITE_SUPABASE_PUBLISHABLE_KEY.",
        SIGN_IN_FAILED: "Incorrect email or password.",
      }[message] ||
        (signInMethod === "token" && !authorized &&
          message.includes("401")
          ? "Incorrect development token, or the token " +
            "is not enabled on the backend."
          : undefined);

      const notLinked = message.includes("403");

      const expired = message.includes("401");

      if (signInProblem || notLinked || expired || !authorized) {

        clearSession();

        setError(
          signInProblem ||
          (notLinked
            ? "Your account is not linked to a business. " +
              "Ask the business owner to add you."
            : expired
              ? "Your session has expired. Please sign in again."
              : message.includes("429")
                ? "Too many failed sign-in attempts. " +
                  "Please wait a few minutes and try again."
                : "Unable to connect. Check your backend and try again.")
        );

      } else {

        setError(
          switching
            ? "Unable to load this business. Choose " +
              "\"Refresh records\" to try again."
            : "Unable to refresh records. " +
              "Displayed information may be outdated."
        );

      }

    } finally {

      requestRef.current = false;

      setBusy(false);

    }

  }


// ==========================================
// 7b. EDIT KNOWLEDGE AND BUSINESS PROFILE (v0.7)
// ==========================================

  // Runs one edit and reports the result.
  // Returns true when the backend confirmed it.

  // onConflict runs after a 409, once the edit has
  // finished: for example to reload the record.

  async function runEdit(
    edit,
    successMessage,
    conflictMessage,
    onConflict
  ) {

    if (!authorized || requestRef.current) {
      return false;
    }

    let conflicted = false;

    requestRef.current = true;

    setBusy(true);

    setError("");

    setSuccess("");

    try {

      const token = await currentToken();

      if (!token) {
        throw new Error("API request failed: 401");
      }

      await edit(token);

      setSuccess(
        typeof successMessage === "function"
          ? successMessage()
          : successMessage
      );

      return true;

    } catch (requestError) {

      const message = requestError.message ?? "";

      if (message.includes("401")) {

        clearSession();

        setError(
          "Your session has expired. Please sign in again."
        );

      } else if (message.includes("403")) {

        setError(
          "Only owners and administrators can make this change."
        );

      } else if (message.includes("409")) {

        conflicted = true;

        setError(
          (
            typeof conflictMessage === "function"
              ? conflictMessage(requestError)
              : conflictMessage
          ) ??
          "Your knowledge base has reached its limit " +
          "of 200 documents."
        );

      } else if (message.includes("429")) {

        setError("Too many requests. Wait a while and try again.");

      } else {

        setError(
          "Unable to save the change. Check it and try again."
        );

      }

      return false;

    } finally {

      requestRef.current = false;

      setBusy(false);

      if (conflicted) onConflict?.();

    }

  }


  function addDocument(values) {

    return runEdit(async (token) => {

      const created = await createKnowledgeDocument(
        values,
        token,
        businessId
      );

      setDocuments((previous) => [created, ...previous]);

    }, "Knowledge document added.");

  }


  function changeDocument(documentId, changes, version) {

    return runEdit(async (token) => {

      const updated = await updateKnowledgeDocument(
        documentId,
        changes,
        token,
        businessId,
        version
      );

      setDocuments((previous) =>
        previous.map((document) =>
          document.id === updated.id ? updated : document
        )
      );

    }, "Knowledge document updated.", CONFLICT_MESSAGE, reloadKnowledge);

  }


// ==========================================
// 7c. KNOWLEDGE WORKFLOW (v0.7 step 6)
// ==========================================
// Drafts, publishing, rollback, test questions,
// and gaps linked to the document that answers
// them.

  // Fetch documents, drafts and gaps again: after
  // a publish (which can touch all three) or when
  // someone else changed what is on screen. The
  // answer is dropped if the business has changed
  // in the meantime.

  async function reloadKnowledge() {

    const view = viewRef.current;

    const target = businessId;

    try {

      const token = await currentToken();

      if (!token) return;

      const [documentData, draftData, gapData] =
        await Promise.allSettled([
          getKnowledgeDocuments(token, target),
          getKnowledgeDrafts(token, target),
          getKnowledgeGaps(token, target),
        ]);

      if (view !== viewRef.current) return;

      if (Array.isArray(documentData.value)) {
        setDocuments(documentData.value);
      }

      if (Array.isArray(draftData.value)) {
        setDrafts(draftData.value);
      }

      if (Array.isArray(gapData.value)) {
        setGaps(gapData.value);
      }

    } catch {

      // What is on screen stays as it was.

    }

  }


  // Create a draft (draft is null) or change one.
  // values holds the wording and, for a new draft,
  // document_id or gap_id.

  function saveDraft(draft, values) {

    return runEdit(
      async (token) => {

        const saved = draft
          ? await updateKnowledgeDraft(
              draft.id,
              values,
              token,
              businessId,
              draft.version
            )
          : await createKnowledgeDraft(values, token, businessId);

        setDrafts((previous) => [
          saved,
          ...previous.filter((entry) => entry.id !== saved.id),
        ]);

      },
      canEdit
        ? "Draft saved. Customers will not see it until it is published."
        : "Draft saved. An owner or administrator can now publish it.",
      draft
        ? CONFLICT_MESSAGE
        : "This could not be saved as a new draft: the document " +
          "already has one, or too many drafts are waiting. " +
          "The latest drafts are shown now.",
      reloadKnowledge
    );

  }


  function discardDraft(draft) {

    return runEdit(async (token) => {

      await deleteKnowledgeDraft(draft.id, token, businessId);

      setDrafts((previous) =>
        previous.filter((entry) => entry.id !== draft.id)
      );

    }, "Draft discarded.", CONFLICT_MESSAGE, reloadKnowledge);

  }


  // documentVersion: the version of the published
  // document the approver compared the draft with.

  async function publishDraft(draft, documentVersion) {

    const published = await runEdit(
      async (token) => {

        const document = await publishKnowledgeDraft(
          draft.id,
          draft.version,
          documentVersion,
          token,
          businessId
        );

        setDocuments((previous) => [
          document,
          ...previous.filter((entry) => entry.id !== document.id),
        ]);

        setDrafts((previous) =>
          previous.filter((entry) => entry.id !== draft.id)
        );

      },
      "Published. Customers now get this wording.",
      "The draft or the published document changed while you were " +
      "reviewing it. Nothing was published. The latest versions " +
      "are shown now: review the draft again.",
      reloadKnowledge
    );

    // Publishing a draft written for a customer's
    // question also marks that question answered.
    if (published && draft.gap_id) reloadKnowledge();

    return published;

  }


  function rollbackDocument(document, version) {

    return runEdit(
      async (token) => {

        const restored = await rollbackKnowledgeDocument(
          document.id,
          version,
          document.version,
          token,
          businessId
        );

        setDocuments((previous) =>
          previous.map((entry) =>
            entry.id === restored.id ? restored : entry
          )
        );

      },
      `Version ${version} is published again. Customers now get that wording.`,
      CONFLICT_MESSAGE,
      reloadKnowledge
    );

  }


  // A document's earlier versions, or null if
  // they cannot be loaded.

  async function loadDocumentVersions(documentId) {

    const view = viewRef.current;

    try {

      const token = await currentToken();

      if (!token) return null;

      const versions = await getKnowledgeVersions(
        documentId,
        token,
        businessId
      );

      return view === viewRef.current && Array.isArray(versions)
        ? versions
        : null;

    } catch {

      return null;

    }

  }


  // Ask the assistant a test question against a
  // draft. Throws if it cannot be answered.

  async function previewDraft(payload) {

    const token = await currentToken();

    if (!token) throw new Error("API request failed: 401");

    return previewKnowledge(payload, token, businessId);

  }


  // changes: status and, to mark the gap answered,
  // linked_document_id.

  function saveGap(gap, changes) {

    return runEdit(
      async (token) => {

        const updated = await updateKnowledgeGap(
          gap.id,
          changes,
          token,
          businessId
        );

        setGaps((previous) =>
          previous.map((entry) =>
            entry.id === updated.id ? updated : entry
          )
        );

      },
      "Knowledge gap updated.",
      "This question is already open as another gap. " +
      "The latest list is shown now.",
      reloadKnowledge
    );

  }


  // Write a draft answer to a customer's question.

  function draftAnswerToGap(gap) {

    const categories = [
      "general", "services", "pricing", "onboarding",
      "privacy", "support", "other",
    ];

    setDraftSeed({
      gap_id: gap.id,
      question: gap.question,
      title: gap.question.slice(0, 150),
      category: categories.includes(gap.category)
        ? gap.category
        : "other",
    });

    setActiveTab("knowledge");

  }


  function saveBusinessSettings(changes) {

    return runEdit(async (token) => {

      const updated = await updateBusinessSettings(
        changes,
        token,
        businessId
      );

      setBusinessSettings(updated);

      // Keep the header and business picker in step
      // with a renamed business.
      setProfile((previous) =>
        previous
          ? { ...previous, business_name: updated.name }
          : previous
      );

      setBusinesses((previous) =>
        previous.map((business) =>
          business.business_id === updated.id
            ? { ...business, business_name: updated.name }
            : business
        )
      );

    }, "Business profile updated.");

  }


  function saveRetention(days) {

    return runEdit(async (token) => {

      const updated = await updatePrivacySettings(
        days,
        token,
        businessId
      );

      setRetentionDays(updated.retention_days);

    }, "Retention period updated.");

  }


  // Returns how many records were deleted, or
  // null if the request failed.

  async function eraseCustomerRecords(email) {

    let deleted = null;

    const confirmed = await runEdit(async (token) => {

      deleted = await eraseCustomer(
        email,
        token,
        businessId
      );

      // Remove the deleted records from the screen.
      const sameEmail = (record) =>
        record.email?.toLowerCase() === email.toLowerCase();

      setLeads((previous) =>
        previous.filter((lead) => !sameEmail(lead))
      );

      setTickets((previous) =>
        previous.filter((ticket) => !sameEmail(ticket))
      );

      // A waiting request from this customer is now
      // closed, and the deletion is in the log.
      await refreshPrivacy(token, businessId, profile?.role);

    }, "Customer records deleted.");

    return confirmed ? deleted : null;

  }


// ==========================================
// 7c. TEAM AND PRIVACY REQUESTS (v0.7 step 7)
// ==========================================

  // Each of these keeps what is on screen if the
  // business changed while it was loading.

  async function refreshTeam(token, targetBusiness, role) {

    const view = viewRef.current;

    let waiting = null;

    if (role === "owner") {

      try {

        const data = await getInvitations(token, targetBusiness);

        if (Array.isArray(data)) waiting = data;

      } catch {

        // Before migration 013: the team is read-only.

      }

    }

    if (view !== viewRef.current) return;

    setInvitations(waiting ?? []);

    setInvitationsAvailable(waiting !== null);

  }

  async function refreshMembers(token, targetBusiness) {

    const view = viewRef.current;

    try {

      const data = await getMembers(token, targetBusiness);

      if (view === viewRef.current && Array.isArray(data)) {
        setMembers(data);
      }

    } catch {

      // The list on screen stays.

    }

  }

  async function refreshPrivacy(token, targetBusiness, role) {

    const view = viewRef.current;

    let loaded = null;

    if (EDITOR_ROLES.includes(role)) {

      try {

        const [requestData, auditData] = await Promise.all([

          getPrivacyRequests(token, targetBusiness),

          getAuditLog(token, targetBusiness),

        ]);

        if (Array.isArray(requestData) && Array.isArray(auditData)) {
          loaded = { requestData, auditData };
        }

      } catch {

        // Before migration 013.

      }

    }

    if (view !== viewRef.current) return;

    setPrivacyRequests(loaded?.requestData ?? []);

    setAuditLog(loaded?.auditData ?? []);

    setAuditMore((loaded?.auditData.length ?? 0) >= AUDIT_PAGE);

    setRequestsAvailable(loaded !== null);

  }

  // The server's own sentence for a refusal such as
  // "already a member" or "at least one owner".
  const refusal = (requestError) =>
    requestError.detail ?? "That change could not be made.";

  // Returns true when the invitation was saved.

  function invite(inviteEmail, role) {

    let result = null;

    return runEdit(async (token) => {

      result = await inviteMember(
        inviteEmail,
        role,
        token,
        businessId
      );

      setInvitations((previous) => [
        result.invitation,
        ...previous.filter(
          (invitation) => invitation.id !== result.invitation.id
        ),
      ]);

    }, () => deliveryMessage(inviteEmail, result), refusal);

  }

  function deliveryMessage(inviteEmail, result) {

    if (result.delivery === "sent") {
      return `Invitation emailed to ${inviteEmail}.`;
    }

    if (result.delivery === "existing_account") {

      return result.emailed
        ? `${inviteEmail} already has a CoreStore account. ` +
          "We emailed them: they join the next time they sign in."
        : `${inviteEmail} already has a CoreStore account. ` +
          "No email was sent: ask them to sign in, and they " +
          "will join automatically.";

    }

    return (
      "The invitation was saved, but the email could not be " +
      "sent. Try \"Send again\" in a few minutes."
    );

  }

  function sendInvitationAgain(invitation) {

    let result = null;

    return runEdit(async (token) => {

      result = await resendInvitation(
        invitation.id,
        token,
        businessId
      );

    }, () => deliveryMessage(invitation.email, result), () =>
      "That invitation is no longer waiting. Refresh records."
    );

  }

  function cancelInvitation(invitation) {

    return runEdit(async (token) => {

      await revokeInvitation(invitation.id, token, businessId);

      setInvitations((previous) =>
        previous.filter((other) => other.id !== invitation.id)
      );

    }, "Invitation cancelled.");

  }

  // Changing your own role, or leaving, changes
  // what you may see: everything is loaded again.

  async function changeMemberRole(member, role) {

    if (role === member.role) return;

    const own = member.user_id === profile?.user_id;

    const changed = await runEdit(async (token) => {

      await updateMemberRole(
        member.user_id,
        role,
        token,
        businessId
      );

      if (!own) {

        setMembers((previous) =>
          previous.map((other) =>
            other.user_id === member.user_id
              ? { ...other, role }
              : other
          )
        );

        await refreshPrivacy(token, businessId, profile?.role);

      }

    }, "Role changed.", refusal);

    if (changed && own) loadRecords();

  }

  async function removeTeamMember(member) {

    const own = member.user_id === profile?.user_id;

    const removed = await runEdit(async (token) => {

      await removeMember(member.user_id, token, businessId);

      if (!own) {

        await refreshMembers(token, businessId);

        await refreshPrivacy(token, businessId, profile?.role);

      }

    }, own
      ? "You have left the business."
      : "Member removed. Their leads and tickets are now unassigned.",
    refusal);

    if (removed && own) loadRecords();

  }

  function approvePrivacyRequest(request) {

    return runEdit(async (token) => {

      await completePrivacyRequest(request.id, token, businessId);

      const sameEmail = (record) =>
        record.email?.toLowerCase() === request.email?.toLowerCase();

      setLeads((previous) =>
        previous.filter((lead) => !sameEmail(lead))
      );

      setTickets((previous) =>
        previous.filter((ticket) => !sameEmail(ticket))
      );

      await refreshPrivacy(token, businessId, profile?.role);

    }, "The customer's records were deleted.", () =>
      "That request has already been handled. Refresh records."
    );

  }

  function declinePrivacyRequestFor(request) {

    return runEdit(async (token) => {

      await declinePrivacyRequest(request.id, token, businessId);

      await refreshPrivacy(token, businessId, profile?.role);

    }, "Request declined. Nothing was deleted.");

  }

  function loadOlderActivity() {

    const last = auditLog[auditLog.length - 1];

    if (!last) return;

    return runEdit(async (token) => {

      const view = viewRef.current;

      const older = await getAuditLog(
        token,
        businessId,
        last.created_at
      );

      if (view !== viewRef.current || !Array.isArray(older)) return;

      setAuditLog((previous) => [
        ...previous,
        ...older.filter(
          (entry) => !previous.some((shown) => shown.id === entry.id)
        ),
      ]);

      setAuditMore(older.length >= AUDIT_PAGE);

    }, "");

  }


// ==========================================
// 7d. CHOOSE A PASSWORD AFTER AN INVITATION
// ==========================================

  const passwordReady =
    newPassword.length >= MIN_PASSWORD &&
    newPassword === repeatPassword;

  async function choosePassword(event) {

    event.preventDefault();

    if (!passwordReady || requestRef.current || !supabase) return;

    setBusy(true);

    setError("");

    let saved = false;

    try {

      const { error: passwordError } =
        await supabase.auth.updateUser({ password: newPassword });

      saved = !passwordError;

    } catch {

      saved = false;

    }

    setBusy(false);

    if (!saved) {

      setError(
        "That password was not accepted. Choose a longer " +
        "or less common one and try again."
      );

      return;

    }

    setNewPassword("");

    setRepeatPassword("");

    setWelcome(null);

    if (arrivedToReset) {
      setSuccess("Your new password is saved.");
    }

    sessionReadyRef.current = true;

    loadRecords();

  }


// ==========================================
// 8. SIGN OUT
// ==========================================

  function logout() {

    if (requestRef.current) {
      return;
    }

    clearSession();

    setError("");

  }


// ==========================================
// 9. DERIVED BUSINESS METRICS
// ==========================================

  const newLeads = leads.filter(
    (lead) => lead.status === "new"
  ).length;

  const qualifiedLeads = leads.filter(
    (lead) => lead.status === "qualified"
  ).length;

  const unresolvedTickets = tickets.filter(
    (ticket) => ticket.status !== "resolved"
  ).length;

  const openGaps = gaps.filter(
    (gap) => gap.status === "open"
  ).length;


// ==========================================
// 9b. LEAD PRIORITY OVERRIDE (v0.7)
// ==========================================
// A staff member's own priority, with a reason.
// priority null removes it.

  function changeLeadPriority(leadId, priority, reason) {

    return runEdit(async (token) => {

      const qualification = await overrideLeadPriority(
        leadId,
        priority,
        reason,
        token,
        businessId
      );

      setLeads((previous) =>
        previous.map((lead) =>
          lead.id === leadId
            ? { ...lead, qualification }
            : lead
        )
      );

    }, priority
      ? "Lead priority saved."
      : "Calculated priority restored.");

  }


// ==========================================
// 9c. FOLLOW-UPS AND ALERTS (v0.7 step 3)
// ==========================================

  // Mark a lead's or ticket's follow-up done, or
  // reopen it.

  function changeTaskStatus(taskId, status) {

    const known = [
      ...tasks,
      ...leads.map((lead) => lead.task),
      ...tickets.map((ticket) => ticket.task),
      leadDetail?.task,
    ].find((task) => task?.id === taskId);

    return runEdit(async (token) => {

      const task = await updateTaskStatus(
        taskId,
        status,
        token,
        businessId,
        known?.version
      );

      const withTask = (records) =>
        records.map((record) =>
          record.task?.id === task.id
            ? { ...record, task }
            : record
        );

      setLeads(withTask);

      setTickets(withTask);

      setLeadDetail((previous) =>
        previous?.task?.id === task.id
          ? { ...previous, task }
          : previous
      );

      await refreshTasks(token, businessId);

    }, status === "done"
      ? "Follow-up marked done."
      : "Follow-up reopened.",
    CONFLICT_MESSAGE,
    reloadAfterConflict);

  }


// ==========================================
// 9d. OWNER COMMAND CENTER (v0.7 step 5)
// ==========================================

  // After a 409: show the latest records, with the
  // reason, so the next attempt starts from them.

  function reloadAfterConflict() {

    loadRecords(null, undefined, CONFLICT_MESSAGE);

  }


  // Open follow-ups. Never fails the caller.

  async function refreshTasks(token, targetBusiness) {

    try {

      const taskData = await getOpenTasks(token, targetBusiness);

      if (!Array.isArray(taskData)) {
        throw new Error("Unexpected API response.");
      }

      setTasks(taskData);

      setTasksUnavailable(false);

    } catch {

      setTasks([]);

      setTasksUnavailable(true);

    }

  }


  // The numbers for the Overview. Runs beside
  // everything else. An answer is used only if the
  // business and the period asked for are still
  // the ones on screen.

  async function loadMetrics(targetBusiness, days, zone) {

    const view = viewRef.current;

    const request = ++metricsRequestRef.current;

    const current = () =>
      view === viewRef.current &&
      request === metricsRequestRef.current;

    setMetricsState("loading");

    try {

      const token = await currentToken();

      const data = await getMetrics(
        token,
        targetBusiness,
        metricsRange(days, zone)
      );

      if (!current()) return;

      if (!data?.leads || !Array.isArray(data.won_value)) {
        throw new Error("Unexpected API response.");
      }

      setMetrics(data);

      setMetricsState("ready");

    } catch {

      if (!current()) return;

      setMetrics(null);

      setMetricsState("unavailable");

    }

  }


  function changeMetricsDays(days) {

    setMetricsDays(days);

    loadMetrics(businessId, days, timezoneRef.current);

  }


  // One lead with its history, under the same rule
  // as the numbers.

  async function loadLeadDetail(leadId, targetBusiness) {

    const view = viewRef.current;

    const request = ++detailRequestRef.current;

    const current = () =>
      view === viewRef.current &&
      request === detailRequestRef.current;

    try {

      const token = await currentToken();

      const data = await getLeadDetail(leadId, token, targetBusiness);

      if (!current()) return;

      if (!Array.isArray(data?.activities)) {
        throw new Error("Unexpected API response.");
      }

      setLeadDetail(data);

      setLeadDetailState("ready");

    } catch {

      if (!current()) return;

      setLeadDetail(null);

      setLeadDetailState("unavailable");

    }

  }


  // status: a status the user already chose in the
  // list, to finish in the lead's own form.

  function openLead(leadId, status = null) {

    setActiveTab("leads");

    setOpenLeadId(leadId);

    setPendingStatus(status);

    setLeadDetail(null);

    setLeadDetailState("loading");

    loadLeadDetail(leadId, businessId);

  }


  function closeLead() {

    detailRequestRef.current += 1;

    setOpenLeadId(null);

    setLeadDetail(null);

    setPendingStatus(null);

  }


  function mergeLead(updated) {

    setLeads((previous) =>
      previous.map((lead) =>
        lead.id === updated.id ? { ...lead, ...updated } : lead
      )
    );

    setLeadDetail((previous) =>
      previous?.id === updated.id
        ? { ...previous, ...updated }
        : previous
    );

  }


  // Change a lead's status, outcome or assignee.
  // Sent with the version that was on screen.

  function saveLead(lead, changes) {

    return runEdit(async (token) => {

      const updated = await updateLead(
        lead.id,
        changes,
        token,
        businessId,
        lead.version
      );

      mergeLead(updated);

      setPendingStatus(null);

      await refreshTasks(token, businessId);

      // The change is saved. The history is read
      // again to show it.
      if (openLeadId === lead.id) {

        try {

          const detail = await getLeadDetail(
            lead.id,
            token,
            businessId
          );

          if (Array.isArray(detail?.activities)) {
            setLeadDetail(detail);
          }

        } catch {

          // The saved lead is already on screen.

        }

      }

    },
    "Lead updated.",
    CONFLICT_MESSAGE,
    reloadAfterConflict);

  }


  // The status menu in the list. A status that
  // needs more (a value, a reason) opens the lead.

  function chooseLeadStatus(lead, status) {

    if (
      status === "won" ||
      status === "lost" ||
      isClosed(lead.status)
    ) {

      openLead(lead.id, status);

      return;

    }

    saveLead(lead, { status });

  }


  async function addLeadNote(type, note) {

    const leadId = openLeadId;

    return runEdit(async (token) => {

      const activity = await addLeadActivity(
        leadId,
        type,
        note,
        token,
        businessId
      );

      setLeadDetail((previous) =>
        previous?.id === leadId
          ? {
              ...previous,
              activities: [...previous.activities, activity],
            }
          : previous
      );

    }, type === "note"
      ? "Note added."
      : "Contact attempt recorded.");

  }


  function saveTicket(ticket, changes) {

    return runEdit(async (token) => {

      const updated = await updateTicket(
        ticket.id,
        changes,
        token,
        businessId,
        ticket.version
      );

      setTickets((previous) =>
        previous.map((existing) =>
          existing.id === updated.id
            ? { ...existing, ...updated }
            : existing
        )
      );

      await refreshTasks(token, businessId);

    },
    "Support ticket updated.",
    CONFLICT_MESSAGE,
    reloadAfterConflict);

  }


  // Lists are loaded a page at a time.

  function changeLeadFilter(status) {

    setLeadFilter(status);

    return runEdit(async (token) => {

      const page = await firstPage(
        getLeadsPage, getLeads, token, businessId, status
      );

      setLeads(page.rows);

      setLeadCursor(page.nextCursor);

    }, "Leads loaded.");

  }


  function changeTicketFilter(status) {

    setTicketFilter(status);

    return runEdit(async (token) => {

      const page = await firstPage(
        getTicketsPage, getTickets, token, businessId, status
      );

      setTickets(page.rows);

      setTicketCursor(page.nextCursor);

    }, "Support tickets loaded.");

  }


  function loadMore(kind) {

    const [getPaged, cursor, status, setRecords, setCursor] =
      kind === "lead"
        ? [getLeadsPage, leadCursor, leadFilter, setLeads, setLeadCursor]
        : [
            getTicketsPage, ticketCursor, ticketFilter,
            setTickets, setTicketCursor,
          ];

    return runEdit(async (token) => {

      const page = await getPaged(token, businessId, {
        cursor,
        status: status || undefined,
      });

      // A record that arrived since the last page is
      // not shown twice.
      setRecords((previous) => [
        ...previous,
        ...page.rows.filter(
          (row) => !previous.some((shown) => shown.id === row.id)
        ),
      ]);

      setCursor(page.nextCursor);

    }, kind === "lead"
      ? "More leads loaded."
      : "More support tickets loaded.");

  }


  function openFromActionCenter(kind, recordId) {

    if (kind === "lead") {

      openLead(recordId);

    } else {

      setActiveTab("tickets");

    }

  }


  function retryAlert(alert) {

    // The alert may already have been sent.
    if (
      alert.state === "unknown" &&
      !window.confirm(
        "This alert may already have been sent. " +
        "Send it again anyway?"
      )
    ) {
      return false;
    }

    return runEdit(async (token) => {

      const updated = await retryNotification(
        alert.id,
        token,
        businessId
      );

      setAlerts((previous) =>
        previous.map((existing) =>
          existing.id === updated.id ? updated : existing
        )
      );

    },
    "The alert will be sent again shortly.",
    "This alert can no longer be sent again. Refresh your records.");

  }


  function saveAlertRecipients(recipients) {

    return runEdit(async (token) => {

      setAlertSettings(
        await updateAlertSettings(recipients, token, businessId)
      );

    }, "Alert recipients saved.");

  }


  function saveInstallSettings(changes) {

    return runEdit(async (token) => {

      setInstallSettings(
        await updateInstallSettings(changes, token, businessId)
      );

    }, "Settings saved.");

  }


  // Which lead or ticket an alert is about, for
  // signed-in staff only. The alert itself holds
  // no customer details.

  function describeAlertRecord(alert) {

    if (alert.lead_id) {

      return (
        leads.find((lead) => lead.id === alert.lead_id)?.name ??
        "Lead not in the current list"
      );

    }

    return (
      tickets.find((ticket) => ticket.id === alert.ticket_id)?.subject ??
      "Ticket not in the current list"
    );

  }


// ==========================================
// 10. CUSTOMER LEAD MANAGEMENT
// ==========================================

  function renderLeads() {

    if (openLeadId) {

      return (

        <LeadDetail
          // key: a status chosen in the list starts
          // the form at that status
          key={`${openLeadId}-${pendingStatus ?? ""}`}
          lead={leadDetail}
          state={leadDetailState}
          members={members}
          currency={installSettings?.currency ?? "USD"}
          canReopen={canEdit}
          initialStatus={pendingStatus}
          busy={busy}
          onBack={closeLead}
          onSave={(changes) => saveLead(leadDetail, changes)}
          onAddActivity={addLeadNote}
          onOverride={changeLeadPriority}
          onTaskChange={changeTaskStatus}
        />

      );

    }

    return (

      <section className="admin-records">

        <h2>Customer leads</h2>

        <p>
          Review and manage customer opportunities.
        </p>

        <div className="list-controls">

          <label>

            Show

            <select
              value={leadFilter}
              disabled={busy}
              onChange={(event) =>
                changeLeadFilter(event.target.value)
              }
            >

              <option value="">All statuses</option>

              {LEAD_STATUSES.map((status) => (
                <option key={status.value} value={status.value}>
                  {status.label}
                </option>
              ))}

            </select>

          </label>

          <span role="status">
            {leads.length} shown, newest first
            {leadCursor ? " · more available" : ""}
          </span>

        </div>

        {leads.length === 0 && (

          <div className="admin-empty-state">

            <Users size={30} />

            <p>
              {leadFilter
                ? "No leads with this status."
                : "No customer leads recorded yet."}
            </p>

          </div>

        )}

        {leads.map((lead) => (

          <article
            key={lead.id}
            className="admin-record"
          >

            <div className="admin-record-heading">

              <div>

                <h3>{lead.name}</h3>

                <p>{lead.email}</p>

              </div>

              <span className="admin-status">

                {leadStatusLabel(lead.status)}

              </span>

            </div>

            <p className="admin-record-description">

              {lead.interest}

            </p>

            <p className="admin-record-date">

              Received: {formatDate(lead.created_at)}
              {" · "}
              {memberName(members, lead.assignee_id)}

            </p>

            <LeadQualification
              lead={lead}
              busy={busy}
              onOverride={changeLeadPriority}
            />

            <FollowUpTask
              task={lead.task}
              busy={busy}
              onChange={changeTaskStatus}
            />

            <label>

              Lead status

              <select

                value={leadStatusValue(lead.status)}

                disabled={busy}

                onChange={(event) =>
                  chooseLeadStatus(lead, event.target.value)
                }

              >

                {LEAD_STATUSES.map((status) => (

                  <option

                    key={status.value}

                    value={status.value}

                  >

                    {status.label}

                  </option>

                ))}

              </select>

            </label>

            <button
              type="button"
              className="contact-secondary lead-open"
              disabled={busy}
              onClick={() => openLead(lead.id)}
            >
              Open lead: outcome, owner, notes and history
            </button>

          </article>

        ))}

        {leadCursor && (

          <div className="list-more">

            <button
              type="button"
              className="contact-secondary"
              disabled={busy}
              onClick={() => loadMore("lead")}
            >
              Load more leads
            </button>

          </div>

        )}

      </section>

    );

  }


// ==========================================
// 11. SUPPORT TICKET MANAGEMENT
// ==========================================

  function renderTickets() {

    return (

      <section className="admin-records">

        <h2>Support tickets</h2>

        <p>
          Manage inquiries requiring human assistance.
        </p>

        <div className="list-controls">

          <label>

            Show

            <select
              value={ticketFilter}
              disabled={busy}
              onChange={(event) =>
                changeTicketFilter(event.target.value)
              }
            >

              <option value="">All statuses</option>

              {TICKET_STATUSES.map((status) => (
                <option key={status.value} value={status.value}>
                  {status.label}
                </option>
              ))}

            </select>

          </label>

          <span role="status">
            {tickets.length} shown, newest first
            {ticketCursor ? " · more available" : ""}
          </span>

        </div>

        {tickets.length === 0 && (

          <div className="admin-empty-state">

            <Ticket size={30} />

            <p>
              {ticketFilter
                ? "No support tickets with this status."
                : "No support tickets recorded yet."}
            </p>

          </div>

        )}

        {tickets.map((ticket) => (

          <article

            key={ticket.id}

            className="admin-record"

          >

            <div className="admin-record-heading">

              <div>

                <h3>{ticket.subject}</h3>

                <p>{ticket.email}</p>

              </div>

              <span className="admin-status">

                {formatStatus(
                  ticket.status,
                  TICKET_STATUSES
                )}

              </span>

            </div>

            <p className="admin-record-description">

              {ticket.description}

            </p>

            {ticket.transcript?.length > 0 && (

              <details className="admin-transcript">

                <summary>

                  Chat conversation
                  ({ticket.transcript.length}{" "}
                  {ticket.transcript.length === 1
                    ? "message"
                    : "messages"})

                </summary>

                <ol>

                  {ticket.transcript.map(
                    (entry, index) => (

                      <li
                        key={index}
                        className={
                          `transcript-${entry.role}`
                        }
                      >

                        <strong>
                          {entry.role === "customer"
                            ? "Customer"
                            : "AI assistant"}
                        </strong>

                        <p>{entry.text}</p>

                      </li>

                    )
                  )}

                </ol>

              </details>

            )}

            <p className="admin-record-date">

              Received: {formatDate(ticket.created_at)}

            </p>

            <FollowUpTask
              task={ticket.task}
              busy={busy}
              onChange={changeTaskStatus}
            />

            <label>

              Ticket status

              <select

                value={ticket.status}

                disabled={busy}

                onChange={(event) =>
                  saveTicket(ticket, { status: event.target.value })
                }

              >

                {TICKET_STATUSES.map((status) => (

                  <option

                    key={status.value}

                    value={status.value}

                  >

                    {status.label}

                  </option>

                ))}

              </select>

            </label>

            <label>

              Assigned to

              <select
                value={ticket.assignee_id ?? ""}
                disabled={busy || members.length === 0}
                onChange={(event) =>
                  saveTicket(ticket, {
                    assignee_id: event.target.value || null,
                  })
                }
              >

                <option value="">Unassigned</option>

                {ticket.assignee_id &&
                  !members.some(
                    (member) => member.user_id === ticket.assignee_id
                  ) && (
                    <option value={ticket.assignee_id}>
                      {memberName(members, ticket.assignee_id)}
                    </option>
                  )}

                {members.map((member) => (
                  <option key={member.user_id} value={member.user_id}>
                    {member.email}
                  </option>
                ))}

              </select>

            </label>

          </article>

        ))}

        {ticketCursor && (

          <div className="list-more">

            <button
              type="button"
              className="contact-secondary"
              disabled={busy}
              onClick={() => loadMore("ticket")}
            >
              Load more support tickets
            </button>

          </div>

        )}

      </section>

    );

  }


// ==========================================
// 12. BUSINESS OVERVIEW
// ==========================================

  function renderOverview() {

    return (

      <section className="admin-overview">

        {canEdit && (

          <GettingStarted
            key={businessId}
            businessId={businessId}
            steps={setupSteps({
              business: businessSettings,
              documents,
              install: installSettings,
              alertSettings,
              members,
              invitations,
              sightings: widgetSightings,
              isOwner: profile?.role === "owner",
            })}
            requestedPlan={installSettings?.requested_plan ?? null}
            onGo={goToSetupStep}
          />

        )}

        <h2>Business overview</h2>

        <p>
          Monitor your loaded customer opportunities
          and support requests.
        </p>

        <div className="admin-metrics">

          <MetricCard

            label="Loaded customer leads"

            value={leads.length}

            Icon={Users}

          />

          <MetricCard

            label="New opportunities"

            value={newLeads}

            Icon={Target}

          />

          <MetricCard

            label="Qualified leads"

            value={qualifiedLeads}

            Icon={ShieldCheck}

          />

          <MetricCard

            label="Unresolved tickets"

            value={unresolvedTickets}

            Icon={Ticket}

          />

          <MetricCard

            label="Open knowledge gaps"

            value={gapsUnavailable ? "—" : openGaps}

            Icon={MessageCircleQuestion}

          />

        </div>


        {/* Results for a period, counted by the
            database (v0.7 step 5) */}

        <MetricsPanel
          metrics={metrics}
          state={metricsState}
          days={metricsDays}
          onChangeDays={changeMetricsDays}
        />


        {/* Lead pipeline */}

        <section className="admin-pipeline">

          <h3>Lead pipeline (loaded leads)</h3>

          {LEAD_STATUSES.map((status) => {

            const count = leads.filter(

              (lead) =>
                leadStatusValue(lead.status) === status.value

            ).length;

            const percentage =
              leads.length === 0

                ? 0

                : (count / leads.length) * 100;

            return (

              <div

                className="pipeline-row"

                key={status.value}

              >

                <span>{status.label}</span>

                <progress

                  value={percentage}

                  max={100}

                  aria-label={
                    `${status.label} lead percentage`
                  }

                />

                <strong>{count}</strong>

              </div>

            );

          })}

        </section>


        {/* Recent customer opportunities */}

        <section className="admin-records">

          <h3>Recent customer opportunities</h3>

          {leads.length === 0 && (

            <p>No customer opportunities yet.</p>

          )}

          {leads.slice(0, 5).map((lead) => (

            <article

              key={lead.id}

              className="admin-record"

            >

              <h3>{lead.name}</h3>

              <p>{lead.interest}</p>

              <span className="admin-status">

                {leadStatusLabel(lead.status)}

              </span>

            </article>

          ))}

        </section>

      </section>

    );

  }


// ==========================================
// 13. MAIN USER INTERFACE
// ==========================================

  return (

    <main className="admin-workspace">


      {/* Official CoreStore branding */}

      <header className="admin-header">

        <BrandLogo size="medium" />

        <div>

          <span className="section-eyebrow">

            CORESTORE AI

          </span>

          <h1>Business Operations Center</h1>

          <p>

            The Core of Your Business, Powered by AI.

          </p>

        </div>

      </header>


      {/* Error feedback */}

      {error && (

        <div

          className="error-notice"

          role="alert"

        >

          <AlertCircle size={20} />

          <span>{error}</span>

        </div>

      )}


      {/* Success feedback */}

      {success && (

        <div

          className="admin-success-notice"

          role="status"

        >

          <ShieldCheck size={20} />

          <span>{success}</span>

        </div>

      )}


      {/* Administrator authentication */}

      {!authorized && welcome ? (

        <section className="admin-login">

          <form
            className="admin-login-form"
            onSubmit={choosePassword}
          >

            <KeyRound size={36} />

            <h2>
              {arrivedToReset
                ? "Choose a new password"
                : "Choose a password"}
            </h2>

            {welcome === "checking" ? (

              <p role="status">Checking your link...</p>

            ) : (

              <>

                <p>
                  {arrivedToReset
                    ? "Choose a new password for your CoreStore " +
                      "account. Your old password will stop working."
                    : "Welcome. Choose a password for your " +
                      "CoreStore account. You will use it with " +
                      "your email address to sign in from now on."}
                </p>

                <label>
                  New password
                  <input
                    type="password"
                    value={newPassword}
                    onChange={(event) =>
                      setNewPassword(event.target.value)
                    }
                    minLength={MIN_PASSWORD}
                    autoComplete="new-password"
                    disabled={busy}
                    required
                  />
                  <small>At least {MIN_PASSWORD} characters.</small>
                </label>

                <label>
                  Type it again
                  <input
                    type="password"
                    value={repeatPassword}
                    onChange={(event) =>
                      setRepeatPassword(event.target.value)
                    }
                    autoComplete="new-password"
                    disabled={busy}
                    required
                  />
                  {repeatPassword && newPassword !== repeatPassword && (
                    <small role="alert">
                      The two passwords do not match.
                    </small>
                  )}
                </label>

                <button
                  type="submit"
                  className="contact-action"
                  disabled={busy || !passwordReady}
                >
                  {busy ? "Saving..." : "Save password and continue"}
                </button>

              </>

            )}

          </form>

        </section>

      ) : !authorized && forgotPassword ? (

        <section className="admin-login">

          <PasswordResetRequest
            initialEmail={email}
            onBack={() => setForgotPassword(false)}
          />

        </section>

      ) : !authorized ? (

        <section className="admin-login">

          <form

            className="admin-login-form"

            onSubmit={loadRecords}

          >

            <ShieldCheck size={36} />

            <h2>Sign in</h2>

            {/* Only where development happens. */}
            {devTokenOffered && (

              <div
                className="admin-signin-methods"
                role="group"
                aria-label="Sign-in method"
              >

                <button
                  type="button"
                  aria-pressed={signInMethod === "account"}
                  onClick={() => {
                    setSignInMethod("account");
                    setError("");
                  }}
                  disabled={busy}
                >
                  Account
                </button>

                <button
                  type="button"
                  aria-pressed={signInMethod === "token"}
                  onClick={() => {
                    setSignInMethod("token");
                    setError("");
                  }}
                  disabled={busy}
                >
                  Development token
                </button>

              </div>

            )}

            {signInMethod === "account" ? (

              <>

                <p>

                  Sign in with your CoreStore account
                  to manage your business records.

                </p>

                <label>

                  Email address

                  <input

                    type="email"

                    value={email}

                    onChange={(event) =>
                      setEmail(event.target.value)
                    }

                    autoComplete="username"

                    disabled={busy || !authConfigured}

                    required

                  />

                </label>

                <label>

                  Password

                  <input

                    type="password"

                    value={password}

                    onChange={(event) =>
                      setPassword(event.target.value)
                    }

                    autoComplete="current-password"

                    disabled={busy || !authConfigured}

                    required

                  />

                </label>

                {authConfigured && (

                  <>

                    <button
                      type="button"
                      className="admin-text-button"
                      onClick={() => {
                        setError("");
                        setForgotPassword(true);
                      }}
                      disabled={busy}
                    >
                      Forgot password?
                    </button>

                    <p className="admin-signup-link">
                      New to CoreStore?{" "}
                      <a href="/signup">Create your account</a>
                    </p>

                  </>

                )}

              </>

            ) : (

              <>

                <p>

                  Enter the CORESTORE_ADMIN_TOKEN from the
                  backend .env file. For local development
                  only.

                </p>

                <label>

                  Development token

                  <input

                    type="password"

                    value={devToken}

                    onChange={(event) =>
                      setDevToken(event.target.value)
                    }

                    autoComplete="off"

                    disabled={busy}

                    required

                  />

                </label>

              </>

            )}

            <button

              type="submit"

              className="contact-action"

              disabled={
                busy ||
                (signInMethod === "account" && !authConfigured) ||
                !credentialsEntered
              }

            >

              {busy

                ? "Signing in..."

                : "Sign in"}

            </button>

            {signInMethod === "account" && !authConfigured && (

              <p role="alert">

                Account sign-in is not configured for
                this deployment.

              </p>

            )}

          </form>

        </section>

      ) : (


        /* Authorized business workspace */

        <>

          <div className="admin-toolbar">

            <span className="admin-authenticated">

              <ShieldCheck size={17} />

              {profile
                ? `${profile.business_name} · ${
                    profile.auth_method === "development_token"
                      ? "Development token"
                      : ROLE_LABELS[profile.role] ?? profile.role
                  }`
                : "Signed in"}

            </span>

            {businesses.length > 1 && (

              <label className="admin-business-picker">

                Business

                <select

                  value={businessId ?? ""}

                  onChange={(event) =>
                    loadRecords(null, event.target.value)
                  }

                  disabled={busy}

                >

                  {businesses.map((business) => (

                    <option
                      key={business.business_id}
                      value={business.business_id}
                    >
                      {business.business_name} ·{" "}
                      {ROLE_LABELS[business.role] ?? business.role}
                    </option>

                  ))}

                </select>

              </label>

            )}

            <div className="admin-toolbar-actions">

              <button

                type="button"

                className="contact-secondary"

                onClick={() => loadRecords()}

                disabled={busy}

              >

                <RefreshCw size={16} />

                Refresh records

              </button>

              <button

                type="button"

                className="contact-secondary"

                onClick={logout}

                disabled={busy}

              >

                <LogOut size={16} />

                Sign out

              </button>

            </div>

          </div>


          {/* Dashboard navigation */}

          <nav

            className="admin-navigation"

            aria-label="Business dashboard"

          >

            {NAV_ITEMS.map(
              ({ value, label, Icon }) => (

                <button

                  key={value}

                  type="button"

                  className={
                    activeTab === value
                      ? "admin-tab active"
                      : "admin-tab"
                  }

                  aria-pressed={
                    activeTab === value
                  }

                  disabled={busy}

                  onClick={() => {

                    if (openLeadId) closeLead();

                    setActiveTab(value);

                  }}

                >

                  <Icon size={18} />

                  {label}

                </button>

              )
            )}

          </nav>


          {/* Loading feedback */}

          {busy && (

            <div

              className="loading-state"

              role="status"

            >

              <LoaderCircle

                size={20}

                className="spinner"

              />

              Processing business records...

            </div>

          )}


          {/* Render the selected view */}

          <div

            className="admin-content"

            aria-busy={busy}

          >

            {activeTab === "overview" &&
              renderOverview()}

            {activeTab === "actions" && (

              <ActionCenter
                tasks={tasks}
                unavailable={tasksUnavailable}
                members={members}
                userId={profile?.user_id ?? null}
                busy={busy}
                onDone={(task) => changeTaskStatus(task.id, "done")}
                onOpen={openFromActionCenter}
              />

            )}

            {activeTab === "leads" &&
              renderLeads()}

            {activeTab === "tickets" &&
              renderTickets()}

            {activeTab === "alerts" && (

              <AlertsPanel
                alerts={alerts}
                settings={alertSettings}
                unavailable={alertSettings === null}
                canEdit={canEdit}
                busy={busy}
                describeRecord={describeAlertRecord}
                onRetry={retryAlert}
                onSaveRecipients={saveAlertRecipients}
              />

            )}

            {activeTab === "gaps" && (

              <KnowledgeGaps
                key={businessId}
                gaps={gaps}
                unavailable={gapsUnavailable}
                documents={documents}
                drafts={drafts}
                canDraft={draftsAvailable}
                busy={busy}
                onSave={saveGap}
                onDraftAnswer={draftAnswerToGap}
                onOpenKnowledge={() => setActiveTab("knowledge")}
              />

            )}

            {activeTab === "knowledge" && (

              <KnowledgeManager
                key={businessId}
                documents={documents}
                drafts={drafts}
                draftsAvailable={draftsAvailable}
                unavailable={knowledgeUnavailable}
                canEdit={canEdit}
                busy={busy}
                members={members}
                userId={profile?.user_id ?? null}
                draftSeed={draftSeed}
                onDraftSeedUsed={() => setDraftSeed(null)}
                onCreate={addDocument}
                onUpdate={changeDocument}
                onSaveDraft={saveDraft}
                onDiscardDraft={discardDraft}
                onPublishDraft={publishDraft}
                onLoadVersions={loadDocumentVersions}
                onRollback={rollbackDocument}
                onPreview={previewDraft}
              />

            )}

            {activeTab === "privacy" && (

              <PrivacySettings
                retentionDays={retentionDays}
                unavailable={retentionDays === null}
                canEdit={canEdit}
                busy={busy}
                members={members}
                requests={privacyRequests}
                auditLog={auditLog}
                requestsAvailable={requestsAvailable}
                auditMore={auditMore}
                onSaveRetention={saveRetention}
                onErase={eraseCustomerRecords}
                onApproveRequest={approvePrivacyRequest}
                onDeclineRequest={declinePrivacyRequestFor}
                onLoadOlderActivity={loadOlderActivity}
              />

            )}

            {activeTab === "team" && (

              <TeamSettings
                key={businessId}
                members={members}
                invitations={invitations}
                invitationsAvailable={invitationsAvailable}
                isOwner={profile?.role === "owner"}
                userId={profile?.user_id ?? null}
                busy={busy}
                onInvite={invite}
                onResend={sendInvitationAgain}
                onRevoke={cancelInvitation}
                onChangeRole={changeMemberRole}
                onRemove={removeTeamMember}
              />

            )}

            {activeTab === "install" && (

              <InstallSettings
                settings={installSettings}
                sightings={widgetSightings}
                canEdit={canEdit}
                busy={busy}
                onSave={saveInstallSettings}
              />

            )}

            {activeTab === "business" && (

              <BusinessSettings
                business={businessSettings}
                unavailable={knowledgeUnavailable}
                canEdit={canEdit}
                busy={busy}
                onSave={saveBusinessSettings}
              />

            )}

          </div>

        </>

      )}


      {/* Customer workspace navigation */}

      <footer className="admin-footer">

        <a href="/chat">

          <ArrowLeft size={16} />

          Return to customer workspace

        </a>

        <span>

          Powered by CoreStore AI

        </span>

      </footer>

    </main>

  );

}
