export type EmailStatsResponse = {
  invoice: number;
  customer_support: number;
  lead: number;
  admin: number;
  personal: number;
  important: number;
  total: number;
};

export type UserStatsResponse = {
  total_emails: number;
  emails_by_category: Record<string, number>;
  draft_count: number;
  emails_last_24h: number;
  important_count: number;
};

export type IngestionRunSummary = {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: string;
  ingested_count: number;
  important_count: number;
  draft_count_created: number;
  duration_ms: number | null;
  correlation_id: string | null;
  run_source: string;
  schedule_id: number | null;
};

export type IngestionRunDetail = IngestionRunSummary & {
  error_message: string | null;
};

export type GmailSyncSuccessResponse = {
  status: string;
  ingested: number;
  classified: number;
  user_id: number;
  run_id?: number;
  correlation_id?: string | null;
};

export type GmailSyncError = Error & {
  code?: string;
  correlationId?: string | null;
  status?: number;
};

export type SyncSchedule = {
  enabled: boolean;
  frequency_minutes: number;
  last_scheduled_at: string | null;
  next_run_at: string | null;
};

export type AuthenticatedUser = {
  id: number;
  email: string;
  gmail_email: string | null;
  is_admin: boolean;
};

export type AdminUserSummary = {
  id: number;
  email: string;
  gmail_email: string | null;
  is_admin: boolean;
  total_emails: number;
  important_emails: number;
  last_sync_at: string | null;
};

export type AdminUsersResponse = {
  items: AdminUserSummary[];
  total: number;
};

export type AdminIngestionRun = {
  id: number;
  user_id: number;
  user_email: string;
  run_source: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  ingested_count: number;
  important_count: number;
  draft_count_created: number;
  error_message: string | null;
  correlation_id: string | null;
  duration_ms: number | null;
};

export type AdminIngestionRunsResponse = {
  items: AdminIngestionRun[];
  total: number;
  limit: number;
  offset: number;
};

const DEFAULT_API_URL = "http://localhost:8000";
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_API_URL;

export async function fetchEmailStats(): Promise<EmailStatsResponse> {
  const response = await fetch(`${API_URL}/api/v1/emails/stats`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch stats: ${response.status}`);
  }

  const data = (await response.json()) as Partial<EmailStatsResponse>;

  return {
    invoice: data.invoice ?? 0,
    customer_support: data.customer_support ?? 0,
    lead: data.lead ?? 0,
    admin: data.admin ?? 0,
    personal: data.personal ?? 0,
    important: data.important ?? 0,
    total: data.total ?? 0,
  };
}

export async function fetchIngestionRuns(limit = 20, offset = 0): Promise<IngestionRunSummary[]> {
  const url = new URL(`${API_URL}/api/v1/me/ingestion-runs`);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));

  const response = await fetch(url.toString(), {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch ingestion runs");
  }

  return (await response.json()) as IngestionRunSummary[];
}

export async function fetchIngestionRunDetail(runId: number): Promise<IngestionRunDetail> {
  const response = await fetch(`${API_URL}/api/v1/me/ingestion-runs/${runId}`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch ingestion run details");
  }

  return (await response.json()) as IngestionRunDetail;
}

export async function fetchUserStats(): Promise<UserStatsResponse> {
  const response = await fetch(`${API_URL}/api/v1/me/stats`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch user stats");
  }

  const data = (await response.json()) as Partial<UserStatsResponse>;
  return {
    total_emails: data.total_emails ?? 0,
    emails_by_category: data.emails_by_category ?? {},
    draft_count: data.draft_count ?? 0,
    emails_last_24h: data.emails_last_24h ?? 0,
    important_count: data.important_count ?? 0,
  };
}

export async function registerUser(email: string, password: string): Promise<void> {
  const response = await fetch(`${API_URL}/api/v1/auth/register`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email, password }),
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Registration failed");
  }
}

export async function loginUser(email: string, password: string): Promise<AuthenticatedUser> {
  const response = await fetch(`${API_URL}/api/v1/auth/login`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({ username: email, password }),
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Login failed");
  }

  return (await response.json()) as AuthenticatedUser;
}

export async function fetchAdminUsers(): Promise<AdminUsersResponse> {
  const response = await fetch(`${API_URL}/api/v1/admin/users`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch admin users");
  }

  return (await response.json()) as AdminUsersResponse;
}

export async function fetchAdminIngestionRuns(
  limit = 20,
  offset = 0,
): Promise<AdminIngestionRunsResponse> {
  const url = new URL(`${API_URL}/api/v1/admin/ingestion-runs`);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));

  const response = await fetch(url.toString(), {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch ingestion runs");
  }

  return (await response.json()) as AdminIngestionRunsResponse;
}

export async function fetchCurrentUser(): Promise<AuthenticatedUser> {
  const response = await fetch(`${API_URL}/api/v1/auth/me`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to load user profile");
  }

  return (await response.json()) as AuthenticatedUser;
}

export async function getGoogleAuthUrl(state: string): Promise<string> {
  const url = new URL(`${API_URL}/api/v1/gmail/oauth/login`);
  url.searchParams.set("state", state);

  const response = await fetch(url.toString(), {
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to initialise Google OAuth");
  }

  const data = (await response.json()) as { authorization_url?: string };
  const authorizationUrl = data.authorization_url;
  if (!authorizationUrl) {
    throw new Error("Authorization URL missing from response");
  }

  return authorizationUrl;
}

export async function triggerGmailSync(): Promise<GmailSyncSuccessResponse> {
  const response = await fetch(`${API_URL}/api/v1/gmail/sync`, {
    method: "POST",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const err = new Error(error.detail ?? "Failed to sync Gmail inbox") as GmailSyncError;
    err.code = error.code;
    err.correlationId = error.correlation_id;
    err.status = response.status;
    throw err;
  }

  const data = (await response.json()) as GmailSyncSuccessResponse;
  return data;
}

export async function fetchSyncSchedule(): Promise<SyncSchedule> {
  const response = await fetch(`${API_URL}/api/v1/me/sync-schedule`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to load sync schedule");
  }

  return (await response.json()) as SyncSchedule;
}

export async function updateSyncSchedule(payload: {
  enabled: boolean;
  frequency_minutes?: number | null;
}): Promise<SyncSchedule> {
  const response = await fetch(`${API_URL}/api/v1/me/sync-schedule`, {
    method: "PUT",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to update sync schedule");
  }

  return (await response.json()) as SyncSchedule;
}

export type EmailListItem = {
  id: number;
  subject: string;
  snippet: string;
  ai_category: string | null;
  received_at: string;
};

export type EmailDetail = {
  id: number;
  subject: string;
  snippet: string;
  body_text: string;
  body_html: string | null;
  labels: string[] | Record<string, unknown> | null;
  ai_category: string | null;
  received_at: string;
};

export type ThreadPreviewLatestMessage = {
  id: number;
  subject: string;
  snippet: string;
  ai_category: string | null;
  is_important: boolean;
  received_at: string;
};

export type ThreadListItem = {
  thread_id: string;
  latest_message: ThreadPreviewLatestMessage;
  message_count: number;
  categories: string[];
  has_important: boolean;
};

export type ThreadMessage = {
  id: number;
  subject: string;
  snippet: string;
  body_text: string | null;
  body_html: string | null;
  ai_category: string | null;
  is_important: boolean;
  received_at: string;
  from_address: string | null;
  to_address: string | null;
};

export type ThreadDetail = {
  thread_id: string;
  messages: ThreadMessage[];
  categories: string[];
  has_important: boolean;
};

export async function fetchEmails(
  category?: string,
  limit: number = 20,
  offset: number = 0
): Promise<EmailListItem[]> {
  const url = new URL(`${API_URL}/api/v1/emails`);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));
  if (category) {
    url.searchParams.set("category", category);
  }

  const response = await fetch(url.toString(), {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch emails");
  }

  return (await response.json()) as EmailListItem[];
}

export async function fetchThreads(
  category?: string,
  limit: number = 20,
  offset: number = 0
): Promise<ThreadListItem[]> {
  const url = new URL(`${API_URL}/api/v1/threads`);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));
  if (category && category.trim() !== "") {
    url.searchParams.set("category", category);
  }

  const response = await fetch(url.toString(), {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch threads");
  }

  return (await response.json()) as ThreadListItem[];
}

export async function fetchThreadDetail(threadId: string): Promise<ThreadDetail> {
  const response = await fetch(`${API_URL}/api/v1/threads/${encodeURIComponent(threadId)}`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch thread");
  }

  return (await response.json()) as ThreadDetail;
}

export async function fetchEmailDetail(id: number): Promise<EmailDetail> {
  const response = await fetch(`${API_URL}/api/v1/emails/${id}`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch email details");
  }

  return (await response.json()) as EmailDetail;
}

export type DraftResponse = {
  id: number;
  email_message_id: number;
  draft_text: string;
  created_at: string;
  updated_at: string;
};

export type DraftTone = "professional" | "friendly" | "casual" | "brief";

export async function generateDraft(emailId: number, tone: DraftTone = "professional"): Promise<DraftResponse> {
  const response = await fetch(`${API_URL}/api/v1/emails/${emailId}/drafts/generate`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ tone }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to generate draft");
  }

  return (await response.json()) as DraftResponse;
}

export async function fetchDraft(draftId: number): Promise<DraftResponse> {
  const response = await fetch(`${API_URL}/api/v1/emails/drafts/${draftId}`, {
    cache: "no-store",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to fetch draft");
  }

  return (await response.json()) as DraftResponse;
}

export async function updateDraft(
  draftId: number,
  draftText: string,
): Promise<DraftResponse> {
  const response = await fetch(`${API_URL}/api/v1/emails/drafts/${draftId}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    credentials: "include",
    body: JSON.stringify({ draft_text: draftText }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to update draft");
  }

  return (await response.json()) as DraftResponse;
}

export async function sendDraft(draftId: number): Promise<{ status: string; message: string }> {
  const response = await fetch(`${API_URL}/api/v1/emails/drafts/${draftId}/send`, {
    method: "POST",
    credentials: "include",
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Failed to send draft");
  }

  return (await response.json()) as { status: string; message: string };
}

export async function logoutUser(): Promise<void> {
  const response = await fetch(`${API_URL}/api/v1/auth/logout`, {
    method: "POST",
    credentials: "include",
  });

  if (!response.ok && response.status !== 204) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail ?? "Logout failed");
  }
}
