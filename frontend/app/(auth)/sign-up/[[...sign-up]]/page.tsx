import { SignUp } from "@clerk/nextjs";

export default function SignUpPage() {
  return <div className="grid justify-items-center gap-3"><p className="text-sm text-slate-600">Create an account to manage your schedules.</p><SignUp /></div>;
}
