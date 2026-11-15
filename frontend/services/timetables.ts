import { requestJson, type TokenProvider } from "@/lib/api-client";
import type {
  GenerateResponse,
  TimetableDocument,
  TimetableDraft,
  TimetableRequest,
  ValidationRequest,
  ValidationResponse,
} from "@/types/timetable";

export function generateTimetable(token: TokenProvider, body: TimetableRequest) {
  return requestJson<GenerateResponse>(token, "/generate", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function validateTimetable(token: TokenProvider, body: ValidationRequest) {
  return requestJson<ValidationResponse>(token, "/validate-edit", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function saveTimetable(token: TokenProvider, body: TimetableDraft) {
  return requestJson<TimetableDocument>(token, "/add", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function listTimetables(token: TokenProvider, userId: string) {
  return requestJson<TimetableDocument[]>(
    token,
    `/get-timetables/${encodeURIComponent(userId)}`,
  );
}

export function getTimetable(token: TokenProvider, id: string) {
  return requestJson<TimetableDocument>(
    token,
    `/get-timetable/${encodeURIComponent(id)}`,
  );
}

export function updateTimetable(
  token: TokenProvider,
  id: string,
  body: TimetableDraft,
) {
  return requestJson<TimetableDocument>(
    token,
    `/update-timetable/${encodeURIComponent(id)}`,
    { method: "PUT", body: JSON.stringify(body) },
  );
}

export function deleteTimetable(token: TokenProvider, id: string) {
  return requestJson<{ message: string }>(
    token,
    `/delete-timetable/${encodeURIComponent(id)}`,
    { method: "DELETE" },
  );
}
