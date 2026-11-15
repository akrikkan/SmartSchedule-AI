import { SignIn } from "@clerk/nextjs";

export default function LoginPage() {
  return <div className="grid justify-items-center gap-3"><p className="text-sm text-slate-600">Sign in to access your saved timetables.</p><SignIn /></div>;
}
