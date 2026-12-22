
"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import { useAuth } from "@clerk/nextjs";

import {
  Activity,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  Database,
  RefreshCw,
  Search,
  ShieldCheck,
  Users,
} from "lucide-react";

import {
  getSchoolWorkloadAnalytics,
  type SchoolWorkloadAnalytics,
  type TeacherWorkload,
} from "@/services/workload-analytics";
import { matchesTeacherSearch } from "@/lib/workload-search";

const DAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
] as const;

type FilterType =
  | "all"
  | "exceeded"
  | "at-limit"
  | "within";

function formatNumber(
  value: number | null | undefined,
): string {
  if (typeof value !== "number") {
    return "—";
  }

  return value.toLocaleString();
}

function getStatusLabel(status: string): string {
  switch (status) {
    case "exceeds_limit":
      return "Exceeds limit";

    case "at_limit":
      return "At limit";

    case "within_limit":
      return "Within limit";

    case "limit_not_valid":
      return "Limit unavailable";

    default:
      return "Not classified";
  }
}

function StatusBadge({
  status,
}: {
  status: string;
}) {
  const className =
    status === "exceeds_limit"
      ? "border-red-200 bg-red-50 text-red-700"
      : status === "at_limit"
        ? "border-amber-200 bg-amber-50 text-amber-800"
        : status === "within_limit"
          ? "border-emerald-200 bg-emerald-50 text-emerald-700"
          : "border-slate-200 bg-slate-100 text-slate-600";

  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-semibold ${className}`}
    >
      {getStatusLabel(status)}
    </span>
  );
}

function MetricCard({
  title,
  value,
  description,
  icon: Icon,
}: {
  title: string;
  value: number | string;
  description: string;
  icon: typeof Users;
}) {
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-500">
            {title}
          </p>

          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-950">
            {value}
          </p>

          <p className="mt-2 text-xs text-slate-500">
            {description}
          </p>
        </div>

        <div className="rounded-xl bg-emerald-50 p-3 text-emerald-700">
          <Icon size={21} />
        </div>
      </div>
    </article>
  );
}

function DailyWorkloadChart({
  teachers,
}: {
  teachers: TeacherWorkload[];
}) {
  const dailyTotals = useMemo(() => {
    return DAYS.map((day) => ({
      day,
      total: teachers.reduce(
        (sum, teacher) =>
          sum +
          (teacher.daily_scheduled_periods?.[day] ?? 0),
        0,
      ),
    }));
  }, [teachers]);

  const maximum = Math.max(
    1,
    ...dailyTotals.map((item) => item.total),
  );

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-6">
        <h3 className="text-lg font-semibold text-slate-900">
          Daily school workload
        </h3>

        <p className="mt-1 text-sm text-slate-500">
          Total scheduled teacher-periods for each school day.
        </p>
      </div>

      <div className="space-y-5">
        {dailyTotals.map((item) => (
          <div key={item.day}>
            <div className="mb-2 flex items-center justify-between text-sm">
              <span className="font-medium text-slate-700">
                {item.day}
              </span>

              <span className="font-semibold tabular-nums text-slate-900">
                {formatNumber(item.total)} periods
              </span>
            </div>

            <div className="h-3 overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-emerald-600 transition-all"
                style={{
                  width: `${(item.total / maximum) * 100}%`,
                }}
              />
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function TeacherWorkloadTable({
  teachers,
}: {
  teachers: TeacherWorkload[];
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[1100px] text-left text-sm">
        <thead>
          <tr className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <th className="px-4 py-3">Teacher</th>

            {DAYS.map((day) => (
              <th
                key={day}
                className="px-3 py-3 text-center"
              >
                {day.slice(0, 3)}
              </th>
            ))}

            <th className="px-3 py-3 text-center">
              Weekly
            </th>

            <th className="px-3 py-3 text-center">
              Daily limit
            </th>

            <th className="px-3 py-3 text-center">
              Weekly limit
            </th>

            <th className="px-4 py-3">
              Daily status
            </th>
          </tr>
        </thead>

        <tbody>
          {teachers.map((teacher) => (
            <tr
              key={teacher.teacher_id}
              className="border-b border-slate-100 hover:bg-slate-50"
            >
              <td className="px-4 py-3">
                <p className="font-semibold text-slate-900">
                  {teacher.teacher_name || teacher.teacher_id}
                </p>

                <p className="mt-1 text-xs text-slate-500">
                  {teacher.teacher_id}
                </p>
              </td>

              {DAYS.map((day) => {
                const count =
                  teacher.daily_scheduled_periods?.[day] ?? 0;

                const exceeds =
                  teacher.daily_limit !== null &&
                  teacher.daily_limit !== undefined &&
                  count > teacher.daily_limit;

                return (
                  <td
                    key={day}
                    className={`px-3 py-3 text-center font-medium tabular-nums ${
                      exceeds
                        ? "text-red-700"
                        : "text-slate-700"
                    }`}
                  >
                    {count}
                  </td>
                );
              })}

              <td className="px-3 py-3 text-center font-semibold tabular-nums text-slate-900">
                {teacher.weekly_scheduled_periods}
              </td>

              <td className="px-3 py-3 text-center tabular-nums">
                {formatNumber(teacher.daily_limit)}
              </td>

              <td className="px-3 py-3 text-center tabular-nums">
                {formatNumber(teacher.weekly_limit)}
              </td>

              <td className="px-4 py-3">
                <StatusBadge
                  status={teacher.daily_limit_status}
                />
              </td>
            </tr>
          ))}

          {teachers.length === 0 && (
            <tr>
              <td
                colSpan={10}
                className="px-4 py-10 text-center text-slate-500"
              >
                No teacher records match your search or filter.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

export function SchoolWorkloadDashboard() {
  const {
    getToken,
    isLoaded,
    isSignedIn,
  } = useAuth();

  const [data, setData] =
    useState<SchoolWorkloadAnalytics | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] =
    useState<FilterType>("all");

  const tokenProvider = useCallback(
    async () => getToken(),
    [getToken],
  );

  const loadAnalytics = useCallback(async () => {
    if (!isLoaded || !isSignedIn) {
      return;
    }

    setLoading(true);
    setError("");

    try {
      const result =
        await getSchoolWorkloadAnalytics(tokenProvider);

      setData(result);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load school workload analytics.",
      );
    } finally {
      setLoading(false);
    }
  }, [
    isLoaded,
    isSignedIn,
    tokenProvider,
  ]);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) {
      return;
    }

    // Defer the initial request so state updates inside loadAnalytics
    // do not run synchronously during the effect.
    const timeoutId = window.setTimeout(() => {
      void loadAnalytics();
    }, 0);

    return () => {
      window.clearTimeout(timeoutId);
    };
  }, [
    isLoaded,
    isSignedIn,
    loadAnalytics,
  ]);

  const filteredTeachers = useMemo(() => {
    if (!data) {
      return [];
    }

    const normalizedSearch =
      search.trim().toLowerCase();

    return data.teacher_workloads.filter(
      (teacher) => {
        const matchesSearch =
          matchesTeacherSearch(teacher, normalizedSearch);

        let matchesFilter = true;

        switch (filter) {
          case "exceeded":
            matchesFilter =
              teacher.daily_limit_status ===
              "exceeds_limit";
            break;

          case "at-limit":
            matchesFilter =
              teacher.daily_limit_status ===
              "at_limit";
            break;

          case "within":
            matchesFilter =
              teacher.daily_limit_status ===
              "within_limit";
            break;

          default:
            matchesFilter = true;
        }

        return matchesSearch && matchesFilter;
      },
    );
  }, [data, search, filter]);

  if (!isLoaded || !isSignedIn) {
    return null;
  }

  return (
    <section className="space-y-6">
      {/* HEADER */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="mb-2 flex items-center gap-2 text-sm font-medium text-emerald-700">
            <Activity size={17} />
            School analytics
          </div>

          <h2 className="text-2xl font-bold tracking-tight text-slate-950">
            School-wide Workload Analytics
          </h2>

          <p className="mt-1 text-sm text-slate-500">
            Read-only workload analysis from the imported school timetable.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadAnalytics()}
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RefreshCw
            size={16}
            className={loading ? "animate-spin" : ""}
          />

          {loading ? "Refreshing..." : "Refresh analytics"}
        </button>
      </div>

      {/* DATA SOURCE */}
      <div className="flex flex-wrap gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
          <ShieldCheck size={14} />
          {data?.read_only ? "Read-only" : "Status unavailable"}
        </span>

        <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-700">
          <Database size={14} />
          {data?.data_source ?? "Waiting for data"}
        </span>
      </div>

      {/* ERROR */}
      {error && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertTriangle
            size={19}
            className="mt-0.5 shrink-0"
          />

          <div>
            <p className="font-semibold">
              Unable to load workload analytics
            </p>

            <p className="mt-1">{error}</p>

            <p className="mt-2 text-xs">
              Check that FastAPI is running and your account
              has school administrator access.
            </p>
          </div>
        </div>
      )}

      {/* LOADING */}
      {loading && !data ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading school workload analytics...
        </div>
      ) : null}

      {/* DASHBOARD DATA */}
      {data && (
        <>
          {/* SUMMARY METRICS */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              title="Teachers included"
              value={formatNumber(
                data.summary.teachers_included,
              )}
              description={`${formatNumber(data.summary.teacher_records)} teacher records`}
              icon={Users}
            />

            <MetricCard
              title="Scheduled periods"
              value={formatNumber(
                data.summary.total_scheduled_teacher_periods,
              )}
              description={`${formatNumber(data.summary.timetable_lesson_records)} timetable lesson records`}
              icon={BookOpen}
            />

            <MetricCard
              title="Exceeding daily limits"
              value={formatNumber(
                data.summary.teachers_exceeding_daily_limit,
              )}
              description="Teachers exceeding a configured daily limit"
              icon={AlertTriangle}
            />

            <MetricCard
              title="At or above daily limits"
              value={formatNumber(
                data.summary.teachers_reaching_or_exceeding_daily_limit,
              )}
              description="Unique teachers; overlapping groups counted once"
              icon={Activity}
            />

            <MetricCard
              title="At daily limit"
              value={formatNumber(
                data.summary.teachers_at_daily_limit,
              )}
              description="Backend-reported count"
              icon={Clock}
            />

            <MetricCard
              title="At weekly limit"
              value={formatNumber(
                data.summary.teachers_at_weekly_limit,
              )}
              description="Backend-reported count"
              icon={CheckCircle2}
            />

            <MetricCard
              title="Lowest recorded workload"
              value={formatNumber(
                data.summary.lowest_recorded_workload,
              )}
              description="Scheduled periods per teacher per week"
              icon={Activity}
            />

            <MetricCard
              title="Highest recorded workload"
              value={formatNumber(
                data.summary.highest_recorded_workload,
              )}
              description="Scheduled periods per teacher per week"
              icon={Activity}
            />
          </div>

          {/* CHART AND EXCEPTIONS */}
          <div className="grid gap-5 xl:grid-cols-2">
            <DailyWorkloadChart
              teachers={data.teacher_workloads}
            />

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-lg font-semibold text-slate-900">
                Daily limit exceptions
              </h3>

              <p className="mt-1 text-sm text-slate-500">
                Teachers returned by the backend as reaching or exceeding
                their daily limit.
              </p>

              <div className="mt-4 max-h-[350px] space-y-3 overflow-y-auto">
                {data.daily_limit_exceptions.map(
                  (teacher) => (
                    <article
                      key={teacher.teacher_id}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="font-semibold text-slate-900">
                            {teacher.teacher_name}
                          </p>

                          <p className="text-xs text-slate-500">
                            {teacher.teacher_id}
                          </p>
                        </div>

                        <StatusBadge
                          status={teacher.daily_limit_status}
                        />
                      </div>

                      {teacher.days_exceeding_daily_limit.length > 0 && (
                        <p className="mt-2 text-xs text-red-800">
                          Exceeding on:{" "}
                          {teacher.days_exceeding_daily_limit.join(", ")}
                        </p>
                      )}

                      {teacher.days_at_daily_limit.length > 0 && (
                        <p className="mt-1 text-xs text-amber-800">
                          At limit on:{" "}
                          {teacher.days_at_daily_limit.join(", ")}
                        </p>
                      )}

                      <p className="mt-1 text-xs text-slate-600">
                        Weekly total:{" "}
                        {teacher.weekly_scheduled_periods} /{" "}
                        {formatNumber(teacher.weekly_limit)}
                      </p>
                    </article>
                  ),
                )}

                {data.daily_limit_exceptions.length === 0 && (
                  <p className="rounded-lg bg-emerald-50 p-4 text-sm text-emerald-800">
                    No daily limit exceptions were returned.
                  </p>
                )}
              </div>
            </section>
          </div>

          {/* TEACHER TABLE */}
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 p-5">
              <h3 className="text-lg font-semibold text-slate-900">
                Individual teacher workloads
              </h3>

              <p className="mt-1 text-sm text-slate-500">
                Compare Monday–Friday scheduled periods with configured
                daily and weekly limits.
              </p>

              <div className="mt-4 flex flex-col gap-3 md:flex-row">
                <div className="relative flex-1">
                  <Search
                    size={17}
                    className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                  />

                  <input
                    type="search"
                    value={search}
                    onChange={(event) =>
                      setSearch(event.target.value)
                    }
                    placeholder="Search teacher name or ID..."
                    className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-3 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100"
                  />
                </div>

                <select
                  value={filter}
                  onChange={(event) =>
                    setFilter(event.target.value as FilterType)
                  }
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-emerald-600"
                  aria-label="Filter teacher workload"
                >
                  <option value="all">All teachers</option>
                  <option value="exceeded">
                    Exceeding daily limit
                  </option>
                  <option value="at-limit">
                    At daily limit
                  </option>
                  <option value="within">
                    Within daily limit
                  </option>
                </select>
              </div>

              <p className="mt-3 text-xs text-slate-500">
                Showing {filteredTeachers.length} of{" "}
                {data.teacher_workloads.length} teachers
              </p>
            </div>

            <TeacherWorkloadTable
              teachers={filteredTeachers}
            />
          </section>

          {/* DATA QUALITY */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="font-semibold text-slate-900">
              Data quality checks
            </h3>

            <p className="mt-1 text-sm text-slate-500">
              Records flagged during workload aggregation.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {[
                {
                  label: "Missing teacher IDs",
                  value:
                    data.data_quality.teacher_records_missing_teacher_id,
                },
                {
                  label: "Lessons without matching teacher",
                  value:
                    data.data_quality.lesson_records_without_matching_teacher,
                },
                {
                  label: "Unknown day records",
                  value:
                    data.data_quality.lesson_records_with_unknown_day,
                },
                {
                  label: "Invalid period indexes",
                  value:
                    data.data_quality.lesson_records_with_invalid_period_index,
                },
              ].map((item) => (
                <div
                  key={item.label}
                  className="rounded-xl bg-slate-50 p-4"
                >
                  <p className="text-xs text-slate-500">
                    {item.label}
                  </p>

                  <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900">
                    {formatNumber(item.value)}
                  </p>
                </div>
              ))}
            </div>
          </section>

          {/* INTERPRETATION */}
          <div className="rounded-xl border border-blue-100 bg-blue-50 p-4 text-sm text-blue-900">
            <p className="font-semibold">
              Workload interpretation
            </p>

            <p className="mt-1">
              {data.interpretation_note}
            </p>

            <p className="mt-2 text-xs">
              This report describes the imported timetable only.
              It does not confirm teacher availability or modify
              any timetable.
            </p>
          </div>
        </>
      )}
    </section>
  );
}
