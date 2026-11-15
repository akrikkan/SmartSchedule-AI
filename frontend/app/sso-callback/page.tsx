"use client";

import { AuthenticateWithRedirectCallback } from "@clerk/nextjs";

export default function SsoCallbackPage() {
  return <div className="grid min-h-screen place-items-center"><AuthenticateWithRedirectCallback /></div>;
}
