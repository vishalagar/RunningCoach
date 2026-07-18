import { useCallback, useEffect, useMemo, useState } from "react";
import {
  createGroup,
  getGroup,
  joinGroup,
  leaveGroup,
  listGroups,
  rotateGroupInvite,
} from "../api.js";
import { secondsToClock } from "../format.js";
import { Thinking } from "../components/ui.jsx";

const EMPTY_CREATE_FORM = { name: "", description: "" };

function asNumber(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function groupCollection(payload) {
  if (Array.isArray(payload)) return payload;
  return payload?.groups || [];
}

function fullGroup(result) {
  return result?.group || result;
}

function memberName(member) {
  return member.name || member.user_name || member.email || "Unnamed runner";
}

function memberInitials(member) {
  return memberName(member)
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

function weeklyDistance(member) {
  return asNumber(member.weekly_distance_km ?? member.weekly_km);
}

function weeklyRuns(member) {
  return asNumber(member.runs_last_7_days ?? member.weekly_run_count);
}

function distanceThirtyDays(member) {
  return asNumber(member.distance_last_30_days ?? member.distance_30d_km);
}

function prediction(member) {
  return member.latest_prediction_seconds ?? member.predicted_time_seconds;
}

function isLeader(group) {
  return Boolean(
    group?.is_leader ||
      group?.viewer_is_leader ||
      group?.role === "leader" ||
      group?.my_role === "leader",
  );
}

function GroupPicker({ groups, selectedId, onSelect }) {
  return (
    <aside className="group-rack card" aria-label="Your groups">
      <div className="group-rack-heading">
        <div>
          <p className="eyebrow">Your squads</p>
          <h2>{groups.length} active</h2>
        </div>
        <span className="group-rack-mark" aria-hidden="true">
          {groups.length}
        </span>
      </div>
      <div className="group-picker-list">
        {groups.map((group) => (
          <button
            type="button"
            key={group.id}
            className={
              group.id === selectedId
                ? "group-picker active"
                : "group-picker"
            }
            onClick={() => onSelect(group.id)}
          >
            <span className="group-picker-name">{group.name}</span>
            <span className="group-picker-meta">
              {group.member_count ?? 0} runner{group.member_count === 1 ? "" : "s"}
              {group.role === "leader" ? " · leader" : ""}
            </span>
          </button>
        ))}
      </div>
    </aside>
  );
}

function MemberRow({ member, rank, maxDistance }) {
  const km = weeklyDistance(member);
  const pct = maxDistance ? Math.max(5, Math.round((km / maxDistance) * 100)) : 0;
  const time = prediction(member);

  return (
    <li className="member-row">
      <span className="member-rank">{String(rank).padStart(2, "0")}</span>
      <span className="member-avatar" aria-hidden="true">
        {memberInitials(member)}
      </span>
      <span className="member-identity">
        <b>
          {memberName(member)}
          {member.role === "leader" && <em>Captain</em>}
        </b>
        <small>{member.city || "Training remotely"}</small>
      </span>
      <span className="member-pace">
        <i aria-hidden="true"><span style={{ width: `${pct}%` }} /></i>
        <b>{km.toFixed(1)} km</b>
        <small>this week</small>
      </span>
      <span className="member-runs">
        <b>{weeklyRuns(member)}</b>
        <small>runs</small>
      </span>
      <span className="member-prediction">
        <b>{secondsToClock(time)}</b>
        <small>{member.latest_prediction_confidence || "estimate"}</small>
      </span>
    </li>
  );
}

function GroupDetail({
  group,
  onRotateInvite,
  rotatingInvite,
  onLeave,
  onCancelLeave,
  confirmingLeave,
  leaving,
}) {
  const members = useMemo(
    () =>
      [...(group.members || [])].sort(
        (left, right) => weeklyDistance(right) - weeklyDistance(left),
      ),
    [group.members],
  );
  const maxDistance = Math.max(...members.map(weeklyDistance), 0);
  const totalDistance = members.reduce(
    (total, member) => total + weeklyDistance(member), 0);
  const runnersThisWeek = members.filter((member) => weeklyRuns(member) > 0).length;
  const leader = members.find((member) => member.role === "leader");
  const leaderView = isLeader(group);

  return (
    <section className="group-detail" aria-live="polite">
      <div className="group-signal card">
        <div className="group-signal-copy">
          <p className="eyebrow">
            {leaderView
              ? "You lead this squad"
              : (group.leader_name || leader)
                ? `Led by ${group.leader_name || memberName(leader)}`
                : "A shared training crew"}
          </p>
          <h2>{group.name}</h2>
          <p>{group.description || "A shared lane for honest training and steady progress."}</p>
        </div>
        <div className="group-signal-stats" aria-label="Group weekly summary">
          <span><b>{totalDistance.toFixed(1)}</b><small>km logged</small></span>
          <span><b>{runnersThisWeek}/{members.length}</b><small>moving this week</small></span>
        </div>
        <div className="group-relay" aria-label={`${members.length} group members, ordered by this week's distance`}>
          {members.map((member, index) => (
            <span
              key={member.user_id || member.id || `${memberName(member)}-${index}`}
              className={weeklyRuns(member) ? "active" : ""}
              style={{ flexGrow: Math.max(1, weeklyDistance(member)) }}
              title={`${memberName(member)}: ${weeklyDistance(member).toFixed(1)} km this week`}
            />
          ))}
        </div>
      </div>

      <div className="group-detail-grid">
        <section className="member-board card">
          <div className="section-heading">
            <div>
              <p className="eyebrow">The relay board</p>
              <h2>Week in motion.</h2>
            </div>
            <span className="member-count">{members.length} runner{members.length === 1 ? "" : "s"}</span>
          </div>

          {members.length ? (
            <ol className="member-list">
              {members.map((member, index) => (
                <MemberRow
                  key={member.user_id || member.id || `${memberName(member)}-${index}`}
                  member={member}
                  rank={index + 1}
                  maxDistance={maxDistance}
                />
              ))}
            </ol>
          ) : (
            <div className="member-empty">
              <p>No runners have joined yet.</p>
              <span>Share the invite below to get the relay board moving.</span>
            </div>
          )}
        </section>

        <aside className="group-controls card">
          {leaderView ? (
            <>
              <p className="eyebrow">Captain controls</p>
              <h2>Bring the squad in.</h2>
              <p className="group-control-copy">Anyone with this code can join {group.name}. Rotate it if it has travelled farther than intended.</p>
              <div className="invite-code" aria-label="Group invite code">
                <span>Invite code</span>
                <b>{group.invite_code || "Loading…"}</b>
              </div>
              <button
                type="button"
                className="secondary-action"
                onClick={onRotateInvite}
                disabled={rotatingInvite}
              >
                {rotatingInvite ? "Rotating code…" : "Rotate invite code"}
                <span>↻</span>
              </button>
            </>
          ) : (
            <>
              <p className="eyebrow">Team agreement</p>
              <h2>Keep the pace honest.</h2>
              <p className="group-control-copy">This board is for progress, not pressure. Use it to show up together and celebrate the quiet work.</p>
              <div className="group-note-line">
                <span aria-hidden="true">↗</span>
                {distanceThirtyDays(members[0] || {}) ? "Thirty-day totals update after every logged run." : "Your first logged run will appear here."}
              </div>
            </>
          )}

          <button
            type="button"
            className="leave-group-button"
            onClick={onLeave}
            disabled={leaving}
          >
            {leaving ? "Leaving group…" : "Leave this group"}
          </button>
          {confirmingLeave && (
            <div className="leave-confirm-inline" role="alert">
              <p><b>Leave {group.name}?</b> Your stats will no longer be visible to this group.</p>
              <div>
                <button type="button" className="run-delete armed" onClick={onLeave} disabled={leaving}>Yes, leave</button>
                <button type="button" className="run-delete" onClick={onCancelLeave} disabled={leaving}>Keep training</button>
              </div>
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}

export default function GroupsPage({ setToast = () => {} }) {
  const [groups, setGroups] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [activeGroup, setActiveGroup] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState("");
  const [createForm, setCreateForm] = useState(EMPTY_CREATE_FORM);
  const [inviteCode, setInviteCode] = useState("");
  const [creating, setCreating] = useState(false);
  const [joining, setJoining] = useState(false);
  const [rotatingInvite, setRotatingInvite] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [confirmingLeave, setConfirmingLeave] = useState(false);

  const loadGroups = useCallback(async (preferredId) => {
    setError("");
    try {
      const loaded = groupCollection(await listGroups());
      setGroups(loaded);
      setSelectedId((current) => {
        if (preferredId && loaded.some((group) => group.id === preferredId)) return preferredId;
        if (current && loaded.some((group) => group.id === current)) return current;
        return loaded[0]?.id || null;
      });
    } catch (err) {
      setError(err.message);
      setGroups([]);
    }
  }, []);

  useEffect(() => {
    loadGroups();
  }, [loadGroups]);

  useEffect(() => {
    if (!selectedId) {
      setActiveGroup(null);
      return undefined;
    }

    let cancelled = false;
    setLoadingDetail(true);
    setError("");
    getGroup(selectedId)
      .then((result) => {
        if (!cancelled) setActiveGroup(fullGroup(result));
      })
      .catch((err) => {
        if (!cancelled) {
          setActiveGroup(null);
          setError(err.message);
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDetail(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const create = async (event) => {
    event.preventDefault();
    setCreating(true);
    setError("");
    try {
      const created = fullGroup(await createGroup({
        name: createForm.name.trim(),
        description: createForm.description.trim() || undefined,
      }));
      setCreateForm(EMPTY_CREATE_FORM);
      await loadGroups(created?.id);
      setToast({ title: "Group created", message: `${created?.name || "Your squad"} is ready for its first run.` });
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  };

  const join = async (event) => {
    event.preventDefault();
    setJoining(true);
    setError("");
    try {
      const joined = fullGroup(await joinGroup(inviteCode.trim().toUpperCase()));
      setInviteCode("");
      await loadGroups(joined?.id);
      setToast({ title: "You joined the squad", message: `${joined?.name || "Your group"} can now see your training progress.` });
    } catch (err) {
      setError(err.message);
    } finally {
      setJoining(false);
    }
  };

  const rotate = async () => {
    if (!activeGroup) return;
    setRotatingInvite(true);
    setError("");
    try {
      const result = await rotateGroupInvite(activeGroup.id);
      const code = result?.invite_code || result?.group?.invite_code;
      setActiveGroup((current) => (current ? { ...current, invite_code: code || current.invite_code } : current));
      setGroups((current) =>
        current?.map((group) =>
          group.id === activeGroup.id ? { ...group, invite_code: code || group.invite_code } : group,
        ),
      );
      setToast({ title: "Invite code rotated", message: "The previous code no longer admits new runners." });
    } catch (err) {
      setError(err.message);
    } finally {
      setRotatingInvite(false);
    }
  };

  const leave = async () => {
    if (!activeGroup) return;
    if (!confirmingLeave) {
      setConfirmingLeave(true);
      return;
    }
    setLeaving(true);
    setError("");
    try {
      const leftName = activeGroup.name;
      await leaveGroup(activeGroup.id);
      setConfirmingLeave(false);
      setActiveGroup(null);
      await loadGroups();
      setToast({ title: "Left group", message: `${leftName} will no longer see your training progress.` });
    } catch (err) {
      setError(err.message);
    } finally {
      setLeaving(false);
    }
  };

  return (
    <div className="groups-page">
      <section className="page-heading group-heading">
        <p className="eyebrow">Group training / shared progress</p>
        <h1>Put your miles in the same lane.</h1>
        <p className="lede">Start a small running crew or join one with an invite code. See the work each person is putting in, then keep the next run on the calendar together.</p>
      </section>

      <section className="group-action-grid" aria-label="Create or join a group">
        <form className="group-form group-create card" onSubmit={create}>
          <p className="eyebrow">Start a squad</p>
          <h2>Set the pace.</h2>
          <label>
            Group name
            <input
              required
              maxLength="100"
              placeholder="Saturday long run"
              value={createForm.name}
              onChange={(event) => setCreateForm({ ...createForm, name: event.target.value })}
            />
          </label>
          <label>
            What are you training for? <span>optional</span>
            <textarea
              maxLength="500"
              placeholder="One shared goal, one steady crew."
              value={createForm.description}
              onChange={(event) => setCreateForm({ ...createForm, description: event.target.value })}
            />
          </label>
          <button className="primary" disabled={creating}>
            {creating ? "Creating group…" : "Create group"}
            <span>→</span>
          </button>
        </form>

        <form className="group-form group-join card" onSubmit={join}>
          <p className="eyebrow">Already have a crew?</p>
          <h2>Step into their lane.</h2>
          <p>Ask the group captain for the current invite code. It links your real training data to this board.</p>
          <label>
            Invite code
            <input
              required
              maxLength="32"
              autoCapitalize="characters"
              placeholder="RUN-TOGETHER"
              value={inviteCode}
              onChange={(event) => setInviteCode(event.target.value.toUpperCase())}
            />
          </label>
          <button className="secondary-action" disabled={joining}>
            {joining ? "Joining group…" : "Join group"}
            <span>→</span>
          </button>
        </form>
      </section>

      {error && (
        <div className="group-error error-block" role="alert">
          <p className="error">{error}</p>
          {groups !== null && <button type="button" className="choice" onClick={() => loadGroups()}>Retry</button>}
        </div>
      )}

      {groups === null && <Thinking label="Loading your training groups…" />}

      {groups?.length === 0 && !error && (
        <section className="group-empty card">
          <p className="eyebrow">No group yet</p>
          <h2>The relay board is waiting.</h2>
          <p>Build a small crew for the runs that are easier to finish when someone else is out there too.</p>
        </section>
      )}

      {groups?.length > 0 && (
        <section className="group-workspace">
          <GroupPicker groups={groups} selectedId={selectedId} onSelect={(id) => {
            setConfirmingLeave(false);
            setSelectedId(id);
          }} />
          <div>
            {loadingDetail && <Thinking label="Reading the group’s training board…" />}
            {activeGroup && !loadingDetail && (
              <GroupDetail
                group={activeGroup}
                onRotateInvite={rotate}
                rotatingInvite={rotatingInvite}
                onLeave={leave}
                onCancelLeave={() => setConfirmingLeave(false)}
                confirmingLeave={confirmingLeave}
                leaving={leaving}
              />
            )}
          </div>
        </section>
      )}
    </div>
  );
}
