export type Slot = [dayIndex: number, periodIndex: number];

export interface TeacherPeriod {
  class_name: string;
  subject: string;
  noOfPeriods: number;
  group_name?: string | null;
}

export interface TeacherInput {
  name: string;
  subjects: string[];
  mainSubject: string;
  labPeriod?: string | null;
  assigned_class?: string | null;
  periods: TeacherPeriod[];
  unavailable_slots: Slot[];
}

export type TimetableGrid = Record<string, string[][]>;

export interface TimetableDocument {
  _id: string;
  userId: string;
  title?: string;
  versionName?: string;
  parentGroupId?: string | null;
  class_groups?: Record<string, string[]>;
  class_timetable: TimetableGrid;
  teacher_timetable: TimetableGrid;
  teacherData: TeacherInput[];
  classes: string[];
  subjects: string[];
  workingDays: number;
  periods: number;
  createdAt?: string;
}

export interface TimetableDraft extends Omit<TimetableDocument, "_id" | "userId"> {
  _id?: string;
  userId?: string;
}

export interface TimetableRequest {
  workingDays: number;
  periods: number;
  classes: string[];
  subjects: string[];
  teachers: TeacherInput[];
  userId: string;
  title: string;
  versionName?: string;
  parentGroupId?: string | null;
  class_groups?: Record<string, string[]>;
}

export interface GenerateResponse extends Partial<TimetableDraft> {
  status: "FEASIBLE" | "INFEASIBLE" | "ERROR";
  message?: string;
  error_type?: string;
  error_details?: Record<string, unknown>;
}

export interface ValidationResponse {
  valid: boolean;
  errors: string[];
  warnings: string[];
}

export interface ValidationRequest {
  class_timetable: TimetableGrid;
  teacher_timetable: TimetableGrid;
  workingDays: number;
  periods: number;
  classes: string[];
  subjects: string[];
  teachers: TeacherInput[];
}
