
"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useAuth, useUser } from "@clerk/nextjs";
import {
  CalendarDays,
  Clock3,
  GraduationCap,
  LoaderCircle,
  Plus,
  Trash2,
  KeyRound,
  Copy,
  CheckCircle2,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { ApiError } from "@/lib/api-client";
import { deleteTimetable, listTimetables } from "@/services/timetables";
import type { TimetableDocument } from "@/types/timetable";

// ---------------------------------------------------------
// TYPES
// ---------------------------------------------------------

interface TimetableGroup {
  id: string;
  title: string;
  versions: TimetableDocument[];
}

// ---------------------------------------------------------
// GROUP TIMETABLE VERSIONS
// ---------------------------------------------------------

function makeGroups(
  timetables: TimetableDocument[],
): TimetableGroup[] {
  const grouped = new Map<string, TimetableDocument[]>();

  for (const timetable of timetables) {
    const id = timetable.parentGroupId || timetable._id;

    grouped.set(id, [
      ...(grouped.get(id) || []),
      timetable,
    ]);
  }

  return [...grouped.entries()]
    .map(([id, versions]) => ({
      id,
      title:
        versions.find((item) => item.title)?.title ||
        "Untitled timetable",
      versions: [...versions].sort((a, b) =>
        (b.createdAt || "").localeCompare(a.createdAt || ""),
      ),
    }))
    .sort((a, b) =>
      (b.versions[0]?.createdAt || "").localeCompare(
        a.versions[0]?.createdAt || "",
      ),
    );
}

// ---------------------------------------------------------
// FORMAT DATE
// ---------------------------------------------------------

function formatDate(date?: string) {
  if (!date) return "Date unavailable";

  const parsed = new Date(date);

  return Number.isNaN(parsed.getTime())
    ? "Date unavailable"
    : parsed.toLocaleDateString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
}

// ---------------------------------------------------------
// DASHBOARD PAGE
// ---------------------------------------------------------

export default function DashboardPage() {
  // -------------------------------------------------------
  // CLERK AUTHENTICATION
  // -------------------------------------------------------

  const {
    getToken,
    isLoaded: authLoaded,
    isSignedIn,
  } = useAuth();

  const {
    user,
    isLoaded: userLoaded,
  } = useUser();

  // -------------------------------------------------------
  // TIMETABLE STATE
  // -------------------------------------------------------

  const [items, setItems] = useState<TimetableDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState("");

  const [selectedVersion, setSelectedVersion] =
    useState<Record<string, string>>({});

  // -------------------------------------------------------
  // JWT HELPER STATE
  // -------------------------------------------------------

  const [tokenLoading, setTokenLoading] = useState(false);
  const [tokenMessage, setTokenMessage] = useState("");
  const [tokenError, setTokenError] = useState(false);

  // -------------------------------------------------------
  // DERIVED DATA
  // -------------------------------------------------------

  const groups = useMemo(
    () => makeGroups(items),
    [items],
  );

  const tokenProvider = useCallback(
    () => getToken(),
    [getToken],
  );

  const userId = user?.id;

  // -------------------------------------------------------
  // FETCH TIMETABLES
  // -------------------------------------------------------

  const fetchItems = useCallback(
    () =>
      userId
        ? listTimetables(tokenProvider, userId)
        : Promise.resolve([]),
    [tokenProvider, userId],
  );

  // -------------------------------------------------------
  // GET AND COPY CLERK SESSION JWT
  // -------------------------------------------------------

  async function copyClerkToken() {
    setTokenLoading(true);
    setTokenMessage("");
    setTokenError(false);

    try {
      if (!authLoaded || !isSignedIn) {
        throw new Error(
          "Please sign in to your account first.",
        );
      }

      // Retrieve Clerk session JWT.
      const token = await getToken();

      if (!token) {
        throw new Error(
          "Clerk did not return a session token.",
        );
      }

      // Check clipboard availability.
      if (!navigator.clipboard?.writeText) {
        throw new Error(
          "Clipboard access is unavailable. Use localhost or HTTPS.",
        );
      }

      // Copy token without displaying it.
      await navigator.clipboard.writeText(token);

      setTokenMessage(
        "Clerk Session JWT copied successfully! You can now paste it into Swagger.",
      );
    } catch (cause) {
      setTokenError(true);

      setTokenMessage(
        cause instanceof Error
          ? cause.message
          : "Unable to retrieve the Clerk session token.",
      );
    } finally {
      setTokenLoading(false);
    }
  }

  // -------------------------------------------------------
  // LOAD SAVED TIMETABLES
  // -------------------------------------------------------

  useEffect(() => {
    // Wait until Clerk has loaded authentication and user data.
    if (!authLoaded || !userLoaded) {
      return;
    }

    // No user means there is no timetable request to make.
    // Do not call setState synchronously inside this effect.
    if (!userId) {
      return;
    }

    let active = true;

    async function loadTimetables() {
      try {
        const data = await fetchItems();

        if (active) {
          setItems(data);
        }
      } catch (cause: unknown) {
        if (active) {
          setError(
            cause instanceof ApiError
              ? cause.message
              : "Could not load saved timetables.",
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadTimetables();

    return () => {
      active = false;
    };
  }, [
    authLoaded,
    userLoaded,
    userId,
    fetchItems,
  ]);

  // -------------------------------------------------------
  // REFRESH TIMETABLES
  // -------------------------------------------------------

  async function refresh() {
    setLoading(true);
    setError("");

    try {
      setItems(await fetchItems());
    } catch (cause: unknown) {
      setError(
        cause instanceof ApiError
          ? cause.message
          : "Could not load saved timetables.",
      );
    } finally {
      setLoading(false);
    }
  }

  // -------------------------------------------------------
  // DELETE TIMETABLE
  // -------------------------------------------------------

  async function removeTimetable(
    item: TimetableDocument,
  ) {
    const confirmed = window.confirm(
      `Delete ${item.title || "this timetable"} (${item.versionName || "v1"})?`,
    );

    if (!confirmed) {
      return;
    }

    setBusyId(item._id);
    setError("");

    try {
      await deleteTimetable(tokenProvider, item._id);

      setItems((current) =>
        current.filter(
          (candidate) => candidate._id !== item._id,
        ),
      );

      // Remove the deleted version from the selection state.
      setSelectedVersion((current) => {
        const updated = { ...current };

        for (const group of groups) {
          if (group.versions.some((version) => version._id === item._id)) {
            if (updated[group.id] === item._id) {
              delete updated[group.id];
            }
          }
        }

        return updated;
      });
    } catch (cause: unknown) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not delete the timetable.",
      );
    } finally {
      setBusyId("");
    }
  }

  // -------------------------------------------------------
  // LOADING SCREEN
  // -------------------------------------------------------

  if (
    !authLoaded ||
    !userLoaded ||
    (Boolean(userId) && loading)
  ) {
    return (
      <main className="page-wrap">
        <div className="flex items-center gap-3 rounded-2xl bg-white p-8 text-slate-600">
          <LoaderCircle className="animate-spin" />

          Loading your timetables...
        </div>
      </main>
    );
  }

  // -------------------------------------------------------
  // MAIN DASHBOARD
  // -------------------------------------------------------

  return (
    <main className="page-wrap">

      {/* HEADER */}

      <div className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <p className="text-sm font-bold uppercase tracking-[.2em] text-emerald-700">
            Your workspace
          </p>

          <h1 className="page-title mt-3">
            Timetable dashboard
          </h1>

          <p className="page-subtitle mt-3">
            Review schedules you have created and continue
            working on a saved version.
          </p>
        </div>

        <Link
          href="/generate"
          className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-emerald-700 px-4 font-semibold text-white hover:bg-emerald-800"
        >
          <Plus size={17} />
          Create timetable
        </Link>
      </div>

      {/* ------------------------------------------------- */}
      {/* DEVELOPER AUTHENTICATION */}
      {/* ------------------------------------------------- */}

      {isSignedIn && (
        <Card className="mt-6 border-emerald-200">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <KeyRound
                size={20}
                className="text-emerald-700"
              />

              <CardTitle className="text-lg">
                Developer Authentication
              </CardTitle>

              <Badge variant="secondary">
                Local testing
              </Badge>
            </div>

            <p className="text-sm text-slate-600">
              Retrieve your Clerk session JWT to authorize
              requests in the SmartSchedule API Swagger
              documentation.
            </p>
          </CardHeader>

          <CardContent>
            <Button
              type="button"
              onClick={copyClerkToken}
              disabled={tokenLoading}
              className="gap-2 bg-emerald-700 hover:bg-emerald-800"
            >
              {tokenLoading ? (
                <LoaderCircle
                  size={17}
                  className="animate-spin"
                />
              ) : (
                <Copy size={17} />
              )}

              {tokenLoading
                ? "Getting token..."
                : "Get Clerk Session JWT"}
            </Button>

            {/* TOKEN RESULT */}

            {tokenMessage && (
              <div
                role="status"
                className={`mt-4 flex items-start gap-2 rounded-lg p-3 text-sm ${
                  tokenError
                    ? "bg-red-50 text-red-700"
                    : "bg-emerald-50 text-emerald-800"
                }`}
              >
                {tokenError ? (
                  <KeyRound
                    size={17}
                    className="mt-0.5 shrink-0"
                  />
                ) : (
                  <CheckCircle2
                    size={17}
                    className="mt-0.5 shrink-0"
                  />
                )}

                <span>{tokenMessage}</span>
              </div>
            )}

            <p className="mt-3 text-xs text-slate-500">
              Your JWT is copied to your clipboard and is
              not displayed or saved by this component.
              Keep it private.
            </p>
          </CardContent>
        </Card>
      )}

      {/* ------------------------------------------------- */}
      {/* ERROR MESSAGE */}
      {/* ------------------------------------------------- */}

      {error && (
        <p
          role="alert"
          className="status-message status-error mt-6"
        >
          {error}
        </p>
      )}

      {/* ------------------------------------------------- */}
      {/* EMPTY STATE */}
      {/* ------------------------------------------------- */}

      {groups.length === 0 && !error ? (
        <section className="mt-8 rounded-3xl border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
          <CalendarDays
            className="mx-auto text-emerald-700"
            size={34}
          />

          <h2 className="mt-4 text-xl font-bold text-slate-950">
            No timetables yet
          </h2>

          <p className="mx-auto mt-2 max-w-md text-slate-600">
            Start with your school days, classes, and subjects.
            You can save your first timetable after generating it.
          </p>

          <Link
            href="/generate"
            className="mt-5 inline-flex rounded-xl bg-emerald-700 px-4 py-2.5 font-semibold text-white hover:bg-emerald-800"
          >
            Start planning
          </Link>
        </section>
      ) : (
        /* ------------------------------------------------- */
        /* TIMETABLE GROUPS */
        /* ------------------------------------------------- */

        <div className="mt-8 grid gap-4 lg:grid-cols-2">
          {groups.map((group) => {
            const selectedId =
              selectedVersion[group.id] ||
              group.versions[0]?._id;

            const selected =
              group.versions.find(
                (item) => item._id === selectedId,
              ) || group.versions[0];

            if (!selected) return null;

            return (
              <Card key={group.id}>
                <CardHeader className="flex flex-row items-start justify-between gap-4">
                  <div className="min-w-0">
                    <Badge>
                      {group.versions.length}{" "}
                      {group.versions.length === 1
                        ? "version"
                        : "versions"}
                    </Badge>

                    <CardTitle className="mt-3 truncate text-xl">
                      {group.title}
                    </CardTitle>

                    <p className="mt-1 text-sm text-slate-500">
                      Updated {formatDate(selected.createdAt)}
                    </p>
                  </div>

                  {/* DELETE */}

                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={busyId === selected._id}
                    aria-label="Delete selected timetable"
                    onClick={() =>
                      void removeTimetable(selected)
                    }
                  >
                    {busyId === selected._id ? (
                      <LoaderCircle
                        size={16}
                        className="animate-spin"
                      />
                    ) : (
                      <Trash2 size={16} />
                    )}
                  </Button>
                </CardHeader>

                <CardContent>
                  {/* TIMETABLE DETAILS */}

                  <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-600">
                    <span className="inline-flex items-center gap-1.5">
                      <GraduationCap size={16} />

                      {selected.classes?.length || 0} classes
                    </span>

                    <span className="inline-flex items-center gap-1.5">
                      <Clock3 size={16} />

                      {selected.workingDays} days ·{" "}
                      {selected.periods} periods/day
                    </span>
                  </div>

                  {/* VERSION SELECTOR */}

                  {group.versions.length > 1 && (
                    <label className="mt-4 block max-w-xs">
                      <span className="field-label">
                        Saved version
                      </span>

                      <select
                        className="field-control"
                        value={selected._id}
                        onChange={(event) =>
                          setSelectedVersion((current) => ({
                            ...current,
                            [group.id]: event.target.value,
                          }))
                        }
                      >
                        {group.versions.map((item) => (
                          <option
                            key={item._id}
                            value={item._id}
                          >
                            {item.versionName || "v1"} ·{" "}
                            {formatDate(item.createdAt)}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}

                  {/* TIMETABLE ACTIONS */}

                  <div className="mt-5 flex flex-wrap gap-2">
                    <Link
                      href={`/timetable/${selected._id}`}
                      className="inline-flex min-h-10 items-center rounded-xl bg-emerald-700 px-4 text-sm font-semibold text-white hover:bg-emerald-800"
                    >
                      Open timetable
                    </Link>

                    <Link
                      href={`/timetable/${selected._id}/edit`}
                      className="inline-flex min-h-10 items-center rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-800 hover:bg-slate-50"
                    >
                      Edit
                    </Link>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* ------------------------------------------------- */}
      {/* REFRESH BUTTON */}
      {/* ------------------------------------------------- */}

      <div className="mt-6 text-right">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => void refresh()}
          disabled={loading}
        >
          {loading ? (
            <LoaderCircle
              size={16}
              className="mr-2 animate-spin"
            />
          ) : (
            <RefreshCwIcon />
          )}
          Refresh list
        </Button>
      </div>
    </main>
  );
}

// ---------------------------------------------------------
// REFRESH ICON
// ---------------------------------------------------------

function RefreshCwIcon() {
  return <span className="mr-2 inline-block">↻</span>;
}
