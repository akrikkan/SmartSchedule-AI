import { clerkMiddleware } from "@clerk/nextjs/server";

const protectedRoots = [
  "/dashboard",
  "/generate",
  "/display",
  "/edit-timetable",
  "/timetable",
  "/admin",
];

function isProtectedPath(pathname: string) {
  return protectedRoots.some((root) => pathname === root || pathname.startsWith(`${root}/`));
}

export default clerkMiddleware(async (auth, request) => {
  if (isProtectedPath(request.nextUrl.pathname)) await auth.protect();
}, { signInUrl: "/login", signUpUrl: "/sign-up" });

export const config = {
  matcher: ["/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico)).*)", "/(api|trpc)(.*)"],
};
