// Single fetch wrapper for the PaceCoach API. Every helper returns parsed JSON
// or throws an Error whose message is safe to show the runner.

export async function api(path, options = {}) {
  const isFormData = options.body instanceof FormData;
  const response = await fetch(path, {
    credentials: "include",
    ...options,
    headers: isFormData
      ? options.headers || {}
      : { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail =
      typeof payload.detail === "string"
        ? payload.detail
        : "Something went wrong. Please try again.";
    throw new Error(detail);
  }
  return payload;
}

export const login = (email, name) =>
  api("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, name }),
  });
export const logout = () => api("/api/auth/logout", { method: "POST" });
export const fetchMe = () => api("/api/auth/me");
export const updateProfile = (changes) =>
  api("/api/users/me", { method: "PATCH", body: JSON.stringify(changes) });
export const deleteAccount = (confirmationEmail) =>
  api("/api/users/me", {
    method: "DELETE",
    body: JSON.stringify({ confirmation_email: confirmationEmail }),
  });

export const createGoal = (goal) =>
  api("/api/goals", { method: "POST", body: JSON.stringify(goal) });
export const fetchActiveGoal = () => api("/api/goals/active");
export const rebuildActiveGoal = () =>
  api("/api/goals/active/rebuild-plan", { method: "POST" });

export const fetchRuns = (daysBack = 90) =>
  api(`/api/runs?days_back=${daysBack}`);
export const createRun = (run) =>
  api("/api/runs", { method: "POST", body: JSON.stringify(run) });
export const deleteRun = (runId) =>
  api(`/api/runs/${runId}`, { method: "DELETE" });

export const fetchActivePlan = () => api("/api/plan/active");
export const fetchPlanHistory = () => api("/api/plan/history");
export const fetchPredictions = () => api("/api/predictions");
export const fetchNotes = (limit = 20) =>
  api(`/api/coach/notes?limit=${limit}`);
export const coachCheckin = () => api("/api/coach/checkin", { method: "POST" });
export const sendChat = (message) =>
  api("/api/coach/chat", { method: "POST", body: JSON.stringify({ message }) });
export const fetchChat = (limit = 50) => api(`/api/coach/chat?limit=${limit}`);

export const listGroups = () => api("/api/groups");
export const createGroup = (group) =>
  api("/api/groups", { method: "POST", body: JSON.stringify(group) });
export const joinGroup = (inviteCode) =>
  api("/api/groups/join", {
    method: "POST",
    body: JSON.stringify({ invite_code: inviteCode }),
  });
export const getGroup = (groupId) => api(`/api/groups/${groupId}`);
export const leaveGroup = (groupId) =>
  api(`/api/groups/${groupId}/leave`, { method: "POST" });
export const rotateGroupInvite = (groupId) =>
  api(`/api/groups/${groupId}/rotate-invite`, { method: "POST" });

export const fetchAdminStatus = () => api("/api/admin/status");
export const unlockAdmin = (password, accessKey) =>
  api("/api/admin/unlock", {
    method: "POST",
    body: JSON.stringify({ password, access_key: accessKey }),
  });
export const lockAdmin = () => api("/api/admin/lock", { method: "POST" });
export const fetchAdminOverview = () => api("/api/admin/overview");
export const fetchAdminUser = (userId) => api(`/api/admin/users/${userId}`);

export function uploadScreenshots(files) {
  const form = new FormData();
  files.forEach((file) => form.append("images", file));
  return api("/api/imports", { method: "POST", body: form });
}

export const confirmImport = (importId, runs) =>
  api(`/api/imports/${importId}/confirm`, {
    method: "POST",
    body: JSON.stringify({ runs }),
  });
