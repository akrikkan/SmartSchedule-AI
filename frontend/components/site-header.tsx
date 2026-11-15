
"use client";

import Link from "next/link";
import { useClerk, useUser } from "@clerk/nextjs";
import { CalendarDays, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";

const links = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/generate", label: "Build a timetable" },
  { href: "/admin", label: "Admin" },
  { href: "/guide", label: "Guide" },
];

export function SiteHeader() {
  const { isSignedIn, user } = useUser();
  const { signOut } = useClerk();

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/95 backdrop-blur">
      <div className="mx-auto flex min-h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link
          href="/"
          className="flex shrink-0 items-center gap-2 font-bold text-slate-950"
        >
          <span className="grid size-9 place-items-center rounded-xl bg-emerald-600 text-white">
            <CalendarDays size={19} aria-hidden="true" />
          </span>
          <span>
            SmartSchedule <span className="text-emerald-700">AI</span>
          </span>
        </Link>

        <nav
          aria-label="Main navigation"
          className="hidden items-center gap-1 md:flex"
        >
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-950"
            >
              {link.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          {isSignedIn ? (
            <>
              <span className="hidden max-w-36 truncate text-sm text-slate-600 sm:block">
                {user?.fullName ||
                  user?.primaryEmailAddress?.emailAddress}
              </span>

              <Button
                variant="ghost"
                size="sm"
                onClick={() => signOut({ redirectUrl: "/" })}
              >
                <LogOut size={15} aria-hidden="true" />
                <span className="hidden sm:inline">Sign out</span>
              </Button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="hidden text-sm font-semibold text-slate-700 hover:text-emerald-700 sm:inline"
              >
                Sign in
              </Link>

              <Link
                href="/sign-up"
                className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
              >
                Create account
              </Link>
            </>
          )}
        </div>
      </div>

      <nav
        aria-label="Mobile navigation"
        className="flex gap-1 overflow-x-auto border-t border-slate-100 px-3 py-2 md:hidden"
      >
        {links.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            className="whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100"
          >
            {link.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
