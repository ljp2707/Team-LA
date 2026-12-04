import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { myReminders, myTasks } from "../api/tasks";
import type { MyTasks as MyTasksData, MyTasksSort, TaskRow, TaskStatus } from "../api/types";
import { CalendarFeedCard } from "../components/CalendarFeedCard";
import { changeStatus, MyTaskRow } from "../components/TaskRow";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Chips } from "../components/ui/Chips";
import { SectionLabel } from "../components/ui/Bits";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/States";
import { useToast } from "../components/ui/Toast";
import { useApi } from "../hooks/useApi";

type Filter = "all" | "week" | "overdue";

const LATER_SHOWN = 5;

const GROUPS: { key: keyof MyTasksData["groups"]; label: string; tone?: "late" }[] = [
  { key: "overdue", label: "Overdue", tone: "late" },
  { key: "this_week", label: "This week" },
  { key: "later", label: "Later" },
  { key: "done_recently", label: "Done recently" },
];

/** True when every word typed appears in the task's name, program, site, type or role. Same rule as the Dashboard search. */
function matchesSearch(task: TaskRow, search: string): boolean {
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const text = [task.name, task.project_name, task.site, task.program_type, task.role]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return words.every((word) => text.includes(word));
}

const SORTS: { value: MyTasksSort; label: string }[] = [
  { value: "due", label: "Due date" },
  { value: "program", label: "Program" },
  { value: "location", label: "Location" },
];

export function MyTasks() {
  const toast = useToast();
  // Filters live in the address, so a filtered view can be refreshed or shared.
  const [params, setParams] = useSearchParams();
  const show = params.get("show");
  const filter: Filter = show === "week" || show === "overdue" ? show : "all";
  const project = params.get("project") ?? "";
  const programType = params.get("type") ?? "";
  const sortParam = params.get("sort");
  const sort: MyTasksSort = sortParam === "program" || sortParam === "location" ? sortParam : "due";
  const [showAll, setShowAll] = useState(false);
  const [search, setSearch] = useState("");
  const tasks = useApi(
    () =>
      myTasks({
        filter: filter === "all" ? undefined : filter,
        project: project || undefined,
        program_type: programType || undefined,
        sort: sort === "due" ? undefined : sort,
      }),
    [filter, project, programType, sort],
  );

  /** Change one filter in the address. Empty or default values are left out. */
  function setParam(name: string, value: string, defaultValue = "") {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value && value !== defaultValue) next.set(name, value);
        else next.delete(name);
        return next;
      },
      { replace: true },
    );
  }
  const filtered = filter !== "all" || Boolean(project || programType);
  const reminders = useApi(myReminders, []);

  function update(id: string, change: Partial<TaskRow> | null, saved?: TaskRow) {
    tasks.setData((current) => {
      if (!current) return current;
      const groups = Object.fromEntries(
        Object.entries(current.groups).map(([key, rows]) => [
          key,
          (rows as TaskRow[]).map((row) => (row.id === id ? (saved ?? { ...row, ...change }) : row)),
        ]),
      ) as MyTasksData["groups"];
      return { ...current, groups };
    });
  }

  function onStatus(task: TaskRow, status: TaskStatus) {
    void changeStatus(task, status, update, toast.error).then(() => {
      if (status === "Done") toast.show(`Marked ${task.name} done.`);
      void reminders.reload();
    });
  }

  const data = tasks.data;
  const total = data ? Object.values(data.groups).reduce((sum, rows) => sum + rows.length, 0) : 0;
  const searching = search.trim() !== "";
  const matchCount = data
    ? Object.values(data.groups).reduce((sum, rows) => sum + (rows as TaskRow[]).filter((t) => matchesSearch(t, search)).length, 0)
    : 0;

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>My Tasks</h1>
        </div>
      </header>

      {/* Full width, above both columns, so the filters never run under the Reminders card. */}
      <div className="toolbar toolbar--wrap toolbar--compact-search">
        <label className="search-field">
          <span className="visually-hidden">Search tasks</span>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
            <circle cx="7" cy="7" r="5" fill="none" stroke="currentColor" strokeWidth="1.8" />
            <path d="m11 11 3.5 3.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
          <input
            type="search"
            className="input"
            placeholder="Search tasks"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setSearch("")}
          />
        </label>
        <Chips<Filter>
          label="Show"
          value={filter}
          onChange={(value) => setParam("show", value, "all")}
          options={[
            { value: "all", label: "All" },
            { value: "week", label: "Due this week" },
            { value: "overdue", label: "Overdue" },
          ]}
        />
        <label className="inline-select">
          <span>Project</span>
          <select className="input select" value={project} onChange={(event) => setParam("project", event.target.value)}>
            <option value="">All projects</option>
            {data?.projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        {/* Shows only when some of your tasks have a program type (or it is in use). */}
        {(data?.filters.program_types.length || programType) && (
          <label className="inline-select">
            <span>Program type</span>
            <select
              className="input select"
              value={programType}
              onChange={(event) => setParam("type", event.target.value)}
            >
              <option value="">All types</option>
              {data?.filters.program_types.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="inline-select inline-select--sort">
          <span>Sort by</span>
          <select className="input select" value={sort} onChange={(event) => setParam("sort", event.target.value, "due")}>
            {SORTS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="page--aside page-columns">
        <div className="page-main">
          {tasks.error ? (
            <ErrorState error={tasks.error} onRetry={tasks.reload} />
          ) : !data ? (
            <LoadingState label="Loading your tasks" />
          ) : total === 0 ? (
            <Card>
              <EmptyState title={filtered ? "No tasks match" : "Nothing assigned to you"}>
                {filtered
                  ? "Try All, and clear the other filters, to see everything assigned to you."
                  : "When an admin gives you a task it shows up here."}
              </EmptyState>
            </Card>
          ) : searching && matchCount === 0 ? (
            <Card>
              <EmptyState title={`No tasks match "${search.trim()}"`}>
                Check the spelling, or{" "}
                <button type="button" className="link-button" onClick={() => setSearch("")}>
                  clear the search
                </button>
                .
              </EmptyState>
            </Card>
          ) : (
            <Card className="task-card" aria-busy={tasks.loading}>
              {GROUPS.map(({ key, label, tone }) => {
                let rows = data.groups[key].filter((task) => matchesSearch(task, search));
                if (!rows.length) return null;
                const extra = key === "later" ? Math.max(0, rows.length - LATER_SHOWN) : 0;
                if (extra && !showAll) rows = rows.slice(0, LATER_SHOWN);
                return (
                  <section key={key} className="task-group" aria-label={label}>
                    <SectionLabel tone={tone}>{label}</SectionLabel>
                    <ul className="rows">
                      {rows.map((task) => (
                        <MyTaskRow key={task.id} task={task} onStatus={onStatus} />
                      ))}
                    </ul>
                    {/* One button whose label changes, so keyboard focus stays on it. */}
                    {extra > 0 && (
                      <button
                        type="button"
                        className="text-button"
                        aria-expanded={showAll}
                        onClick={() => setShowAll(!showAll)}
                      >
                        {showAll ? "Show less" : `Show ${extra} more`}
                      </button>
                    )}
                  </section>
                );
              })}
            </Card>
          )}
        </div>

        <aside className="page-aside">
          {data?.do_this_first && (
            <section className="first-card" aria-label="Do this first">
              <p className="eyebrow-light">Do this first</p>
              <h2>{data.do_this_first.name}</h2>
              <p>{data.do_this_first.reason}</p>
              <Button variant="light" to={`/tasks/${data.do_this_first.id}`}>
                Open task
              </Button>
            </section>
          )}
          <Card>
            <h2>Reminders</h2>
            {reminders.error ? (
              <p className="muted">Reminders did not load.</p>
            ) : !reminders.data ? (
              <LoadingState label="Loading reminders" />
            ) : reminders.data.reminders.length === 0 ? (
              <p className="muted">No reminders coming up.</p>
            ) : (
              <ul className="reminder-list">
                {reminders.data.reminders.slice(0, 6).map((r, index) => (
                  <li key={`${r.date}-${index}`}>
                    <strong>{r.when}</strong>
                    <span className="muted">
                      {r.task_id ? <Link to={`/tasks/${r.task_id}`}>{r.text}</Link> : r.text}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <CalendarFeedCard />
        </aside>
      </div>
    </div>
  );
}
