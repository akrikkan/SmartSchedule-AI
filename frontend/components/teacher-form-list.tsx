
"use client";

import { Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";

import type { TeacherInput } from "@/types/timetable";

interface TeacherFormListProps {
  teachers: TeacherInput[];
  classes: string[];
  subjects: string[];
  workingDays: number;
  periodsPerDay: number;
  classGroups: Record<string, string[]>;
  onClassGroupsChange: (groups: Record<string, string[]>) => void;
  onChange: (teachers: TeacherInput[]) => void;
}

const dayLabels = [
  "Mon",
  "Tue",
  "Wed",
  "Thu",
  "Fri",
  "Sat",
  "Sun",
];

const MIN_WORKLOAD_PERIODS = 1;
const MAX_WORKLOAD_PERIODS = 50;

function isValidPeriodCount(value: number): boolean {
  return (
    Number.isSafeInteger(value) &&
    value >= MIN_WORKLOAD_PERIODS &&
    value <= MAX_WORKLOAD_PERIODS
  );
}

export function TeacherFormList({
  teachers,
  classes,
  subjects,
  workingDays,
  periodsPerDay,
  classGroups,
  onClassGroupsChange,
  onChange,
}: TeacherFormListProps) {
  function addGroup(className: string) {
    const name = window.prompt(
      `New group name for ${className}`,
    );

    const trimmedName = name?.trim();

    if (!trimmedName) return;

    const existingGroups = classGroups[className] || [];

    const alreadyExists = existingGroups.some(
      (group) =>
        group.toLowerCase() === trimmedName.toLowerCase(),
    );

    if (alreadyExists) return;

    onClassGroupsChange({
      ...classGroups,
      [className]: [
        ...existingGroups,
        trimmedName,
      ],
    });
  }

  function updateTeacher(
    index: number,
    patch: Partial<TeacherInput>,
  ) {
    onChange(
      teachers.map((teacher, i) =>
        i === index
          ? { ...teacher, ...patch }
          : teacher,
      ),
    );
  }

  function updatePeriod(
    index: number,
    periodIndex: number,
    patch: Partial<TeacherInput["periods"][number]>,
  ) {
    const teacher = teachers[index];

    if (!teacher) return;

    updateTeacher(index, {
      periods: teacher.periods.map((period, i) =>
        i === periodIndex
          ? { ...period, ...patch }
          : period,
      ),
    });
  }

  function updatePeriodCount(
    index: number,
    periodIndex: number,
    rawValue: string,
  ) {
    // Allow an empty field temporarily.
    if (rawValue === "") {
      updatePeriod(index, periodIndex, {
        noOfPeriods: 0,
      });

      return;
    }

    // Only accept whole-number input.
    if (!/^\d+$/.test(rawValue)) {
      return;
    }

    const value = Number(rawValue);

    if (!isValidPeriodCount(value)) {
      return;
    }

    updatePeriod(index, periodIndex, {
      noOfPeriods: value,
    });
  }

  function toggleSlot(
    index: number,
    day: number,
    period: number,
  ) {
    const teacher = teachers[index];

    if (!teacher) return;

    const blocked = teacher.unavailable_slots.some(
      ([d, p]) => d === day && p === period,
    );

    updateTeacher(index, {
      unavailable_slots: blocked
        ? teacher.unavailable_slots.filter(
            ([d, p]) => d !== day || p !== period,
          )
        : [
            ...teacher.unavailable_slots,
            [day, period],
          ],
    });
  }

  function addTeacher() {
    onChange([
      ...teachers,
      {
        name: "",
        subjects: [],
        mainSubject: "",
        labPeriod: null,
        assigned_class: null,
        periods: [
          {
            class_name: "",
            subject: "",
            noOfPeriods: 1,
          },
        ],
        unavailable_slots: [],
      },
    ]);
  }

  function addAssignment(index: number) {
    const teacher = teachers[index];

    if (!teacher) return;

    updateTeacher(index, {
      periods: [
        ...teacher.periods,
        {
          class_name: "",
          subject: "",
          noOfPeriods: 1,
        },
      ],
    });
  }

  function removeAssignment(
    index: number,
    periodIndex: number,
  ) {
    const teacher = teachers[index];

    if (!teacher || teacher.periods.length < 2) {
      return;
    }

    updateTeacher(index, {
      periods: teacher.periods.filter(
        (_, i) => i !== periodIndex,
      ),
    });
  }

  return (
    <div className="space-y-5">
      {teachers.map((teacher, index) => (
        <Card key={`teacher-${index}`}>
          <CardHeader className="flex flex-row items-center justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-emerald-700">
                Teacher {index + 1}
              </p>

              <CardTitle className="mt-1">
                Teacher profile
              </CardTitle>
            </div>

            {teachers.length > 1 && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-label={`Remove teacher ${index + 1}`}
                disabled={false}
                onClick={() =>
                  onChange(
                    teachers.filter(
                      (_, i) => i !== index,
                    ),
                  )
                }
              >
                <Trash2 size={16} />
                Remove
              </Button>
            )}
          </CardHeader>

          <CardContent className="space-y-5">
            {/* Teacher information */}

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <label>
                <span className="field-label">
                  Teacher name
                </span>

                <Input
                  value={teacher.name}
                  onChange={(event) =>
                    updateTeacher(index, {
                      name: event.target.value,
                    })
                  }
                  placeholder="e.g. Alex Green"
                />
              </label>

              <label>
                <span className="field-label">
                  Main subject
                </span>

                <select
                  className="field-control"
                  value={teacher.mainSubject}
                  onChange={(event) =>
                    updateTeacher(index, {
                      mainSubject: event.target.value,
                    })
                  }
                >
                  <option value="">
                    Choose subject
                  </option>

                  {subjects.map((subject) => (
                    <option key={subject} value={subject}>
                      {subject}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                <span className="field-label">
                  Lab subject
                </span>

                <select
                  className="field-control"
                  value={teacher.labPeriod || ""}
                  onChange={(event) =>
                    updateTeacher(index, {
                      labPeriod: event.target.value || null,
                    })
                  }
                >
                  <option value="">None</option>

                  {subjects.map((subject) => (
                    <option key={subject} value={subject}>
                      {subject}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                <span className="field-label">
                  Class teacher for
                </span>

                <select
                  className="field-control"
                  value={teacher.assigned_class || ""}
                  onChange={(event) =>
                    updateTeacher(index, {
                      assigned_class:
                        event.target.value || null,
                    })
                  }
                >
                  <option value="">None</option>

                  {classes.map((className) => (
                    <option
                      key={className}
                      value={className}
                    >
                      {className}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {/* Weekly workload */}

            <div>
              <div className="mb-3 flex items-center justify-between gap-3">
                <h3 className="font-semibold text-slate-900">
                  Weekly subject workload
                </h3>

                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => addAssignment(index)}
                >
                  <Plus size={15} />
                  Add assignment
                </Button>
              </div>

              <div className="space-y-2">
                {teacher.periods.map(
                  (period, periodIndex) => {
                    const invalidPeriodCount =
                      !isValidPeriodCount(
                        period.noOfPeriods,
                      );

                    return (
                      <div
                        key={`assignment-${index}-${periodIndex}`}
                        className="grid gap-2 rounded-xl bg-slate-50 p-3 sm:grid-cols-[1fr_1fr_1fr_130px_auto]"
                      >
                        <label>
                          <span className="sr-only">
                            Class for assignment{" "}
                            {periodIndex + 1}
                          </span>

                          <select
                            className="field-control"
                            value={period.class_name}
                            onChange={(event) =>
                              updatePeriod(
                                index,
                                periodIndex,
                                {
                                  class_name:
                                    event.target.value,
                                },
                              )
                            }
                          >
                            <option value="">
                              Choose class
                            </option>

                            {classes.map((className) => (
                              <option
                                key={className}
                                value={className}
                              >
                                {className}
                              </option>
                            ))}
                          </select>
                        </label>

                        <label>
                          <span className="sr-only">
                            Subject for assignment{" "}
                            {periodIndex + 1}
                          </span>

                          <select
                            className="field-control"
                            value={period.subject}
                            onChange={(event) =>
                              updatePeriod(
                                index,
                                periodIndex,
                                {
                                  subject:
                                    event.target.value,
                                },
                              )
                            }
                          >
                            <option value="">
                              Choose subject
                            </option>

                            {subjects.map((subject) => (
                              <option
                                key={subject}
                                value={subject}
                              >
                                {subject}
                              </option>
                            ))}
                          </select>
                        </label>

                        <label>
                          <span className="sr-only">
                            Group for assignment{" "}
                            {periodIndex + 1}
                          </span>

                          <select
                            className="field-control"
                            value={period.group_name || ""}
                            onChange={(event) =>
                              updatePeriod(
                                index,
                                periodIndex,
                                {
                                  group_name:
                                    event.target.value ||
                                    null,
                                },
                              )
                            }
                          >
                            <option value="">
                              Whole class
                            </option>

                            {(
                              classGroups[period.class_name] ||
                              []
                            ).map((group) => (
                              <option
                                key={group}
                                value={group}
                              >
                                {group}
                              </option>
                            ))}
                          </select>
                        </label>

                        <label>
                          <span className="sr-only">
                            Periods per week
                          </span>

                          <Input
                            type="number"
                            min={MIN_WORKLOAD_PERIODS}
                            max={MAX_WORKLOAD_PERIODS}
                            step={1}
                            inputMode="numeric"
                            value={
                              period.noOfPeriods || ""
                            }
                            aria-invalid={invalidPeriodCount}
                            onChange={(event) =>
                              updatePeriodCount(
                                index,
                                periodIndex,
                                event.target.value,
                              )
                            }
                            placeholder="Periods / week"
                          />

                          {invalidPeriodCount && (
                            <span
                              className="mt-1 block text-xs text-red-600"
                              role="alert"
                            >
                              Enter a whole number from 1 to 50.
                            </span>
                          )}
                        </label>

                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          aria-label={`Remove assignment ${periodIndex + 1} for teacher ${index + 1}`}
                          disabled={
                            teacher.periods.length < 2
                          }
                          onClick={() =>
                            removeAssignment(
                              index,
                              periodIndex,
                            )
                          }
                        >
                          <Trash2 size={16} />
                        </Button>
                      </div>
                    );
                  },
                )}
              </div>
            </div>

            {/* Unavailable periods */}

            <div>
              <h3 className="font-semibold text-slate-900">
                Unavailable periods{" "}
                <span className="font-normal text-slate-500">
                  (optional)
                </span>
              </h3>

              <p className="mt-1 text-sm text-slate-500">
                Select periods when this teacher cannot
                be scheduled.
              </p>

              <div className="mt-3 overflow-x-auto">
                <table className="min-w-[520px] border-separate border-spacing-1 text-center text-xs">
                  <thead>
                    <tr>
                      <th className="px-2 text-left text-slate-500">
                        Day
                      </th>

                      {Array.from(
                        { length: periodsPerDay },
                        (_, period) => (
                          <th
                            key={period}
                            className="px-2 py-1 font-medium text-slate-500"
                          >
                            P{period + 1}
                          </th>
                        ),
                      )}
                    </tr>
                  </thead>

                  <tbody>
                    {Array.from(
                      { length: workingDays },
                      (_, day) => (
                        <tr key={day}>
                          <th className="px-2 text-left font-medium text-slate-700">
                            {dayLabels[day]}
                          </th>

                          {Array.from(
                            { length: periodsPerDay },
                            (_, period) => {
                              const isBlocked =
                                teacher.unavailable_slots.some(
                                  ([d, p]) =>
                                    d === day &&
                                    p === period,
                                );

                              return (
                                <td key={period}>
                                  <button
                                    type="button"
                                    aria-pressed={isBlocked}
                                    aria-label={`${dayLabels[day]} period ${period + 1} ${
                                      isBlocked
                                        ? "unavailable"
                                        : "available"
                                    }`}
                                    onClick={() =>
                                      toggleSlot(
                                        index,
                                        day,
                                        period,
                                      )
                                    }
                                    className={`size-8 rounded-lg border text-xs font-semibold transition ${
                                      isBlocked
                                        ? "border-rose-200 bg-rose-100 text-rose-800"
                                        : "border-slate-200 bg-white text-slate-500 hover:border-emerald-300 hover:bg-emerald-50"
                                    }`}
                                  >
                                    {isBlocked ? "×" : "·"}
                                  </button>
                                </td>
                              );
                            },
                          )}
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </CardContent>
        </Card>
      ))}

      {/* Student groups */}

      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 py-4">
          <span className="font-semibold text-slate-900">
            Student groups
          </span>

          {classes.map((className) => (
            <Button
              key={className}
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => addGroup(className)}
            >
              Add group to {className}
            </Button>
          ))}
        </CardContent>
      </Card>

      {/* Add teacher */}

      <Button
        type="button"
        variant="secondary"
        onClick={addTeacher}
      >
        <Plus size={16} />
        Add teacher
      </Button>
    </div>
  );
}
